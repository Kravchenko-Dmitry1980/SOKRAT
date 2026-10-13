"""Single-concurrency, offline content-import worker."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from .config import PROJECT_ROOT, Settings
from .db import create_database_engine
from .modules.content.importer import (
    ExtractedSegment,
    ImportFileError,
    ParsedDocument,
    parse_source,
)
from .modules.content.integrity import fragment_content_hash
from .modules.content.models import (
    BookEdition,
    Chapter,
    ContentAsset,
    ImportSource,
    Publication,
    SourceFragment,
)
from .modules.content.storage import PrivateObjectMissing, PrivateObjectStorage
from .modules.dialogue.service import run_dialogue_once
from .modules.operations.jobs import (
    LEASE_SECONDS,
    JobLease,
    claim_next_job,
    current_job_for_lease,
    heartbeat_job,
    retry_or_fail,
)
from .modules.operations.models import OperationJob

LOGGER = logging.getLogger("sokrat.worker")
HEARTBEAT_SECONDS = 15
PROCESS_TIMEOUT_SECONDS = 300
PARSER_PROCESS_MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024
IMPORT_WORKER_LOCK_KEY = 6_842_119_430_027_261_001
_PARSER_JOB_HANDLE = None


def _apply_parser_memory_limit(limit_bytes: int = PARSER_PROCESS_MEMORY_LIMIT_BYTES) -> None:
    """Apply a hard address-space/commit limit to the isolated parser process."""
    if limit_bytes <= 0:
        raise ImportFileError(
            "parser_memory_limit_unavailable", "Не удалось установить лимит памяти парсера."
        )

    if os.name == "nt":
        _apply_windows_parser_memory_limit(limit_bytes)
        return

    try:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        limits = [limit_bytes]
        if soft != resource.RLIM_INFINITY:
            limits.append(soft)
        if hard != resource.RLIM_INFINITY:
            limits.append(hard)
        effective_limit = min(limits)
        resource.setrlimit(resource.RLIMIT_AS, (effective_limit, effective_limit))
    except (ImportError, OSError, ValueError, AttributeError) as error:
        raise ImportFileError(
            "parser_memory_limit_unavailable", "Не удалось установить лимит памяти парсера."
        ) from error


def _apply_windows_parser_memory_limit(limit_bytes: int) -> None:
    """Constrain the current child process with a Windows Job Object."""
    import ctypes
    from ctypes import wintypes

    class BasicLimitInformation(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class IoCounters(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class ExtendedLimitInformation(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimitInformation),
            ("IoInfo", IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    kernel32.SetInformationJobObject.restype = wintypes.BOOL
    kernel32.GetCurrentProcessId.argtypes = ()
    kernel32.GetCurrentProcessId.restype = wintypes.DWORD
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel32.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL

    job_handle = kernel32.CreateJobObjectW(None, None)
    if not job_handle:
        error = ctypes.WinError(ctypes.get_last_error())
        raise ImportFileError(
            "parser_memory_limit_unavailable", "Не удалось установить лимит памяти парсера."
        ) from error

    limit = ExtendedLimitInformation()
    limit.BasicLimitInformation.LimitFlags = 0x00000100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    limit.ProcessMemoryLimit = limit_bytes
    configured = kernel32.SetInformationJobObject(
        job_handle,
        9,  # JobObjectExtendedLimitInformation
        ctypes.byref(limit),
        ctypes.sizeof(limit),
    )
    process_handle = kernel32.OpenProcess(
        0x0100 | 0x0001,  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
        False,
        kernel32.GetCurrentProcessId(),
    )
    if not configured or not process_handle:
        error = ctypes.WinError(ctypes.get_last_error())
        if process_handle:
            kernel32.CloseHandle(process_handle)
        kernel32.CloseHandle(job_handle)
        raise ImportFileError(
            "parser_memory_limit_unavailable", "Не удалось установить лимит памяти парсера."
        ) from error

    assigned = kernel32.AssignProcessToJobObject(job_handle, process_handle)
    kernel32.CloseHandle(process_handle)
    if not assigned:
        error = ctypes.WinError(ctypes.get_last_error())
        kernel32.CloseHandle(job_handle)
        raise ImportFileError(
            "parser_memory_limit_unavailable", "Не удалось установить лимит памяти парсера."
        ) from error

    global _PARSER_JOB_HANDLE
    _PARSER_JOB_HANDLE = job_handle


def _storage_root(settings: Settings) -> Path:
    configured = settings.storage_root
    return (configured if configured.is_absolute() else PROJECT_ROOT / configured).resolve()


def _safe_private_root(root: Path) -> Path:
    resolved = root.resolve()
    public_root = (PROJECT_ROOT / "apps" / "web" / "public").resolve()
    try:
        resolved.relative_to(public_root)
    except ValueError:
        root.mkdir(parents=True, exist_ok=True)
        resolved = root.resolve()
        try:
            resolved.relative_to(public_root)
        except ValueError:
            return resolved
    raise ImportFileError("public_storage_forbidden", "Private storage cannot use a public path.")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(64 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _ensure_edition_pdf(
    root: Path, asset_path: Path, edition: BookEdition, asset: ContentAsset
) -> None:
    if asset_path.suffix.casefold() != ".pdf":
        return
    if edition.content_hash != asset.sha256:
        raise ImportFileError(
            "edition_asset_hash_mismatch",
            "PDF исходника не совпадает с хэшем неопубликованной редакции.",
        )
    target = root / f"{edition.storage_key.hex}.pdf"
    if target.exists():
        if target.is_symlink():
            raise ImportFileError("unsafe_storage_object", "Файл редакции недоступен.")
        try:
            target.resolve(strict=True).relative_to(root)
        except (OSError, ValueError) as error:
            raise ImportFileError("unsafe_storage_object", "Файл редакции недоступен.") from error
        if _sha256_file(target) != edition.content_hash:
            raise ImportFileError(
                "edition_file_hash_mismatch", "Файл редакции не совпадает с хэшем."
            )
        return
    temporary = root / f".{edition.storage_key.hex}.{uuid4().hex}.part"
    try:
        shutil.copyfile(asset_path, temporary)
        if _sha256_file(temporary) != edition.content_hash:
            raise ImportFileError(
                "edition_file_hash_mismatch", "Файл редакции не совпадает с хэшем."
            )
        os.replace(temporary, target)
    except ImportFileError:
        temporary.unlink(missing_ok=True)
        raise
    except OSError as error:
        temporary.unlink(missing_ok=True)
        raise ImportFileError(
            "edition_file_unavailable", "Файл редакции сохранить не удалось."
        ) from error


def _run_heartbeat(
    engine: Engine, lease: JobLease, stop: threading.Event, lost: threading.Event
) -> None:
    while not stop.wait(HEARTBEAT_SECONDS):
        if not heartbeat_job(engine, lease):
            lost.set()
            return


def _parse_source_bounded(path: Path, extension: str) -> ParsedDocument:
    try:
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "sokrat.worker",
                "--parse-source",
                str(path),
                "--extension",
                extension,
            ],
            cwd=PROJECT_ROOT,
            capture_output=True,
            check=False,
            encoding="utf-8",
            timeout=PROCESS_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as error:
        raise ImportFileError("import_timeout", "Разбор превысил лимит 300 секунд.") from error
    try:
        result = json.loads(completed.stdout)
    except (json.JSONDecodeError, TypeError) as error:
        raise ImportFileError(
            "parser_process_failed", "Разбор источника завершился ошибкой."
        ) from error
    if completed.returncode != 0:
        code = result.get("error_code", "parser_process_failed")
        raise ImportFileError(str(code), "Разбор источника завершился ошибкой.")
    try:
        segments = tuple(
            ExtractedSegment(
                text=str(item["text"]),
                locator=item["locator"],
                title=str(item["title"]),
            )
            for item in result["segments"]
        )
        return ParsedDocument(
            page_count=result["page_count"],
            segments=segments,
            quality_state=str(result["quality_state"]),
            quality_report=result["quality_report"],
            text_based=bool(result["text_based"]),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ImportFileError("parser_process_failed", "Результат разбора повреждён.") from error


def _prepare_import(
    engine: Engine, lease: JobLease, root: Path
) -> tuple[ContentAsset, BookEdition, Path, ParsedDocument]:
    with Session(engine) as db:
        job = db.get(OperationJob, lease.job_id)
        if job is None or job.resource_kind != "book":
            raise ImportFileError(
                "unsupported_resource", "Тип ресурса для импорта не поддерживается."
            )
        asset = db.scalar(
            select(ContentAsset).where(
                ContentAsset.id == job.asset_id,
                ContentAsset.org_id == job.org_id,
                ContentAsset.state == "ready",
            )
        )
        edition = db.scalar(
            select(BookEdition).where(
                BookEdition.id == job.resource_id,
                BookEdition.org_id == job.org_id,
            )
        )
        if asset is None or edition is None or edition.is_published:
            raise ImportFileError("import_target_invalid", "Неопубликованная редакция недоступна.")
        extension = Path(asset.display_name).suffix.casefold()
        storage = PrivateObjectStorage(root)
        try:
            source_path = storage.asset_path(asset.storage_key, extension)
        except PrivateObjectMissing as error:
            raise ImportFileError("source_file_missing", "Загруженный файл недоступен.") from error
    parsed = _parse_source_bounded(source_path, extension)
    return asset, edition, source_path, parsed


def _complete_import(
    engine: Engine,
    lease: JobLease,
    root: Path,
    parsed: ParsedDocument,
) -> bool:
    with Session(engine) as db:
        job = current_job_for_lease(db, lease)
        if job is None:
            db.rollback()
            return False
        asset = db.scalar(
            select(ContentAsset).where(
                ContentAsset.id == job.asset_id,
                ContentAsset.org_id == job.org_id,
                ContentAsset.state == "ready",
            )
        )
        edition = db.scalar(
            select(BookEdition)
            .where(BookEdition.id == job.resource_id, BookEdition.org_id == job.org_id)
            .with_for_update()
        )
        if asset is None or edition is None or edition.is_published:
            raise ImportFileError("import_target_invalid", "Неопубликованная редакция недоступна.")

        extension = Path(asset.display_name).suffix.casefold()
        asset_path = PrivateObjectStorage(root).asset_path(asset.storage_key, extension)
        if extension == ".pdf" and edition.page_count != parsed.page_count:
            raise ImportFileError(
                "edition_page_count_mismatch",
                "Количество страниц PDF не совпадает с редакцией.",
            )
        _ensure_edition_pdf(root, asset_path, edition, asset)

        existing = db.scalar(
            select(ImportSource).where(
                ImportSource.org_id == job.org_id,
                ImportSource.edition_id == edition.id,
                ImportSource.content_hash == asset.sha256,
                ImportSource.parser_version == job.parser_version,
            )
        )
        if existing is not None:
            job.state = "succeeded"
            job.stage = "complete"
            job.result_id = existing.id
            job.error_code = None
            job.lease_owner = None
            job.lease_expires_at = None
            db.commit()
            return True

        previous_version = db.scalar(
            select(func.max(ImportSource.source_version)).where(
                ImportSource.org_id == job.org_id,
                ImportSource.edition_id == edition.id,
            )
        )
        source_version = (previous_version or 0) + 1
        source = ImportSource(
            org_id=job.org_id,
            asset_id=asset.id,
            edition_id=edition.id,
            source_version=source_version,
            content_hash=asset.sha256,
            parser_version=job.parser_version,
            page_count=parsed.page_count,
            quality_state=parsed.quality_state,
            quality_report=parsed.quality_report,
        )
        db.add(source)
        db.flush()

        chapter_id: UUID | None = None
        if parsed.text_based and parsed.segments:
            last_page = db.scalar(
                select(func.max(Chapter.first_page_index)).where(Chapter.edition_id == edition.id)
            )
            chapter = Chapter(
                edition_id=edition.id,
                title=f"Импортированный текст v{source_version} — черновик",
                first_page_index=(last_page if last_page is not None else -1) + 1,
            )
            db.add(chapter)
            db.flush()
            chapter_id = chapter.id

        fragment_state = "draft" if parsed.quality_state == "ready_for_review" else "needs_review"
        for segment in parsed.segments:
            locator = dict(segment.locator)
            if locator.get("kind") == "text":
                locator["chapter_id"] = str(chapter_id) if chapter_id else None
            fragment_id = UUID(locator["fragment_id"]) if locator.get("fragment_id") else uuid4()
            if locator.get("kind") == "pdf":
                locator["fragment_id"] = str(fragment_id)
            db.add(
                SourceFragment(
                    id=fragment_id,
                    org_id=job.org_id,
                    course_id=None,
                    edition_id=edition.id,
                    source_id=source.id,
                    source_version=source_version,
                    title=segment.title,
                    locator=locator,
                    text=segment.text,
                    content_hash=fragment_content_hash(locator, segment.text),
                    publication_revision=source_version,
                    quality_state=fragment_state,
                    is_published=False,
                )
            )
        db.add(
            Publication(
                org_id=job.org_id,
                resource_type="import_source",
                resource_id=source.id,
                revision=source_version,
                state="draft",
                created_by=job.owner_id,
            )
        )
        job.state = "succeeded"
        job.stage = "complete"
        job.result_id = source.id
        job.error_code = None
        job.lease_owner = None
        job.lease_expires_at = None
        db.commit()
        return True


def run_once(engine: Engine, settings: Settings, worker_id: str | None = None) -> bool:
    """Claim at most one import and process it with heartbeat and a global worker slot."""
    worker_id = worker_id or f"{socket.gethostname()}-{os.getpid()}"
    root = _safe_private_root(_storage_root(settings))
    with engine.connect() as lock_connection:
        acquired = lock_connection.execute(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": IMPORT_WORKER_LOCK_KEY}
        ).scalar_one()
        if not acquired:
            return False
        lease: JobLease | None = None
        stop = threading.Event()
        lost = threading.Event()
        heartbeat: threading.Thread | None = None
        try:
            with Session(engine) as db:
                lease = claim_next_job(db, worker_id)
            if lease is None:
                return run_dialogue_once(engine, settings, worker_id)
            heartbeat = threading.Thread(
                target=_run_heartbeat,
                args=(engine, lease, stop, lost),
                daemon=True,
                name=f"sokrat-job-heartbeat-{lease.job_id.hex[:8]}",
            )
            heartbeat.start()
            _asset, _edition, _source_path, parsed = _prepare_import(engine, lease, root)
            if lost.is_set() or not _complete_import(engine, lease, root, parsed):
                return True
            return True
        except ImportFileError as error:
            if lease is not None:
                retry_or_fail(engine, lease, error.code, retryable=False)
            return True
        except Exception:
            if lease is not None:
                retry_or_fail(engine, lease, "processing_failed", retryable=True)
            LOGGER.error("Import processing failed with a retryable internal error.")
            return True
        finally:
            stop.set()
            if heartbeat is not None:
                heartbeat.join(timeout=LEASE_SECONDS)
            try:
                lock_connection.execute(
                    text("SELECT pg_advisory_unlock(:key)"), {"key": IMPORT_WORKER_LOCK_KEY}
                )
            except Exception:
                LOGGER.error("Could not release the import worker lock cleanly.")


def _parse_source_cli(path: str, extension: str) -> int:
    try:
        _apply_parser_memory_limit()
        parsed = parse_source(path, extension)
    except ImportFileError as error:
        sys.stdout.buffer.write(
            json.dumps({"error_code": error.code}, ensure_ascii=False).encode("utf-8")
        )
        return 2
    except Exception:
        sys.stdout.buffer.write(b'{"error_code":"parser_process_failed"}')
        return 3
    sys.stdout.buffer.write(
        json.dumps(
            {
                "page_count": parsed.page_count,
                "segments": [
                    {"text": item.text, "locator": item.locator, "title": item.title}
                    for item in parsed.segments
                ],
                "quality_state": parsed.quality_state,
                "quality_report": parsed.quality_report,
                "text_based": parsed.text_based,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the SOKRAT offline import worker.")
    parser.add_argument("--once", action="store_true", help="Process at most one queued job.")
    parser.add_argument("--poll-seconds", type=float, default=1.0)
    parser.add_argument("--parse-source", help=argparse.SUPPRESS)
    parser.add_argument("--extension", help=argparse.SUPPRESS)
    arguments = parser.parse_args()
    if arguments.parse_source is not None:
        if arguments.extension is None:
            raise SystemExit(2)
        raise SystemExit(_parse_source_cli(arguments.parse_source, arguments.extension))
    settings = Settings()
    engine = create_database_engine(settings)
    try:
        while True:
            worked = run_once(engine, settings)
            if arguments.once:
                return
            if not worked:
                time.sleep(max(0.1, arguments.poll_seconds))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
