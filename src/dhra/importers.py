"""Bringing in more than one file at a time: ZIP archives, PAGE XML (the
Transkribus/Kraken exchange format) and IIIF manifests."""

from __future__ import annotations

import io
import json
import logging
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Callable

from defusedxml.ElementTree import fromstring as parse_xml  # refuses entity declarations and external references

from dhra.event_watch import EventWatchError, check_feed_url, fetch_public
from dhra.ocr import OCRError, prepare_image
from dhra.repo import DHRARepo
from dhra.transcribe import TeiTranscriber, TranscriptionResult, UnreadTranscriber, check_extracted, text_budget

log = logging.getLogger(__name__)

MAX_MEMBERS = 500
MAX_MEMBER_BYTES = 40 * 1024 * 1024
MAX_TOTAL_BYTES = 400 * 1024 * 1024
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".tif": "image/tiff", ".tiff": "image/tiff"}
TEXT_SUFFIXES = {".txt", ".md"}
XML_SUFFIXES = {".xml", ".tei"}


class ImportRefused(Exception):
    """User-facing text."""


def _local(element: ET.Element) -> str:
    return element.tag.rsplit("}", 1)[-1]


def is_page_xml(data: bytes) -> bool:
    try:
        return _local(parse_xml(data)) == "PcGts"
    except (ET.ParseError, ValueError, RecursionError):
        return False


class PageXmlTranscriber:
    """Line texts of a PAGE XML file, regions in the file's reading order
    where it states one, otherwise in document order."""

    producer_version = "1"

    def transcribe(self, data: bytes) -> TranscriptionResult:
        result = self._read(data)
        check_extracted(result.text)
        return result

    def _read(self, data: bytes) -> TranscriptionResult:
        root = parse_xml(data)
        regions = [e for e in root.iter() if _local(e) == "TextRegion"]
        order = {e.get("regionRef"): int(e.get("index", 0)) for e in root.iter()
                 if _local(e) == "RegionRefIndexed" and str(e.get("index", "0")).isdigit()}
        regions.sort(key=lambda r: order.get(r.get("id"), len(order)))

        def unicode_of(element: ET.Element) -> str | None:
            for equivalent in element:
                if _local(equivalent) == "TextEquiv":
                    for node in equivalent:
                        if _local(node) == "Unicode":
                            return node.text or ""
            return None

        blocks = []
        for region in regions:
            lines = [text for line in region if _local(line) == "TextLine" and (text := unicode_of(line)) is not None]
            block = "\n".join(lines) if lines else (unicode_of(region) or "")
            if block.strip():
                blocks.append(block)
        creator = next((e.text for e in root.iter() if _local(e) == "Creator" and e.text), "")
        return TranscriptionResult(text="\n\n".join(blocks), producer="page_xml",
                                   producer_version=f"{self.producer_version} ({creator[:80]})" if creator else self.producer_version)


def ingest_xml(repo: DHRARepo, data: bytes, **kwargs) -> tuple[str, str]:
    if is_page_xml(data):
        return repo._ingest(data, transcriber=PageXmlTranscriber(), media_type="application/vnd.prima.page+xml",
                            method="manual_upload", **kwargs)
    return repo.ingest_tei(data, **kwargs)


@dataclass
class ImportReport:
    added: list[tuple[str, str]] = field(default_factory=list)  # (file name, item id)
    paired: list[str] = field(default_factory=list)  # PAGE files attached to their image
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (file name, why)


