"""Compare warm faster-whisper latency on Merlin command recordings."""

import argparse
from pathlib import Path
from statistics import median
from time import perf_counter

import torch
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio


ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = ROOT / "DataSet/AudioDataSet/input_wavs/Audio files - Tyler"


def transcribe(model, audio):
    segments, _ = model.transcribe(
        audio, language="en", beam_size=1, vad_filter=True,
        condition_on_previous_text=False,
    )
    return "".join(segment.text for segment in segments).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+", help="Model IDs or local model directories")
    parser.add_argument("--clips", nargs="+", type=Path, help="Override the default freeze recordings")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    files = args.clips or sorted(RECORDINGS.glob("*Freeze*.m4a"))
    if not files or args.runs < 1:
        parser.error("Provide at least one recording and a positive run count.")
    clips = [(path.name, decode_audio(str(path))) for path in files]
    device = "cuda" if torch.cuda.is_available() else "cpu"
    precision = "float16" if device == "cuda" else "int8"
    print(f"{device}, {precision}, beam size 1, {args.runs} timed runs per clip")
    for name in args.models:
        model = WhisperModel(name, device=device, compute_type=precision)
        transcribe(model, clips[0][1])
        measurements = []
        print(f"\n{name}")
        for filename, audio in clips:
            times = []
            for _ in range(args.runs):
                start = perf_counter()
                transcript = transcribe(model, audio)
                times.append((perf_counter() - start) * 1000)
            measurements.extend(times)
            print(f"{median(times):7.1f} ms  {filename}  |  {transcript}")
        print(f"Overall median: {median(measurements):.1f} ms")
        del model


if __name__ == "__main__":
    main()
