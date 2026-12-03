"""Transcribes one recording in its own process, which dhra.audio starts
confined (dhra.sandbox): the audio decoder is a parser of untrusted files.

    audio_worker.py RECORDING MODEL_DIR LANGUAGE THREADS MAX_SECONDS OUT.json
"""

from __future__ import annotations

import json
import sys

TOO_LONG = 3


def main(argv: list[str]) -> int:
    recording, model_dir, language, threads, max_seconds, out = argv
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    import av

    with av.open(recording, metadata_errors="ignore") as container:
        if container.duration and container.duration / av.time_base > float(max_seconds):
            return TOO_LONG
    samples = decode_audio(recording)
    if len(samples) / 16000 > float(max_seconds):  # the header may say nothing, or lie
        return TOO_LONG
    model = WhisperModel(model_dir, device="cpu", compute_type="int8", cpu_threads=int(threads), local_files_only=True)
    segments, _info = model.transcribe(samples, language=language or None, vad_filter=True)
    found = [(float(s.start), s.text) for s in segments]
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(found, handle)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
