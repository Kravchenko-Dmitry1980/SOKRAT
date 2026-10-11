"""Generate and verify private book-entry QR artifacts."""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import segno
import zxingcpp
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RASTERIZER = PROJECT_ROOT / "scripts" / "Rasterize-BookQr.mjs"
STABLE_BOOK_PATH = "/books/ai-dentistry"
_BOOK_PATH = re.compile(r"^/books/[a-z0-9](?:[a-z0-9-]{0,118}[a-z0-9])?$", re.ASCII)
_TEMPORARY_HOST_SUFFIXES = (
    ".vercel.app",
    ".netlify.app",
    ".pages.dev",
    ".trycloudflare.com",
    ".ngrok-free.app",
    ".ngrok.io",
    ".loca.lt",
    ".localtunnel.me",
    ".serveo.net",
)


@dataclass(frozen=True)
class PublicEntryConfig:
    base_url: str
    stable_path: str
    approval_record: dict[str, Any] | None = None


@dataclass(frozen=True)
class QRManifest:
    status: str
    url: str
    hashes: dict[str, str]
    generated_at: str
    decoder_result: dict[str, Any]
    approval_record_sha256: str | None = None


def normalize_entry_url(base_url: str, stable_path: str) -> str:
    """Return the canonical public entry URL or reject an unstable path."""
    if not isinstance(base_url, str) or not base_url.strip():
        raise ValueError("A base URL is required.")
    if not isinstance(stable_path, str) or not _BOOK_PATH.fullmatch(stable_path):
        raise ValueError("The stable path must be a simple /books/<slug> route.")

    try:
        parts = urlsplit(base_url.strip())
        hostname = parts.hostname
        port = parts.port
    except ValueError as exc:
        raise ValueError("The base URL is malformed.") from exc

    if (
        parts.scheme.lower() not in {"http", "https"}
        or not hostname
        or parts.username is not None
        or parts.password is not None
        or parts.path not in {"", "/"}
        or parts.query
        or parts.fragment
    ):
        raise ValueError(
            "The base URL must be an origin without credentials, path, query, or fragment."
        )

    canonical_host = hostname.rstrip(".").encode("idna").decode("ascii").lower()
    if not canonical_host or len(canonical_host) > 253:
        raise ValueError("The base URL host is invalid.")
    labels = canonical_host.split(".")
    if any(
        not label
        or len(label) > 63
        or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label, re.ASCII)
        for label in labels
    ):
        raise ValueError("The base URL host is invalid.")

    authority = f"[{canonical_host}]" if ":" in canonical_host else canonical_host
    if port is not None:
        authority = f"{authority}:{port}"
    return urlunsplit((parts.scheme.lower(), authority, stable_path, "", ""))


