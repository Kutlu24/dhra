"""Pluggable transcription -- DHRA_BUILD_SPEC.md section 16 ("Transcription:
pluggable; Tesseract baseline, interface designed for HTR engines
(Kraken/Transkribus) since manuscript material is the real target").

Every `Transcriber` returns a `TranscriptionResult` carrying its own
`producer`/`producer_version` -- callers pass these straight into
`DHRARepo.create_representation`, which rejects an unversioned one at
write time (section 4.3).

Phase 1 wires two real, working backends (plain text passthrough, and
PDF text extraction via the system `pdftotext`). Image OCR (Tesseract/
Kraken) is defined behind the same protocol but NOT wired in this
environment -- no OCR binary is installed/verified here. Faking that
integration would violate section 0 rule 4 ("prefer refusing to
guessing"); see OPEN_QUESTIONS.md.
"""

from __future__ import annotations

import io
import logging
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterator, Protocol

from defusedxml.ElementTree import fromstring as parse_xml  # refuses entity declarations and external references

from dhra import converter, sandbox
from dhra.models import Quality

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    producer: str
    producer_version: str
    quality: Quality | None = None


class Transcriber(Protocol):
    def transcribe(self, data: bytes) -> TranscriptionResult: ...


# no single document may yield more text than this, whatever the user's quota
MAX_EXTRACTED_BYTES = 20 * 1024 * 1024

_budget: ContextVar[Callable[[int], None] | None] = ContextVar("dhra_text_budget", default=None)


class ExtractionTooLarge(ValueError):
    """A document expands to more text than one source may hold."""


@contextmanager
def text_budget(check: Callable[[int], None]) -> Iterator[None]:
    """`check(bytes)` sees the size of any text extracted inside this block
    before it is stored, and raises to refuse it."""
    token = _budget.set(check)
    try:
        yield
    finally:
        _budget.reset(token)


def check_extracted(text: str) -> None:
    size = len(text.encode("utf-8"))
    if size > MAX_EXTRACTED_BYTES:
        raise ExtractionTooLarge("this file holds too much text")
    check = _budget.get()
    if check is not None:
        check(size)


# what a parser of untrusted files gets to see: never the application's keys and secrets
_PARSER_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TMP", "TEMP", "TESSDATA_PREFIX",
               "OMP_THREAD_LIMIT", "SYSTEMROOT", "WINDIR", "USERPROFILE", "LD_LIBRARY_PATH")


def parser_env() -> dict[str, str]:
    return {k: os.environ[k] for k in _PARSER_ENV if k in os.environ}


_IMAGE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff", b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+",
                b"GIF87a", b"GIF89a", b"BM", b"RIFF")
MAX_OCR_PIXELS = 80_000_000  # per page
# a TIFF can hold many pages, and Tesseract reads all of them
MAX_OCR_FRAMES = 200
MAX_OCR_TOTAL_PIXELS = 600_000_000


def require_image(data: bytes) -> None:
    """Tesseract reads any input it does not recognise as a *list of file
    names* and then reads those files. Only a real raster image may reach it."""
    from PIL import Image, ImageSequence

    refused = ValueError("this file is not a readable image")
    if not data.startswith(_IMAGE_MAGIC):
        raise refused
    too_large = ValueError("this image is too large to read")
    unreadable = (OSError, SyntaxError, KeyError, TypeError, EOFError, Image.DecompressionBombError)
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:  # verify() leaves the image unusable
            total = 0
            # only headers are read for TIFF pages; every page counts, not just the first
            for number, frame in enumerate(ImageSequence.Iterator(image), 1):
                pixels = frame.width * frame.height
                total += pixels
                if number > MAX_OCR_FRAMES or pixels > MAX_OCR_PIXELS or total > MAX_OCR_TOTAL_PIXELS:
                    raise too_large
    except unreadable as exc:
        raise refused from exc


# ceilings for one run of a parser of untrusted files (prlimit is part of util-linux; elsewhere there are none)
PARSER_MEMORY_BYTES = 3 * 1024**3
PARSER_CPU_SECONDS = 600  # all threads together
PARSER_FILE_BYTES = 512 * 1024**2


