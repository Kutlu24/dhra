"""The programs that read PDFs and page images (poppler, tesseract), run on this machine.

Kept apart from `dhra.ocr` so that the document converter service (`dhra.converter_service`) can use them without the
rest of the application. Callers inside the application go through `dhra.ocr`, which sends the work to the converter
service when one is configured (`dhra.converter`) and calls these functions otherwise.
"""

from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

from dhra import transcribe
from dhra.transcribe import limited, parser_env, read_output

MAX_LONG_EDGE = 2576  # larger images only get scaled down by vision models


class ProgramError(Exception):
    """User-facing: a PDF could not be opened or rendered. Never contains document text."""


def tesseract_languages(binary: str = "tesseract") -> list[str]:
    """Installed language codes; empty if tesseract is not available."""
    try:
        proc = subprocess.run([binary, "--list-langs"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    lines = (proc.stdout or proc.stderr).splitlines()[1:]
    return sorted(line.strip() for line in lines if re.fullmatch(r"[A-Za-z_]+", line.strip()) and line.strip() != "osd")


def pdf_page_count(data: bytes) -> int:
    with tempfile.NamedTemporaryFile(suffix=".pdf") as src:
        src.write(data)
        src.flush()
        try:
            proc = subprocess.run(limited(["pdfinfo", src.name], read=(src.name,)), capture_output=True, text=True, errors="replace",
                                  check=True, timeout=transcribe.PROGRAM_TIMEOUT, env=parser_env())
        except (OSError, subprocess.SubprocessError) as exc:
            raise ProgramError("This PDF could not be opened (is poppler installed?).") from exc
    match = re.search(r"^Pages:\s+(\d+)", proc.stdout, re.MULTILINE)
    if not match or int(match.group(1)) < 1:
        raise ProgramError("This PDF has no pages.")
    return int(match.group(1))


def render_pdf_page(data: bytes, page: int) -> bytes:
    with tempfile.TemporaryDirectory() as work:
        src = Path(work) / "in.pdf"
        src.write_bytes(data)
        try:
            subprocess.run(
                limited(["pdftoppm", "-png", "-singlefile", "-f", str(page), "-l", str(page), "-scale-to", str(MAX_LONG_EDGE),
                         str(src), str(Path(work) / "page")], write=(work,)),
                capture_output=True, check=True, timeout=transcribe.PROGRAM_TIMEOUT, env=parser_env(),
            )
            return read_output(Path(work) / "page.png")
        except (OSError, subprocess.SubprocessError) as exc:
            raise ProgramError(f"Page {page} of this PDF could not be rendered.") from exc
