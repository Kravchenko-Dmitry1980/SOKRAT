"""Bounded, offline parsers for private PDF, DOCX, and TXT source assets."""

from __future__ import annotations

import hashlib
import re
import stat
import zipfile
from dataclasses import dataclass
from pathlib import PurePosixPath, PureWindowsPath
from xml.etree import ElementTree

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_DOCX_BYTES = 50 * 1024 * 1024
MAX_TEXT_BYTES = 10 * 1024 * 1024
MAX_MEDIA_BYTES = 100 * 1024 * 1024
MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024
MAX_DOCX_ENTRIES = 1000
MAX_PDF_PAGES = 1000
PARSER_VERSION = "sokrat-import-2"
MIN_REVIEW_CHARS = 80
MAX_FRAGMENT_CHARS = 100_000
MAX_TOTAL_EXTRACTED_CHARS = 20_000_000
MAX_PDF_TEXT_OPERAND_UNITS_PER_PAGE = 100_000
MAX_TOTAL_PDF_TEXT_OPERAND_UNITS = 20_000_000
MAX_PDF_OBJECTS = 100_000
DOCX_TOP_LEVEL_PARTS = {"_rels", "customXml", "docProps", "word"}

MEDIA_TYPES = {
    ".pdf": ("application/pdf", MAX_PDF_BYTES),
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        MAX_DOCX_BYTES,
    ),
    ".txt": ("text/plain", MAX_TEXT_BYTES),
    ".wav": ("audio/wav", MAX_MEDIA_BYTES),
    ".mp3": ("audio/mpeg", MAX_MEDIA_BYTES),
    ".mp4": ("video/mp4", MAX_MEDIA_BYTES),
    ".webm": ("video/webm", MAX_MEDIA_BYTES),
}