def confined(command: list[str], read: tuple[str, ...], write: tuple[str, ...]) -> list[str]:
    """DHRA_PARSER_SANDBOX: `auto` (default) confines the parser where the kernel
    can (dhra.sandbox), `required` refuses to parse where it can not, `off`."""
    mode = (os.environ.get("DHRA_PARSER_SANDBOX") or "auto").strip().lower()
    if mode == "off":
        return command
    version = 0 if getattr(sys, "frozen", False) else sandbox.abi()
    if mode == "required" and version < sandbox.FULL_ABI:
        raise OSError("the parser sandbox is required but this system can not confine a parser completely")
    if version < 1:
        return command
    if version < sandbox.FULL_ABI:
        log.warning("parser sandbox is partial on this kernel (Landlock ABI %d)", version)
    paths = [part for flag, group in (("--read", read), ("--write", write)) for path in group for part in (flag, path)]
    return [sys.executable, "-I", sandbox.__file__, *paths, "--", *command]


def limited(command: list[str], *, read: tuple[str, ...] = (), write: tuple[str, ...] = (),
            memory: int = PARSER_MEMORY_BYTES, cpu: int = PARSER_CPU_SECONDS) -> list[str]:
    """The command for one run of a parser of untrusted files: confined to the
    paths named, and under resource ceilings."""
    if shutil.which(command[0]) is None:  # a missing program keeps failing as before
        return command
    command = confined(command, read, write)
    tool = shutil.which("prlimit")
    if tool is None:
        return command
    return [tool, f"--as={memory}", f"--cpu={cpu}", f"--fsize={PARSER_FILE_BYTES}",
            "--core=0", "--", *command]


def read_output(path: Path | str, limit: int = PARSER_FILE_BYTES) -> bytes:
    """What a parser left behind, taken only if it is an ordinary file: never
    through a link to something the parser itself may not read."""
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0))
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise OSError("the parser's output is not an ordinary file of acceptable size")
        return handle.read(limit)


