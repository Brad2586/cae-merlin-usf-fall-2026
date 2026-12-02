import os
import threading
import queue
import time
from typing import Optional, Callable
import scipy.signal

import numpy as np
import sounddevice as sd
from piper import PiperVoice
from config.config import get_tts_mode

class PiperTTS:
    def __init__(
        self,
        voice_model_path,
        rate: float = 1.15,
        on_done: Optional[Callable[[str], None]] = None
    ):
        if not os.path.exists(voice_model_path):
            raise RuntimeError(f"Piper voice model not found: {voice_model_path}")

        self.rate = rate
        self._on_done = on_done
        self.voice = PiperVoice.load(voice_model_path)
        self._q: "queue.Queue[str]" = queue.Queue()
        self._stop_evt = threading.Event()
        self._speaking_evt = threading.Event()
        self._worker = threading.Thread(target=self._run, daemon=True)
        self._interrupt_evt = threading.Event()
        self._worker.start()

    @property
    def _tts_mode(self):
        return get_tts_mode()

    # ---------------------------------------------------
    # Public API
    # ---------------------------------------------------

    def say(self, text: str, wait: bool = False, priority: str = "normal"):
        text = text.strip()
        if not text:
            return

        mode = self._tts_mode
        # Gate based on priority vs mode
        if priority == "bulk" and mode in ("minimal", "fast"):
            return
        elif priority == "minimal" and mode != "fast":  # suppress in normal and minimal, speak in fast
            return
        elif priority == "normal" and mode == "minimal":
            return
        # "critical" always passes through

        done_evt = threading.Event() if wait else None
        self._q.put((text, done_evt))

        if wait and done_evt:
            done_evt.wait()

    def speak_now(self, text: str):
        self.interrupt()
        self.clear_queue()
        self.say(text)

    def interrupt(self):
        self._interrupt_evt.set()

    def clear_queue(self):
        while not self._q.empty():
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def wait_until_done(self):
        while self._speaking_evt.is_set():
            time.sleep(0.01)

    def is_speaking(self) -> bool:
        return self._speaking_evt.is_set()

    def close(self):
        self._stop_evt.set()
        self.clear_queue()

    # ---------------------------------------------------
    # Worker
    # ---------------------------------------------------

    def _run(self):
        while not self._stop_evt.is_set():
            try:
                text, done_evt = self._q.get(timeout=0.1)
            except queue.Empty:
                continue

            try:
                self._speaking_evt.set()
                self._speak(text)
            finally:
                self._speaking_evt.clear()
                self._interrupt_evt.clear()

                if self._on_done:
                    try:
                        self._on_done(text)
                    except Exception:
                        pass

                if done_evt:
                    done_evt.set()

    # ---------------------------------------------------
    # Fast in-memory speech
    # ---------------------------------------------------
    
    def _speak(self, text: str):
        audio_gen = self.voice.synthesize(text)

        # Collect generated audio efficiently.
        raw_bytes = bytearray()
        sample_rate = None
        num_channels = None

        for chunk in audio_gen:
            raw_bytes.extend(chunk.audio_int16_bytes)
            sample_rate = chunk.sample_rate
            num_channels = chunk.sample_channels

        if not raw_bytes:
            return

        audio_array = np.frombuffer(raw_bytes, dtype=np.int16)

        if num_channels and num_channels > 1:
            audio_array = audio_array.reshape(-1, num_channels)

        if self.rate != 1.0:
            from fractions import Fraction

            speed_ratio = Fraction(1.0 / self.rate).limit_denominator(1000)

            audio_array = scipy.signal.resample_poly(
                audio_array,
                up=speed_ratio.numerator,
                down=speed_ratio.denominator,
                axis=0
            )

            audio_array = np.clip(
                np.round(audio_array),
                -32768,
                32767
            ).astype(np.int16)

        samples = audio_array.astype(np.float32) / 32768.0

        sd.play(samples, samplerate=sample_rate)

        stream = sd.get_stream()

        while stream is not None and stream.active:
            if self._interrupt_evt.is_set():
                sd.stop()
                break

            time.sleep(0.01)