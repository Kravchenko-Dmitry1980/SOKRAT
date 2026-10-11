"""Private upload persistence with generated names and strict file bounds."""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path
from uuid import UUID, uuid4

from starlette.datastructures import FormData, Headers, UploadFile
from starlette.formparsers import MultiPartParser
from starlette.requests import Request

from ...config import PROJECT_ROOT
from .importer import (
    MEDIA_TYPES,
    ImportFileError,
    validate_docx_file,
    validate_docx_magic,
    validate_media_magic,
    validate_pdf_magic,
    validate_text_bytes,
)

UPLOAD_CHUNK_BYTES = 64 * 1024
MAX_UPLOAD_FIELDS = 2
MAX_UPLOAD_FIELD_BYTES = 8192


class UploadTooLarge(ImportFileError):
    """The caller exceeded the selected format limit."""


class PrivateMultiPartParser(MultiPartParser):
    """Starlette parser that rolls upload spool files into the private root."""

    def __init__(
        self,
        headers: Headers,
        stream: AsyncGenerator[bytes, None],
        *,
        private_directory: Path,
    ) -> None:
        self.private_directory = private_directory
        super().__init__(
            headers,
            stream,
            max_files=1,
            max_fields=MAX_UPLOAD_FIELDS,
            max_part_size=MAX_UPLOAD_FIELD_BYTES,
        )

    def on_headers_finished(self) -> None:
        super().on_headers_finished()
        upload = self._current_part.file
        if upload is None:
            return
        private_spool = tempfile.SpooledTemporaryFile(
            max_size=self.spool_max_size,
            mode="w+b",
            dir=self.private_directory,
        )
        old_spool = upload.file
        try:
            old_spool.close()
            upload.file = private_spool
            self._files_to_close_on_error[-1] = private_spool
        except BaseException:
            private_spool.close()
            raise


async def parse_private_upload_form(request: Request, root: Path) -> FormData:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().casefold() != (
        "multipart/form-data"
    ):
        raise ImportFileError("unsupported_upload_media_type", "Ожидается multipart/form-data.")
    private_root = _private_root(root)
    parser = PrivateMultiPartParser(
        request.headers,
        request.stream(),
        private_directory=private_root,
    )
    return await parser.parse()


def _extension_for_name(display_name: str) -> str:
    normalized = display_name.strip()
    if (
        not normalized
        or len(normalized) > 300
        or "/" in normalized
        or "\\" in normalized
        or any(ord(character) < 32 or ord(character) == 127 for character in normalized)
        or normalized in {".", ".."}
    ):
        raise ImportFileError("invalid_display_name", "Укажите имя файла без пути.")
    extension = Path(normalized).suffix.casefold()
    if extension not in MEDIA_TYPES:
        raise ImportFileError(
            "unsupported_file_type", "Поддерживаются PDF, DOCX, TXT, WAV, MP3, MP4 и WEBM."
        )
    return extension


def _private_root(root: Path) -> Path:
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
    raise ImportFileError(
        "public_storage_forbidden", "Для исходных файлов требуется private storage."
    )


def _check_magic(extension: str, prefix: bytes) -> None:
    if extension == ".pdf":
        validate_pdf_magic(prefix)
    elif extension == ".docx":
        validate_docx_magic(prefix)
    elif extension == ".txt":
        if b"\x00" in prefix:
            raise ImportFileError("file_type_mismatch", "TXT содержит недопустимые данные.")
    elif extension in {".wav", ".mp3", ".mp4", ".webm"}:
        validate_media_magic(extension, prefix)


async def store_upload(
    upload: UploadFile,
    *,
    root: Path,
    display_name: str,
    declared_media_type: str,
) -> tuple[UUID, int, str, Path, str]:
    extension = _extension_for_name(display_name)
    expected_media_type, max_bytes = MEDIA_TYPES[extension]
    if declared_media_type.strip().casefold() != expected_media_type:
        raise ImportFileError("media_type_mismatch", "Тип файла не совпадает с расширением.")
    if (upload.content_type or "").strip().casefold() != expected_media_type:
        raise ImportFileError(
            "media_type_mismatch", "Тип multipart-файла не совпадает с расширением."
        )

    private_root = _private_root(root)
    storage_key = uuid4()
    temporary_path = private_root / f".upload-{uuid4().hex}.part"
    final_path = private_root / f"{storage_key.hex}{extension}"
    digest = hashlib.sha256()
    total = 0
    prefix = bytearray()
    magic_validated = False
    moved = False
    try:
        with temporary_path.open("xb") as output:
            while chunk := await upload.read(UPLOAD_CHUNK_BYTES):
                total += len(chunk)
                if total > max_bytes:
                    raise UploadTooLarge("file_too_large", "Файл превышает разрешённый размер.")
                if len(prefix) < 1024:
                    prefix.extend(chunk[: 1024 - len(prefix)])
                    minimum_header = {
                        ".docx": 4,
                        ".wav": 12,
                        ".mp4": 8,
                        ".webm": 4,
                        ".mp3": 3,
                    }.get(extension, 5)
                    if len(prefix) >= minimum_header:
                        _check_magic(extension, bytes(prefix))
                        magic_validated = True
                digest.update(chunk)
                output.write(chunk)
            output.flush()
            os.fsync(output.fileno())
        if total == 0:
            raise ImportFileError("empty_file", "Пустой файл не принимается.")
        if not magic_validated:
            _check_magic(extension, bytes(prefix))
        if extension == ".txt":
            validate_text_bytes(temporary_path.read_bytes())
        elif extension == ".docx":
            validate_docx_file(str(temporary_path))
        os.replace(temporary_path, final_path)
        moved = True
        return storage_key, total, digest.hexdigest(), final_path, extension
    except BaseException:
        try:
            temporary_path.unlink(missing_ok=True)
            if moved:
                final_path.unlink(missing_ok=True)
        finally:
            raise
