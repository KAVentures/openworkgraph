"""Speech to text on this computer, with silence removed before the model hears it."""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import NamedTuple

from .audio import RATE

CHUNK_SECONDS = 20.0     # wait for this much sound before transcribing
LONGEST_SECONDS = 28.0   # the model hears at most 30 seconds at a time
PAUSE_SECONDS = 0.5      # a pause this long is a safe place to cut
# A segment the model itself is unsure of is left out rather than stored as something that was said.
MIN_CONFIDENCE = -1.0    # average log probability
MAX_NO_SPEECH = 0.6
MAX_REPETITION = 2.4     # compression ratio; invented text often repeats itself


class Piece(NamedTuple):
    started_at: float  # seconds since the epoch
    ended_at: float
    text: str


def keep(segment) -> bool:
    return (segment.avg_logprob >= MIN_CONFIDENCE and segment.no_speech_prob <= MAX_NO_SPEECH
            and segment.compression_ratio <= MAX_REPETITION and any(c.isalnum() for c in segment.text))


class Engine:
    """faster-whisper on the CPU with its bundled Silero voice detection."""

    def __init__(self, model: Path, language: str | None = None):
        os.environ["HF_HUB_OFFLINE"] = "1"  # the model is a local folder; never look anything up
        import onnxruntime
        from faster_whisper import WhisperModel, vad

        onnxruntime.disable_telemetry_events()
        logging.getLogger("faster_whisper").setLevel(logging.ERROR)
        self._model = WhisperModel(str(model), device="cpu", compute_type="int8", local_files_only=True)
        self._speech = vad.get_speech_timestamps
        self._options = vad.VadOptions(min_silence_duration_ms=int(PAUSE_SECONDS * 1000), speech_pad_ms=200)
        self.language = language
        self.left_out = 0

    @property
    def languages(self) -> list[str]:
        return self._model.supported_languages

    def chunker(self) -> Chunker:
        return Chunker(self)

    def speech(self, samples) -> list[tuple[int, int]]:
        return [(part["start"], part["end"]) for part in self._speech(samples, self._options)]

    def transcribe(self, samples, started_at: float) -> list[Piece]:
        # Earlier text is not fed back in: that is how one mistake turns into a loop.
        segments, _info = self._model.transcribe(
            samples, language=self.language, beam_size=5, condition_on_previous_text=False,
            vad_filter=True, vad_parameters=self._options)
        pieces = []
        for segment in segments:
            if keep(segment):
                pieces.append(Piece(started_at + segment.start, started_at + segment.end, segment.text.strip()))
            else:
                self.left_out += 1
        return pieces


class LaterEngine:
    """Loads the model when a session starts, so that a question about a call appears at once and a "no" costs nothing."""

    def __init__(self, *arguments):
        self._arguments, self._engine = arguments, None

    def chunker(self) -> Chunker:
        self._engine = self._engine or Engine(*self._arguments)
        return self._engine.chunker()


class Chunker:
    """Collects one source's sound and cuts it at pauses, so words are not split between chunks."""

    def __init__(self, engine):
        import numpy

        self._numpy, self._engine = numpy, engine
        self._pending = numpy.zeros(0, dtype=numpy.float32)

    def clear(self) -> None:
        self._pending.fill(0)
        self._pending = self._numpy.zeros(0, dtype=self._numpy.float32)

    def feed(self, data: bytearray, now: float, *, flush: bool = False) -> list[Piece]:
        """Add 16-bit sound that ends at ``now``. ``data`` is emptied."""
        new = self._numpy.frombuffer(bytes(data), dtype=self._numpy.int16).astype(self._numpy.float32) / 32768
        data[:] = bytes(len(data))
        data.clear()
        sound = self._numpy.concatenate([self._pending, new])
        self.clear()
        pieces: list[Piece] = []
        while len(sound) >= CHUNK_SECONDS * RATE or (flush and len(sound)):
            window = sound[:int(LONGEST_SECONDS * RATE)]
            last = flush and len(window) == len(sound)
            speech = self._engine.speech(window)
            cut = len(window) if last else self._cut(speech, len(window))
            if not cut:
                break
            if any(start < cut for start, _end in speech):
                pieces += self._engine.transcribe(window[:cut], now - len(sound) / RATE)
            window[:cut] = 0
            sound = sound[cut:]
        self._pending = sound.copy()
        sound.fill(0)
        return pieces

    @staticmethod
    def _cut(speech: list[tuple[int, int]], length: int) -> int:
        """Where to cut: the last pause, or nowhere yet, or at the limit when nobody pauses."""
        margin = int(PAUSE_SECONDS * RATE)
        if not speech:
            return length - margin  # keep a moment, in case a word is just starting
        if length - speech[-1][1] >= margin:
            return speech[-1][1]
        if len(speech) > 1:
            return (speech[-2][1] + speech[-1][0]) // 2
        return length if length >= LONGEST_SECONDS * RATE else 0