def import_zip(repo: DHRARepo, data: bytes, *, room: Callable[[int, int], str | None] = lambda files, text: None, **kwargs) -> ImportReport:
    """Nothing is unpacked to disk and no name from the archive is used as a
    path. A PAGE XML file with the same name as an image in the archive becomes
    that image's transcription."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
        members = [m for m in archive.infolist() if not m.is_dir()
                   and not any(p.startswith((".", "__MACOSX")) for p in PurePosixPath(m.filename).parts)]
    except (zipfile.BadZipFile, ValueError, OSError) as exc:
        raise ImportRefused("This is not a readable ZIP archive.") from exc
    if len(members) > MAX_MEMBERS:
        raise ImportRefused(f"At most {MAX_MEMBERS} files per archive.")
    if sum(m.file_size for m in members) > MAX_TOTAL_BYTES:
        raise ImportRefused("The unpacked archive would be too large.")

    report = ImportReport()
    images: dict[str, str] = {}  # file stem -> item id
    # images first, so that their PAGE files find them
    members.sort(key=lambda m: (PurePosixPath(m.filename).suffix.lower() in XML_SUFFIXES, m.filename))
    total = 0
    for member in members:
        path = PurePosixPath(member.filename)
        name, suffix = member.filename[-200:], path.suffix.lower()
        if suffix not in {*IMAGE_TYPES, *TEXT_SUFFIXES, *XML_SUFFIXES, ".pdf"}:
            report.skipped.append((name, "unsupported file type"))
            continue
        try:
            with archive.open(member) as handle:
                content = handle.read(MAX_MEMBER_BYTES + 1)  # the size in the directory may lie
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError) as exc:
            report.skipped.append((name, f"could not be unpacked ({type(exc).__name__})"))
            continue
        total += len(content)
        if total > MAX_TOTAL_BYTES:
            raise ImportRefused("The unpacked archive is too large; the files before this point were added.")
        if not content or len(content) > MAX_MEMBER_BYTES:
            report.skipped.append((name, "empty" if not content else "too large"))
            continue
        fields = {**kwargs, "original_reference": kwargs.get("original_reference") or name}
        try:
            if suffix in XML_SUFFIXES and path.stem in images and is_page_xml(content):
                result = PageXmlTranscriber().transcribe(content)
                if (refusal := room(0, len(result.text.encode()))) is not None:
                    raise ImportRefused(refusal)
                repo.create_representation(item_id=images[path.stem], kind="transcription", producer=result.producer,
                                           producer_version=result.producer_version, text=result.text)
                report.paired.append(name)
                continue
            if (refusal := room(len(content), len(content) if suffix in TEXT_SUFFIXES else 0)) is not None:
                raise ImportRefused(refusal)
            def extracted(size: int) -> None:  # text hidden in a PDF or XML counts like any other text
                if (refused := room(0, size)) is not None:
                    raise ImportRefused(refused)

            if suffix in IMAGE_TYPES:
                prepare_image(content)
                item_id, _ = repo.ingest_image(content, media_type=IMAGE_TYPES[suffix], transcriber=UnreadTranscriber(), **fields)
                images[path.stem] = item_id
            elif suffix == ".pdf":
                with text_budget(extracted):
                    item_id, _ = repo.ingest_pdf(content, **fields)
            elif suffix in XML_SUFFIXES:
                with text_budget(extracted):
                    item_id, _ = ingest_xml(repo, content, **fields)
            else:
                item_id, _ = repo.ingest_text(content.decode("utf-8"), **fields)
        except ImportRefused:
            if not report.added:
                raise
            report.skipped.append((name, "storage limit reached"))
            break
        except (OCRError, ET.ParseError, subprocess.SubprocessError, ValueError, RecursionError, OSError) as exc:
            log.warning("archive member rejected: %s", type(exc).__name__)
            report.skipped.append((name, "could not be read"))
            continue
        report.added.append((name, item_id))
    return report


def file_kind(name: str) -> str | None:
    suffix = PurePosixPath(name).suffix.lower()
    return ("zip" if suffix == ".zip" else "pdf" if suffix == ".pdf" else "image" if suffix in IMAGE_TYPES
            else "xml" if suffix in XML_SUFFIXES else "text" if suffix in TEXT_SUFFIXES | {".csv", ".tsv", ".json"} else None)


def add_file(repo: DHRARepo, name: str, content: bytes, *, room: Callable[[int], str | None] = lambda size: None, **kwargs) -> None:
    """One downloaded file as a source (or, for a ZIP, as many)."""
    def extracted(size: int) -> None:
        if (refused := room(size)) is not None:
            raise ImportRefused(refused)

    kind = file_kind(name)
    if kind == "zip":
        import_zip(repo, content, room=lambda files, text=0: room(max(files, text)), **kwargs)
    elif kind == "pdf":
        with text_budget(extracted):
            repo.ingest_pdf(content, **kwargs)
    elif kind == "image":
        prepare_image(content)
        repo.ingest_image(content, media_type=IMAGE_TYPES[PurePosixPath(name).suffix.lower()], transcriber=UnreadTranscriber(), **kwargs)
    elif kind == "xml":
        with text_budget(extracted):
            ingest_xml(repo, content, **kwargs)
    elif kind == "text":
        repo.ingest_text(content.decode("utf-8"), **kwargs)
    else:
        raise ImportRefused("This kind of file cannot be added.")


# --- IIIF ---------------------------------------------------------------------


@dataclass(frozen=True)
class Canvas:
    label: str
    image_url: str
    canvas_id: str


def _label(value: object) -> str:
    """IIIF labels: a string (v2), or {"language": [strings]} (v3)."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        value = value.get("@value") or next(iter(value.values()), "")
    if isinstance(value, list):
        value = value[0] if value else ""
        return _label(value)
    return str(value or "")