def evaluate_print_readiness(config: PublicEntryConfig) -> bool:
    """Check deterministic URL constraints and explicit owner/admin record fields."""
    try:
        normalized = normalize_entry_url(config.base_url, config.stable_path)
        parts = urlsplit(normalized)
        host = parts.hostname or ""
        port = parts.port
        try:
            ipaddress.ip_address(host)
            is_ip_address = True
        except ValueError:
            is_ip_address = False
    except (AttributeError, UnicodeError, ValueError):
        return False

    if (
        parts.scheme != "https"
        or port is not None
        or is_ip_address
        or "." not in host
        or host == "localhost"
        or host.endswith((".localhost", ".local", ".internal", *_TEMPORARY_HOST_SUFFIXES))
    ):
        return False

    record = config.approval_record
    if not isinstance(record, dict):
        return False
    if (
        record.get("owner_approved") is not True
        or record.get("admin_approved") is not True
        or record.get("permanent_domain") is not True
        or record.get("approved_url") != normalized
        or not isinstance(record.get("record_id"), str)
        or not record["record_id"].strip()
    ):
        return False
    approved_at = record.get("approved_at")
    if not isinstance(approved_at, str):
        return False
    try:
        parsed_approved_at = datetime.fromisoformat(approved_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed_approved_at.tzinfo is not None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decode_qr(image_path: Path) -> tuple[str, str]:
    try:
        with Image.open(image_path) as source:
            image = source.convert("RGB")
            image.load()
    except Exception as exc:
        raise ValueError("QR artifact could not be read as an image.") from exc
    codes = zxingcpp.read_barcodes(
        image,
        formats=zxingcpp.BarcodeFormat.QRCode,
        try_rotate=False,
        try_downscale=False,
        try_invert=False,
    )
    if len(codes) != 1:
        raise ValueError("Independent decoder did not find exactly one QR symbol.")
    code = codes[0]
    try:
        exact_text = bytes(code.bytes).decode("ascii")
    except (AttributeError, UnicodeDecodeError) as exc:
        raise ValueError("QR payload is not the expected exact ASCII URL.") from exc
    return exact_text, str(code.format)


def _rasterize_svg(svg_path: Path, output_path: Path) -> None:
    if not RASTERIZER.is_file():
        raise RuntimeError("Local SVG rasterizer is missing.")
    try:
        subprocess.run(
            ["node", str(RASTERIZER), str(svg_path), str(output_path)],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
            env={
                **os.environ,
                "PLAYWRIGHT_BROWSERS_PATH": os.environ.get(
                    "PLAYWRIGHT_BROWSERS_PATH", str(PROJECT_ROOT / ".cache" / "playwright")
                ),
            },
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError("Local SVG rasterization failed.") from exc
    if not output_path.is_file() or output_path.stat().st_size == 0:
        raise RuntimeError("Local SVG rasterization produced no image.")


def _decoder_result(url: str, png_path: Path, svg_path: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="sokrat-qr-") as temp_dir:
        rasterized_svg = Path(temp_dir) / "svg-raster.png"
        _rasterize_svg(svg_path, rasterized_svg)
        png_text, png_format = _decode_qr(png_path)
        svg_text, svg_format = _decode_qr(rasterized_svg)
    expected = url.encode("ascii")
    if png_text.encode("ascii") != expected or svg_text.encode("ascii") != expected:
        raise ValueError(
            "Decoded QR payload does not match the normalized entry URL byte-for-byte."
        )
    return {
        "png_text": png_text,
        "png_format": png_format,
        "svg_raster_text": svg_text,
        "svg_raster_format": svg_format,
        "exact_match": True,
    }


def _manifest_from_dict(payload: object) -> QRManifest:
    if not isinstance(payload, dict):
        raise ValueError("QR manifest must be a JSON object.")
    try:
        status = payload["status"]
        url = payload["url"]
        hashes = payload["hashes"]
        generated_at = payload["generated_at"]
        decoder_result = payload["decoder_result"]
    except KeyError as exc:
        raise ValueError("QR manifest is missing a required field.") from exc
    approval_hash = payload.get("approval_record_sha256")
    if (
        not isinstance(status, str)
        or status not in {"NOT_FOR_PRINT", "READY_FOR_PRINT_REVIEW"}
        or not isinstance(url, str)
        or not isinstance(hashes, dict)
        or set(hashes) != {"png", "svg"}
        or any(
            not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
            for value in hashes.values()
        )
        or not isinstance(generated_at, str)
        or not isinstance(decoder_result, dict)
        or decoder_result.get("exact_match") is not True
        or (approval_hash is not None and not re.fullmatch(r"[0-9a-f]{64}", str(approval_hash)))
    ):
        raise ValueError("QR manifest fields are invalid.")
    return QRManifest(status, url, hashes, generated_at, decoder_result, approval_hash)


def create_qr_bundle(config: PublicEntryConfig, output_dir: Path) -> QRManifest:
    """Create one immutable local bundle; an existing target is never overwritten."""
    url = normalize_entry_url(config.base_url, config.stable_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)
    artifact_paths = [
        output_dir / "book-entry.svg",
        output_dir / "book-entry.png",
        output_dir / "manifest.json",
    ]
    created_paths = list(artifact_paths)
    if any(path.exists() for path in artifact_paths):
        raise FileExistsError("QR artifact target already contains a bundle.")

    try:
        qr = segno.make_qr(url, error="M", boost_error=True)
        svg_path = artifact_paths[0]
        png_path = artifact_paths[1]
        qr.save(svg_path, scale=10, border=4, dark="#111111", light="#ffffff")
        qr.save(png_path, scale=10, border=4, dark="#111111", light="#ffffff")

        decoder_result = _decoder_result(url, png_path, svg_path)
        ready_for_review = evaluate_print_readiness(config)
        approval_record_path: Path | None = None
        approval_record_hash: str | None = None
        if ready_for_review and config.approval_record is not None:
            approval_record_path = output_dir / "approval-record.json"
            created_paths.append(approval_record_path)
            approval_record_path.write_text(
                json.dumps(config.approval_record, ensure_ascii=False, sort_keys=True, indent=2)
                + "\n",
                encoding="utf-8",
            )
            approval_record_hash = _sha256(approval_record_path)
        manifest = QRManifest(
            status="READY_FOR_PRINT_REVIEW" if ready_for_review else "NOT_FOR_PRINT",
            url=url,
            hashes={"png": _sha256(png_path), "svg": _sha256(svg_path)},
            generated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            decoder_result=decoder_result,
            approval_record_sha256=approval_record_hash,
        )
        manifest_path = artifact_paths[2]
        manifest_path.write_text(
            json.dumps(asdict(manifest), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return manifest
    except Exception:
        for path in created_paths:
            path.unlink(missing_ok=True)
        try:
            output_dir.rmdir()
        except OSError:
            pass
        raise


def verify_qr_bundle(manifest_path: Path) -> QRManifest:
    """Verify manifest hashes and independently decode PNG and rendered SVG."""
    manifest_path = Path(manifest_path).resolve(strict=True)
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("QR manifest could not be read.") from exc
    manifest = _manifest_from_dict(payload)
    url_parts = urlsplit(manifest.url)
    canonical_url = normalize_entry_url(f"{url_parts.scheme}://{url_parts.netloc}", url_parts.path)
    if canonical_url != manifest.url:
        raise ValueError("QR manifest URL is not canonical.")
    png_path = manifest_path.parent / "book-entry.png"
    svg_path = manifest_path.parent / "book-entry.svg"
    if not png_path.is_file() or not svg_path.is_file():
        raise ValueError("QR bundle is missing an artifact.")
    if _sha256(png_path) != manifest.hashes["png"] or _sha256(svg_path) != manifest.hashes["svg"]:
        raise ValueError("QR artifact hash does not match the manifest.")
    approval_record_path = manifest_path.parent / "approval-record.json"
    if manifest.status == "READY_FOR_PRINT_REVIEW":
        if (
            manifest.approval_record_sha256 is None
            or not approval_record_path.is_file()
            or _sha256(approval_record_path) != manifest.approval_record_sha256
        ):
            raise ValueError("Print-review approval record is missing or has changed.")
        try:
            approval_record = json.loads(approval_record_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Print-review approval record could not be read.") from exc
        if not evaluate_print_readiness(
            PublicEntryConfig(
                f"{url_parts.scheme}://{url_parts.netloc}",
                url_parts.path,
                approval_record if isinstance(approval_record, dict) else None,
            )
        ):
            raise ValueError("Print-review approval record no longer satisfies the entry policy.")
    elif manifest.approval_record_sha256 is not None or approval_record_path.exists():
        raise ValueError("A NOT_FOR_PRINT bundle cannot contain a print-review approval record.")
    result = _decoder_result(manifest.url, png_path, svg_path)
    return QRManifest(
        manifest.status,
        manifest.url,
        manifest.hashes,
        manifest.generated_at,
        result,
        manifest.approval_record_sha256,
    )


def _load_approval_record(path: str | None) -> dict[str, Any] | None:
    if path is None:
        return None
    record_path = Path(path).resolve(strict=True)
    private_root = (PROJECT_ROOT / ".private").resolve()
    if private_root not in record_path.parents:
        raise ValueError("Approval record must be stored under .private/.")
    payload = json.loads(record_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("Approval record must be a JSON object.")
    return payload


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    generate = subparsers.add_parser("generate")
    generate.add_argument("--base-url", required=True)
    generate.add_argument("--stable-path", default=STABLE_BOOK_PATH)
    generate.add_argument("--approval-record")
    generate.add_argument("--output-dir", required=True)
    verify = subparsers.add_parser("verify")
    verify.add_argument("--manifest", required=True)
    args = parser.parse_args(argv)

    if args.command == "generate":
        config = PublicEntryConfig(
            args.base_url,
            args.stable_path,
            _load_approval_record(args.approval_record),
        )
        manifest = create_qr_bundle(config, Path(args.output_dir))
        print(f"QR bundle generated: {manifest.status}")
        return 0
    manifest = verify_qr_bundle(Path(args.manifest))
    print(f"QR bundle verified: {manifest.status}; exact independent decode passed")
    return 0


if __name__ == "__main__":
    sys.exit(_main())
