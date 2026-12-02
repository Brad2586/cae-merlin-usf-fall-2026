import unittest
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "Pipeline"))
from Pipeline.audio_pipeline import AudioPipeline, SAMPLE_RATE


class _AlwaysSpeechVad:
    def is_speech(self, frame, sample_rate):
        return True


class AudioNoiseReductionTests(unittest.TestCase):
    def make_pipeline(self):
        pipeline = AudioPipeline.__new__(AudioPipeline)
        pipeline.vad = _AlwaysSpeechVad()
        pipeline.noise_reduction_enabled = True
        pipeline.noise_gate_multiplier = 1.8
        pipeline.ambient_rms = 100.0
        pipeline._ambient_samples = 10
        pipeline.highpass_cutoff_hz = 100.0
        return pipeline

    @staticmethod
    def frame_with_level(level):
        return np.full(480, level, dtype=np.int16).tobytes()

    def test_adaptive_gate_rejects_noise_but_accepts_louder_speech(self):
        pipeline = self.make_pipeline()

        self.assertFalse(pipeline._is_command_speech(self.frame_with_level(120)))
        self.assertTrue(pipeline._is_command_speech(self.frame_with_level(300)))

    def test_highpass_filter_reduces_low_frequency_rumble(self):
        pipeline = self.make_pipeline()
        pipeline._ambient_samples = 0
        time_axis = np.arange(SAMPLE_RATE, dtype=np.float32) / SAMPLE_RATE
        rumble = np.sin(2 * np.pi * 40 * time_axis).astype(np.float32)

        filtered = pipeline._reduce_noise(rumble)

        self.assertLess(
            np.sqrt(np.mean(filtered * filtered)),
            np.sqrt(np.mean(rumble * rumble)) * 0.3,
        )

    def test_transcribe_disables_timestamps_and_guards_non_finite_scores(self):
        class FakeSegment:
            def __init__(self, text, avg_logprob, no_speech_prob):
                self.text = text
                self.avg_logprob = avg_logprob
                self.no_speech_prob = no_speech_prob

        class FakeWhisper:
            def __init__(self, segments):
                self.segments = segments
                self.kwargs = None

            def transcribe(self, audio, **kwargs):
                self.kwargs = kwargs
                return iter(self.segments), None

        class IdentityNormalizer:
            def normalize(self, text):
                return text

        pipeline = self.make_pipeline()
        pipeline.noise_reduction_enabled = False
        pipeline.whisper_beam_size = 1
        pipeline.normalizer = IdentityNormalizer()
        pipeline.fw = FakeWhisper([FakeSegment(" enable altitude freeze", -0.2, 0.05)])

        audio = np.ones(1600, dtype=np.float32) * 0.5
        text = pipeline.transcribe(audio)

        self.assertEqual(text, " enable altitude freeze")
        self.assertTrue(pipeline.fw.kwargs["without_timestamps"])
        self.assertGreater(pipeline.last_confidence, 0.75)

        pipeline.fw = FakeWhisper([FakeSegment(" garbled", float("nan"), 0.0)])
        pipeline.transcribe(audio)
        self.assertEqual(pipeline.last_confidence, 0.0)

        self.assertEqual(pipeline.transcribe(np.array([], dtype=np.float32)), "")
        self.assertEqual(pipeline.last_confidence, 0.0)

    def test_listen_for_reply_drains_stream_relaxes_min_duration_and_strips_punctuation(self):
        class FakeStream:
            def __init__(self, buffered):
                self.buffered = buffered
                self.reads = []

            def get_read_available(self):
                return self.buffered

            def read(self, count, exception_on_overflow=False):
                self.reads.append(count)
                self.buffered = max(0, self.buffered - count)
                return b"\x00" * (count * 2)

        pipeline = self.make_pipeline()
        pipeline.stream = FakeStream(buffered=2400)
        pipeline.speech_start_timeout = 5.0
        pipeline.minimum_command_duration = 0.25
        observed = {}

        def fake_record():
            observed["buffered_after_drain"] = pipeline.stream.buffered
            observed["timeout"] = pipeline.speech_start_timeout
            observed["min_duration"] = pipeline.minimum_command_duration
            return np.ones(1600, dtype=np.float32)

        pipeline.record_until_silence = fake_record
        pipeline.transcribe = lambda _audio: "Confirm!"

        reply = pipeline.listen_for_reply(timeout=12.0)

        self.assertEqual(reply, "confirm")
        self.assertEqual(observed["buffered_after_drain"], 0)
        self.assertEqual(observed["timeout"], 12.0)
        self.assertLessEqual(observed["min_duration"], 0.12)
        self.assertEqual(pipeline.speech_start_timeout, 5.0)
        self.assertEqual(pipeline.minimum_command_duration, 0.25)

    def test_record_until_silence_emits_listening_recording_and_complete_stages(self):
        class SequenceStream:
            def __init__(self, frames):
                self.frames = list(frames)

            def read(self, _count, exception_on_overflow=False):
                return self.frames.pop(0)

        speech = self.frame_with_level(500)
        silence = self.frame_with_level(0)

        pipeline = self.make_pipeline()
        pipeline.speech_start_timeout = 1.0
        pipeline.end_silence_duration = 0.09
        pipeline.pre_speech_buffer = 0.06
        pipeline.speech_confirmation_frames = 2
        pipeline.minimum_command_duration = 0.06
        pipeline._reply_mode = False
        events = []
        pipeline.status_callback = lambda **kw: events.append(kw)
        pipeline.stream = SequenceStream([silence, speech, speech, speech, silence, silence, silence])

        audio = pipeline.record_until_silence()

        self.assertGreater(audio.size, 0)
        self.assertEqual(
            [event["merlin_state"] for event in events],
            ["listening_for_command", "recording", "recording_complete"],
        )

        # Confirmation reply mode emits confirmation-specific stages.
        events.clear()
        pipeline._reply_mode = True
        pipeline.stream = SequenceStream([speech, speech, speech, silence, silence, silence])
        audio = pipeline.record_until_silence()
        self.assertGreater(audio.size, 0)
        self.assertEqual(
            [event["merlin_state"] for event in events],
            ["listening_for_confirmation", "recording_confirmation", "recording_complete"],
        )

        # Timeout reports no_speech cleanly.
        events.clear()
        pipeline._reply_mode = False
        pipeline.speech_start_timeout = 0.06
        pipeline.stream = SequenceStream([silence, silence, silence])
        audio = pipeline.record_until_silence()
        self.assertEqual(audio.size, 0)
        self.assertEqual(events[-1]["merlin_state"], "listening")
        self.assertEqual(events[-1]["last_outcome"], "no_speech")
        self.assertIn("None", events[-1]["last_change"])


if __name__ == "__main__":
    unittest.main()