def _extract(command: list[str], out: Path) -> str:
    """Runs a text extractor that writes to `out`, stopping it as soon as the
    output passes the cap or the time limit."""
    proc = subprocess.Popen(limited(command, write=(str(out.parent),)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=parser_env())
    deadline = time.monotonic() + PROGRAM_TIMEOUT
    try:
        while True:
            try:
                code = proc.wait(timeout=0.05)
            except subprocess.TimeoutExpired:
                code = None
            if os.path.lexists(out) and out.lstat().st_size > MAX_EXTRACTED_BYTES:
                raise ExtractionTooLarge("this file holds too much text")
            if code is not None:
                break
            if time.monotonic() > deadline:  # a crafted file must not occupy a worker for ever
                raise subprocess.TimeoutExpired(command, PROGRAM_TIMEOUT)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    if code:
        raise subprocess.CalledProcessError(code, command)
    return read_output(out, MAX_EXTRACTED_BYTES).decode("utf-8", errors="replace")


class ManualTranscriber:
    """Text supplied by the researcher (manual_upload / already-transcribed
    text and TEI sources go through the format-specific transcribers
    below, not this one, but this is the honest baseline: a human
    already did the transcription, we are just recording it)."""

    producer_version = "1"

    def transcribe(self, data: bytes) -> TranscriptionResult:
        return TranscriptionResult(
            text=data.decode("utf-8"),
            producer="manual",
            producer_version=self.producer_version,
            quality=Quality(manually_corrected=True),
        )


PROGRAM_TIMEOUT = 120  # seconds


class PdfToTextTranscriber:
    """Real backend: shells out to the system `pdftotext` (poppler-utils).
    Not an OCR engine -- only extracts embedded text layers; a scanned
    PDF with no text layer will come back empty, which is a truthful
    result, not a failure to paper over."""

    def __init__(self, binary: str = "pdftotext"):
        self.binary = binary
        # with a converter service configured, the programs are not on this machine and the version comes with the answer
        self._remote = binary == "pdftotext" and converter.enabled()
        self._version = "" if self._remote else self._detect_version()

    def _detect_version(self) -> str:
        proc = subprocess.run([self.binary, "-v"], capture_output=True, text=True)
        first_line = (proc.stdout or proc.stderr).splitlines()[0] if (proc.stdout or proc.stderr) else ""
        return first_line.strip() or "unknown"

    def transcribe(self, data: bytes) -> TranscriptionResult:
        if self._remote:
            got = converter.pdf_text(data)
            check_extracted(got["text"])  # this installation's own quota, applied here as for a local read
            return TranscriptionResult(text=got["text"], producer=got["producer"], producer_version=got["producer_version"])
        with tempfile.TemporaryDirectory() as work:
            src, out = Path(work) / "in.pdf", Path(work) / "out.txt"
            src.write_bytes(data)
            extracted = _extract([self.binary, "-layout", str(src), str(out)], out).rstrip()
        check_extracted(extracted)
        # pdftotext appends a form-feed (page separator) after the last
        # page too, which renders as a stray control-picture glyph in a
        # browser -- an artifact of its page-delimiting convention, never
        # real source content, so stripped here rather than left for
        # every caller to rediscover.
        return TranscriptionResult(
            text=extracted,
            producer="pdftotext",
            producer_version=self._version,
        )


class TesseractTranscriber:
    """Real backend: shells out to the system `tesseract` binary
    (section 16's Tesseract baseline). Only the languages present in
    `tesseract --list-langs` are usable -- this is a baseline, general
    OCR engine, not the manuscript-specific HTR the spec's own note in
    section 16 flags as the real eventual target (Kraken/Transkribus);
    see OPEN_QUESTIONS.md.

    `Quality.mean_char_confidence` is approximated from tesseract's
    per-word confidence (its TSV output) -- the CLI does not expose true
    per-character confidence, and the approximation is recorded in
    `Quality.notes` rather than silently mislabelled."""

    def __init__(self, binary: str = "tesseract", lang: str = "eng"):
        self.binary = binary
        self.lang = lang
        self._remote = binary == "tesseract" and converter.enabled()
        self._version = "" if self._remote else self._detect_version()

    def _detect_version(self) -> str:
        proc = subprocess.run([self.binary, "--version"], capture_output=True, text=True)
        first_line = (proc.stdout or proc.stderr).splitlines()[0] if (proc.stdout or proc.stderr) else ""
        return first_line.strip() or "unknown"

    def transcribe(self, data: bytes) -> TranscriptionResult:
        require_image(data)
        if self._remote:
            got = converter.ocr(data, self.lang)
            check_extracted(got["text"])
            return TranscriptionResult(
                text=got["text"], producer=got["producer"], producer_version=got["producer_version"],
                quality=Quality(mean_char_confidence=got.get("mean_char_confidence"), notes=got.get("notes")))
        with tempfile.NamedTemporaryFile(suffix=".png") as src:
            src.write(data)
            src.flush()
            with tempfile.TemporaryDirectory() as out_dir:
                out_base = str(Path(out_dir) / "out")
                subprocess.run(
                    limited([self.binary, src.name, out_base, "-l", self.lang, "txt", "tsv"], read=(src.name,), write=(out_dir,)),
                    capture_output=True,
                    text=True,
                    check=True,
                    timeout=PROGRAM_TIMEOUT,
                    env=parser_env(),
                )
                text = read_output(out_base + ".txt", MAX_EXTRACTED_BYTES).decode("utf-8").strip()
                tsv_text = read_output(out_base + ".tsv").decode("utf-8")

        confidences: list[float] = []
        for line in tsv_text.splitlines()[1:]:
            fields = line.split("\t")
            if len(fields) < 12 or fields[0] != "5":  # level 5 = word-level row
                continue
            try:
                conf = float(fields[10])
            except ValueError:
                continue
            if conf >= 0:  # tesseract uses -1 for non-text structural rows
                confidences.append(conf / 100.0)

        mean_conf = sum(confidences) / len(confidences) if confidences else None
        return TranscriptionResult(
            text=text,
            producer="tesseract",
            producer_version=self._version,
            quality=Quality(
                mean_char_confidence=mean_conf,
                notes=(
                    "mean_char_confidence is the mean of tesseract's per-word "
                    "confidences (TSV output), not true per-character confidence."
                ),
            ),
        )


class UnreadTranscriber:
    """The page image is kept now and read later (see dhra.ocr). The empty
    representation says so, rather than pretending the page is blank."""

    producer_version = "1"

    def transcribe(self, data: bytes) -> TranscriptionResult:
        return TranscriptionResult(
            text="",
            producer="not_read",
            producer_version=self.producer_version,
            quality=Quality(notes="This image has not been read yet."),
        )


class TeiTranscriber:
    """Extracts plain text from TEI XML (the `text` division), stripping
    markup but not normalising the content itself (I9: normalisation
    never alters displayed text -- this just decodes XML to a string)."""

    producer_version = "stdlib-xml.etree"

    def transcribe(self, data: bytes) -> TranscriptionResult:
        root = parse_xml(data)
        texts = []
        for elem in root.iter():
            tag = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
            if tag == "text":
                texts.append("".join(elem.itertext()))
        text = "\n".join(texts) if texts else "".join(root.itertext())
        check_extracted(text.strip())
        return TranscriptionResult(
            text=text.strip(),
            producer="tei_extract",
            producer_version=self.producer_version,
        )
