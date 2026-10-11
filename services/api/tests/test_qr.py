"""Private, human-gated book-entry QR artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sokrat.qr import (
    PublicEntryConfig,
    create_qr_bundle,
    evaluate_print_readiness,
    normalize_entry_url,
    verify_qr_bundle,
)


def test_public_entry_url_is_canonical_and_edition_independent() -> None:
    first = normalize_entry_url("https://EXAMPLE.ORG/", "/books/ai-dentistry")
    later = normalize_entry_url("https://example.org", "/books/ai-dentistry")

    assert first == "https://example.org/books/ai-dentistry"
    assert later == first


@pytest.mark.parametrize(
    "base_url",
    [
        "http://example.org",
        "http://127.0.0.1:3100",
        "https://localhost:3100",
        "https://192.0.2.17",
        "https://preview.sokrat.vercel.app",
        "https://example.org/?token=signed",
        "https://user:secret@example.org",
    ],
)
def test_public_entry_rejects_non_printable_or_credential_urls(base_url: str) -> None:
    config = PublicEntryConfig(base_url, "/books/ai-dentistry")

    assert evaluate_print_readiness(config) is False


def test_signed_or_temporary_paths_cannot_become_a_public_entry() -> None:
    with pytest.raises(ValueError):
        normalize_entry_url("https://example.org", "/files/book.pdf?token=signed")
    with pytest.raises(ValueError):
        normalize_entry_url("https://example.org", "/preview/ai-dentistry")


def test_matching_owner_admin_and_permanent_domain_record_is_required() -> None:
    url = "https://example.org/books/ai-dentistry"
    approved = {
        "record_id": "synthetic-approval-001",
        "approved_url": url,
        "approved_at": "2026-10-10T10:00:00Z",
        "owner_approved": True,
        "admin_approved": True,
        "permanent_domain": True,
    }
    config = PublicEntryConfig("https://EXAMPLE.ORG/", "/books/ai-dentistry", approved)

    assert evaluate_print_readiness(config) is True
    assert (
        evaluate_print_readiness(
            PublicEntryConfig(
                "https://example.org", "/books/ai-dentistry", {**approved, "admin_approved": False}
            )
        )
        is False
    )


def test_qr_bundle_is_decoded_exactly_and_marked_not_for_print_without_approval(
    tmp_path: Path,
) -> None:
    config = PublicEntryConfig("http://127.0.0.1:3100", "/books/ai-dentistry")
    output_dir = tmp_path / "bundle"
    manifest = create_qr_bundle(config, output_dir)

    assert manifest.status == "NOT_FOR_PRINT"
    assert manifest.url == "http://127.0.0.1:3100/books/ai-dentistry"
    assert manifest.decoder_result["png_text"] == manifest.url
    assert manifest.decoder_result["svg_raster_text"] == manifest.url
    assert manifest.decoder_result["exact_match"] is True
    assert set(manifest.hashes) == {"png", "svg"}

    manifest_path = output_dir / "manifest.json"
    assert manifest_path.is_file()
    stored = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert stored["status"] == "NOT_FOR_PRINT"
    assert stored["generated_at"]

    verified = verify_qr_bundle(manifest_path)
    assert verified.url == manifest.url
    assert verified.decoder_result["exact_match"] is True


def test_qr_bundle_does_not_overwrite_existing_artifacts(tmp_path: Path) -> None:
    output_dir = tmp_path / "bundle"
    output_dir.mkdir()
    existing = output_dir / "book-entry.svg"
    existing.write_text("owner data", encoding="utf-8")

    with pytest.raises(FileExistsError):
        create_qr_bundle(
            PublicEntryConfig("http://127.0.0.1:3100", "/books/ai-dentistry"), output_dir
        )

    assert existing.read_text(encoding="utf-8") == "owner data"


def test_verifier_rejects_artifact_hash_mismatch(tmp_path: Path) -> None:
    output_dir = tmp_path / "bundle"
    create_qr_bundle(PublicEntryConfig("http://127.0.0.1:3100", "/books/ai-dentistry"), output_dir)
    png = output_dir / "book-entry.png"
    png.write_bytes(png.read_bytes() + b"tamper")

    with pytest.raises(ValueError, match="hash"):
        verify_qr_bundle(output_dir / "manifest.json")


def test_print_review_bundle_carries_and_rechecks_local_approval_record(tmp_path: Path) -> None:
    url = "https://example.org/books/ai-dentistry"
    approved = {
        "record_id": "synthetic-approval-002",
        "approved_url": url,
        "approved_at": "2026-10-10T10:00:00Z",
        "owner_approved": True,
        "admin_approved": True,
        "permanent_domain": True,
    }
    output_dir = tmp_path / "approved-bundle"
    manifest = create_qr_bundle(
        PublicEntryConfig("https://example.org", "/books/ai-dentistry", approved), output_dir
    )

    assert manifest.status == "READY_FOR_PRINT_REVIEW"
    assert manifest.approval_record_sha256
    assert verify_qr_bundle(output_dir / "manifest.json").status == "READY_FOR_PRINT_REVIEW"

    record_path = output_dir / "approval-record.json"
    record_path.write_text(
        record_path.read_text(encoding="utf-8").replace("true", "false"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="approval record"):
        verify_qr_bundle(output_dir / "manifest.json")