def parse_manifest(manifest: object) -> tuple[str, str | None, list[Canvas]]:
    """(title, licence, canvases) of a IIIF Presentation 2 or 3 manifest."""
    if not isinstance(manifest, dict):
        raise ImportRefused("This is not a IIIF manifest.")
    licence = manifest.get("rights") or manifest.get("license")
    licence = licence[0] if isinstance(licence, list) and licence else licence
    canvases: list[Canvas] = []
    try:
        if "items" in manifest:  # version 3
            for canvas in manifest["items"]:
                body = canvas["items"][0]["items"][0]["body"]
                body = body[0] if isinstance(body, list) else body
                canvases.append(Canvas(_label(canvas.get("label")), _sized(body), str(canvas.get("id", ""))))
        else:
            for canvas in manifest["sequences"][0]["canvases"]:
                canvases.append(Canvas(_label(canvas.get("label")), _sized(canvas["images"][0]["resource"]), str(canvas.get("@id", ""))))
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ImportRefused("This manifest has a structure DHRA does not understand.") from exc
    if not canvases:
        raise ImportRefused("This manifest lists no pages.")
    return _label(manifest.get("label"))[:300], str(licence)[:300] if licence else None, canvases


def _sized(resource: dict) -> str:
    """Through the image service if there is one, at a bounded size."""
    service = resource.get("service")
    service = service[0] if isinstance(service, list) and service else service
    if isinstance(service, dict) and (base := service.get("@id") or service.get("id")):
        return f"{str(base).rstrip('/')}/full/!2400,2400/0/default.jpg"
    return str(resource.get("id") or resource["@id"])


MAX_MANIFEST_BYTES = 5_000_000
MAX_CANVASES_PER_RUN = 30


def import_iiif(repo: DHRARepo, url: str, *, pages: Callable[[int], list[int]], access_basis: str,
                room: Callable[[int], str | None] = lambda size: None, fetch: Callable[..., bytes] = fetch_public,
                redistributable: bool | None = None) -> ImportReport:
    """Fetches the chosen pages of a manifest as unread image sources. `pages`
    turns the number of canvases into the 1-based numbers wanted."""
    try:
        check_feed_url(url, resolve=False)
        manifest = json.loads(fetch(url, "IIIF manifest", max_bytes=MAX_MANIFEST_BYTES))
    except EventWatchError as exc:
        raise ImportRefused("The manifest could not be fetched from a public address.") from exc
    except (ValueError, RecursionError) as exc:
        raise ImportRefused("The address did not return a IIIF manifest.") from exc
    title, licence, canvases = parse_manifest(manifest)
    numbers = pages(len(canvases))
    if len(numbers) > MAX_CANVASES_PER_RUN:
        raise ImportRefused(f"This manifest has {len(canvases)} pages; choose at most {MAX_CANVASES_PER_RUN} at a time.")
    report = ImportReport()
    source = (title or "IIIF")[:200]
    for number in numbers:
        canvas = canvases[number - 1]
        name = f"{number}: {canvas.label[:80]}"
        try:
            image = fetch(canvas.image_url, name, max_bytes=MAX_MEMBER_BYTES, timeout=60.0)
            if (refusal := room(len(image))) is not None:
                report.skipped.append((name, refusal))
                break
            prepare_image(image)
        except (EventWatchError, OCRError) as exc:
            log.warning("IIIF page rejected: %s", exc)
            report.skipped.append((name, "could not be fetched or is not an image"))
            continue
        media = "image/png" if image.startswith(b"\x89PNG") else "image/tiff" if image[:2] in (b"II", b"MM") else "image/jpeg"
        item_id, _ = repo._ingest(image, transcriber=UnreadTranscriber(), media_type=media, source_id=source, method="download",
                                  access_basis=access_basis, licence_id=licence, redistributable=redistributable,
                                  original_reference=f"{url} # {canvas.canvas_id or number}"[:500])
        report.added.append((name, item_id))
    return report