class ImportFileError(ValueError):
    """A source is invalid or exceeds an explicit parsing bound."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class ExtractedSegment:
    text: str
    locator: dict[str, int | str | None]
    title: str


@dataclass(frozen=True)
class ParsedDocument:
    page_count: int | None
    segments: tuple[ExtractedSegment, ...]
    quality_state: str
    quality_report: dict[str, object]
    text_based: bool


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def validate_pdf_magic(prefix: bytes) -> None:
    if b"%PDF-" not in prefix[:1024]:
        raise ImportFileError("file_type_mismatch", "Загруженный файл не является PDF.")


def validate_docx_magic(prefix: bytes) -> None:
    if not prefix.startswith(b"PK\x03\x04"):
        raise ImportFileError("file_type_mismatch", "Загруженный файл не является DOCX.")


def validate_media_magic(extension: str, prefix: bytes) -> None:
    valid = {
        ".wav": len(prefix) >= 12 and prefix[:4] == b"RIFF" and prefix[8:12] == b"WAVE",
        ".mp3": prefix.startswith(b"ID3")
        or (len(prefix) >= 2 and prefix[0] == 0xFF and prefix[1] & 0xE0 == 0xE0),
        ".mp4": len(prefix) >= 8 and prefix[4:8] == b"ftyp",
        ".webm": prefix.startswith(b"\x1a\x45\xdf\xa3"),
    }.get(extension, False)
    if not valid:
        raise ImportFileError("file_type_mismatch", "Формат медиафайла не распознан.")


def validate_docx_file(path: str) -> None:
    archive = _validate_docx_archive(path)
    archive.close()


def validate_text_bytes(data: bytes) -> str:
    if b"\x00" in data:
        raise ImportFileError("file_type_mismatch", "Текстовый файл содержит недопустимые данные.")
    try:
        text = data.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as error:
        raise ImportFileError(
            "invalid_text_encoding", "TXT должен быть в кодировке UTF-8."
        ) from error
    sample = text.lstrip()[:512].casefold()
    if sample.startswith(("<!doctype html", "<html", "<svg")):
        raise ImportFileError("file_type_mismatch", "HTML и SVG не принимаются как TXT.")
    return text


def _validate_docx_archive(path: str) -> zipfile.ZipFile:
    try:
        archive = zipfile.ZipFile(path)
        entries = archive.infolist()
    except (OSError, zipfile.BadZipFile) as error:
        raise ImportFileError("invalid_docx_archive", "DOCX архив повреждён.") from error

    if len(entries) == 0 or len(entries) > MAX_DOCX_ENTRIES:
        archive.close()
        raise ImportFileError("docx_entry_limit", "DOCX содержит недопустимое число файлов.")
    total_uncompressed = 0
    seen: set[str] = set()
    for entry in entries:
        name = entry.filename
        path_parts = PurePosixPath(name)
        windows_parts = PureWindowsPath(name)
        mode = entry.external_attr >> 16
        raw_parts = name.rstrip("/").split("/")
        valid_root_content_types = raw_parts == ["[Content_Types].xml"] and not entry.is_dir()
        if (
            not name
            or "\\" in name
            or "\x00" in name
            or path_parts.is_absolute()
            or windows_parts.is_absolute()
            or bool(windows_parts.drive)
            or any(part in {"", ".", ".."} or ":" in part for part in raw_parts)
            or stat.S_ISLNK(mode)
            or name in seen
            or (raw_parts[0] == "[Content_Types].xml" and not valid_root_content_types)
            or (raw_parts[0] != "[Content_Types].xml" and raw_parts[0] not in DOCX_TOP_LEVEL_PARTS)
        ):
            archive.close()
            raise ImportFileError("unsafe_docx_archive", "DOCX содержит небезопасный путь.")
        seen.add(name)
        total_uncompressed += entry.file_size
        lowered = name.casefold()
        if any(
            marker in lowered
            for marker in ("vbaproject", "word/embeddings/", "word/activex/", "oleobject")
        ):
            archive.close()
            raise ImportFileError("active_docx_content", "DOCX содержит активный объект.")
    if total_uncompressed > MAX_DOCX_UNCOMPRESSED:
        archive.close()
        raise ImportFileError("docx_uncompressed_limit", "DOCX превышает лимит распаковки.")
    if "[Content_Types].xml" not in seen or "word/document.xml" not in seen:
        archive.close()
        raise ImportFileError("invalid_docx_archive", "DOCX не содержит основной документ.")

    relationship_names = [name for name in seen if name.casefold().endswith(".rels")]
    for rel_name in relationship_names:
        if rel_name not in seen:
            continue
        try:
            rel_info = archive.getinfo(rel_name)
            if rel_info.file_size > 1024 * 1024:
                archive.close()
                raise ImportFileError(
                    "docx_relationship_limit", "DOCX содержит слишком большие связи."
                )
            rels = _xml_root(archive.read(rel_info))
        except (
            ElementTree.ParseError,
            KeyError,
            OSError,
            RuntimeError,
            zipfile.BadZipFile,
        ) as error:
            archive.close()
            raise ImportFileError(
                "invalid_docx_relationships", "DOCX содержит ошибочные связи."
            ) from error
        except ImportFileError:
            archive.close()
            raise
        if any(
            value.casefold() == "external"
            for node in rels.iter()
            for value in (node.attrib.get("TargetMode", ""),)
        ):
            archive.close()
            raise ImportFileError("external_docx_relationship", "Внешние ссылки в DOCX запрещены.")
    return archive


def _xml_root(data: bytes) -> ElementTree.Element:
    lowered = data.lower()
    if b"<!doctype" in lowered or b"<!entity" in lowered:
        raise ImportFileError("unsafe_docx_xml", "DTD и внешние сущности в DOCX запрещены.")
    try:
        return ElementTree.fromstring(data)
    except ElementTree.ParseError as error:
        raise ImportFileError(
            "invalid_docx_xml", "DOCX содержит ошибочную XML разметку."
        ) from error


def _quality_report(
    segments: list[ExtractedSegment], page_count: int | None
) -> tuple[str, dict[str, object]]:
    if not segments:
        return "ocr_required", {
            "sampled_segments": 0,
            "low_text_segments": 0,
            "warnings": ["no_extractable_text", "ocr_not_performed"],
        }
    sample_count = min(5, len(segments))
    if sample_count >= 3:
        indices = sorted(
            {
                round(index * (len(segments) - 1) / (sample_count - 1))
                for index in range(sample_count)
            }
        )
    else:
        indices = list(range(sample_count))
    sampled = [segments[index] for index in indices]
    counts = [len(segment.text.strip()) for segment in sampled]
    low_text = sum(count < MIN_REVIEW_CHARS for count in counts)
    warnings: list[str] = []
    if low_text:
        warnings.append("sample_contains_little_text")
    if any("\ufffd" in segment.text for segment in sampled):
        warnings.append("replacement_characters_detected")
    if page_count is not None and page_count > len(segments):
        warnings.append("some_pages_have_no_extractable_text")
    if warnings:
        state = "needs_review"
    else:
        state = "ready_for_review"
    return state, {
        "sampled_segments": len(sampled),
        "sampled_character_counts": counts,
        "sampled_locators": [segment.locator for segment in sampled],
        "low_text_segments": low_text,
        "warnings": warnings,
    }


def _limit_segment(text: str, total_seen: int) -> str:
    remaining = max(0, MAX_TOTAL_EXTRACTED_CHARS - total_seen)
    return text[: min(MAX_FRAGMENT_CHARS, remaining)]


def _limit_pdf_text_operand(operator: bytes, operands: object, limit: int) -> tuple[int, bool]:
    if not isinstance(operands, list):
        return 0, False
    if operator == b"TJ":
        if not operands or not isinstance(operands[0], (list, ArrayObject)):
            return 0, False
        text_items = operands[0]
        total_units = sum(len(item) for item in text_items if isinstance(item, (str, bytes)))
        if total_units <= limit:
            return total_units, False
        limited_items: list[object] = []
        remaining = limit
        for item in text_items:
            if isinstance(item, (str, bytes)):
                if remaining <= 0:
                    break
                prefix = item[:remaining]
                if prefix:
                    limited_items.append(prefix)
                    remaining -= len(prefix)
                if len(prefix) < len(item):
                    break
            else:
                limited_items.append(item)
        text_items[:] = limited_items
        return limit, True
    if operator in {b"Tj", b"'", b'"'}:
        text_index = 2 if operator == b'"' else 0
        if text_index < len(operands) and isinstance(operands[text_index], (str, bytes)):
            text = operands[text_index]
            if len(text) <= limit:
                return len(text), False
            operands[text_index] = text[:limit]
            return limit, True
    return 0, False


def _reject_active_pdf_content(reader: PdfReader) -> None:
    forbidden_keys = {
        "/AA",
        "/AF",
        "/EmbeddedFiles",
        "/EF",
        "/JavaScript",
        "/JS",
        "/Launch",
        "/Movie",
        "/OpenAction",
        "/RichMedia",
        "/SubmitForm",
        "/ImportData",
        "/URI",
        "/XFA",
    }
    forbidden_actions = {"/URI", "/GoToR", "/GoToE", "/Launch", "/SubmitForm", "/ImportData"}
    pending: list[object] = [reader.trailer]
    visited_indirect: set[tuple[int, int]] = set()
    visited_direct: set[int] = set()
    node_count = 0
    while pending:
        value = pending.pop()
        node_count += 1
        if node_count > MAX_PDF_OBJECTS:
            raise ImportFileError("pdf_object_limit", "PDF превышает лимит структуры объектов.")
        if isinstance(value, IndirectObject):
            reference = (value.idnum, value.generation)
            if reference in visited_indirect:
                continue
            visited_indirect.add(reference)
            value = value.get_object()
        if isinstance(value, DictionaryObject):
            direct_id = id(value)
            if direct_id in visited_direct:
                continue
            visited_direct.add(direct_id)
            for key, child in value.items():
                key_text = str(key)
                if key_text in forbidden_keys or (
                    key_text == "/S" and str(child) in forbidden_actions
                ):
                    raise ImportFileError(
                        "active_pdf_content", "PDF содержит активное или внешнее содержимое."
                    )
                pending.append(child)
        elif isinstance(value, ArrayObject):
            direct_id = id(value)
            if direct_id in visited_direct:
                continue
            visited_direct.add(direct_id)
            pending.extend(value)


def parse_pdf(path: str) -> ParsedDocument:
    try:
        reader = PdfReader(path, strict=True)
        if reader.is_encrypted:
            raise ImportFileError("encrypted_pdf_unsupported", "Зашифрованный PDF не принимается.")
        _reject_active_pdf_content(reader)
        page_count = len(reader.pages)
        if page_count < 1 or page_count > MAX_PDF_PAGES:
            raise ImportFileError("pdf_page_limit", "PDF должен содержать от 1 до 1000 страниц.")
        has_labels = "/PageLabels" in reader.trailer["/Root"]
        labels = reader.page_labels if has_labels else [None] * page_count
        segments: list[ExtractedSegment] = []
        total = 0
        total_text_units = 0
        text_truncated = False
        for page_index, page in enumerate(reader.pages):
            page_limit = min(
                MAX_PDF_TEXT_OPERAND_UNITS_PER_PAGE,
                MAX_TOTAL_PDF_TEXT_OPERAND_UNITS - total_text_units,
            )
            page_text_units = 0

            def enforce_text_limit(
                operator: bytes,
                operands: object,
                *_: object,
                page_limit: int = page_limit,
            ) -> None:
                nonlocal page_text_units, text_truncated, total_text_units
                remaining = max(0, page_limit - page_text_units)
                consumed, truncated = _limit_pdf_text_operand(operator, operands, remaining)
                page_text_units += consumed
                total_text_units += consumed
                text_truncated |= truncated

            text = page.extract_text(visitor_operand_before=enforce_text_limit) or ""
            text = _limit_segment(text, total)
            total += len(text)
            if text.strip():
                label = labels[page_index] if page_index < len(labels) else None
                segments.append(
                    ExtractedSegment(
                        text=text,
                        locator={
                            "kind": "pdf",
                            "pdf_page_index": page_index,
                            "printed_page_label": str(label)[:100] if label is not None else None,
                            "fragment_id": None,
                        },
                        title=f"Страница {page_index + 1}",
                    )
                )
        state, report = _quality_report(segments, page_count)
        if any(len(segment.text) >= MAX_FRAGMENT_CHARS for segment in segments):
            report["warnings"] = [*report["warnings"], "page_text_truncated"]
            state = "needs_review"
        if text_truncated and "page_text_truncated" not in report["warnings"]:
            report["warnings"] = [*report["warnings"], "page_text_truncated"]
            state = "needs_review"
        if total >= MAX_TOTAL_EXTRACTED_CHARS:
            report["warnings"] = [*report["warnings"], "document_text_truncated"]
            state = "needs_review"
        report["page_count"] = page_count
        report["parser_version"] = PARSER_VERSION
        return ParsedDocument(page_count, tuple(segments), state, report, False)
    except ImportFileError:
        raise
    except Exception as error:
        raise ImportFileError("invalid_pdf", "PDF не удалось безопасно прочитать.") from error


def parse_text(text: str) -> ParsedDocument:
    paragraphs = [
        paragraph.strip() for paragraph in re.split(r"\n\s*\n", text) if paragraph.strip()
    ]
    if not paragraphs and text.strip():
        paragraphs = [text.strip()]
    segments = [
        ExtractedSegment(
            text=value[:MAX_FRAGMENT_CHARS],
            locator={"kind": "text", "chapter_id": None, "paragraph_index": index},
            title=f"Абзац {index + 1}",
        )
        for index, value in enumerate(paragraphs)
    ]
    if sum(len(segment.text) for segment in segments) > MAX_TOTAL_EXTRACTED_CHARS:
        segments = []
        total = 0
        for segment in [
            ExtractedSegment(
                text=value,
                locator={"kind": "text", "chapter_id": None, "paragraph_index": index},
                title=f"Абзац {index + 1}",
            )
            for index, value in enumerate(paragraphs)
        ]:
            limited = _limit_segment(segment.text, total)
            if not limited:
                break
            segments.append(ExtractedSegment(limited, segment.locator, segment.title))
            total += len(limited)
    state, report = _quality_report(segments, None)
    if any(len(segment.text) >= MAX_FRAGMENT_CHARS for segment in segments):
        report["warnings"] = [*report["warnings"], "paragraph_text_truncated"]
        state = "needs_review"
    report["segment_count"] = len(segments)
    report["parser_version"] = PARSER_VERSION
    return ParsedDocument(None, tuple(segments), state, report, True)


def parse_docx(path: str) -> ParsedDocument:
    archive = _validate_docx_archive(path)
    try:
        info = archive.getinfo("word/document.xml")
        if info.file_size > 20 * 1024 * 1024:
            raise ImportFileError("docx_document_limit", "Основной текст DOCX превышает лимит.")
        root = _xml_root(archive.read(info))
    except ImportFileError:
        raise
    except (KeyError, RuntimeError, OSError, zipfile.BadZipFile) as error:
        raise ImportFileError(
            "invalid_docx_archive", "DOCX не удалось безопасно прочитать."
        ) from error
    finally:
        archive.close()

    namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    segments: list[ExtractedSegment] = []
    total = 0
    for index, paragraph in enumerate(root.iter(f"{namespace}p")):
        text = "".join(node.text or "" for node in paragraph.iter(f"{namespace}t")).strip()
        if not text:
            continue
        text = _limit_segment(text, total)
        total += len(text)
        if text:
            segments.append(
                ExtractedSegment(
                    text=text,
                    locator={"kind": "text", "chapter_id": None, "paragraph_index": index},
                    title=f"Абзац {index + 1}",
                )
            )
        if total >= MAX_TOTAL_EXTRACTED_CHARS:
            break
    state, report = _quality_report(segments, None)
    if total >= MAX_TOTAL_EXTRACTED_CHARS or any(
        len(segment.text) >= MAX_FRAGMENT_CHARS for segment in segments
    ):
        report["warnings"] = [*report["warnings"], "document_text_truncated"]
        state = "needs_review"
    report["segment_count"] = len(segments)
    report["parser_version"] = PARSER_VERSION
    return ParsedDocument(None, tuple(segments), state, report, True)


def parse_source(path: str, extension: str) -> ParsedDocument:
    if extension == ".pdf":
        return parse_pdf(path)
    if extension == ".docx":
        return parse_docx(path)
    if extension == ".txt":
        from pathlib import Path

        data = Path(path).read_bytes()
        if len(data) > MAX_TEXT_BYTES:
            raise ImportFileError("file_too_large", "TXT превышает лимит 10 МБ.")
        return parse_text(validate_text_bytes(data))
    raise ImportFileError("unsupported_file_type", "Поддерживаются только PDF, DOCX и TXT.")
