
import json
import re
import time
import statistics
from pathlib import Path
import sys

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from Pipeline.transcription_normalizer import TranscriptNormalizer

# Load the existing transcription variations.
VARIATIONS_FILE = Path("config/whisperVariations.json")

if not VARIATIONS_FILE.exists():
    raise FileNotFoundError(
        f"Could not find variations file: {VARIATIONS_FILE}"
    )

with open(VARIATIONS_FILE, "r", encoding="utf-8") as file:
    variations_data = json.load(file)


# Original implementation for comparison.
class OriginalNormalizer:
    def __init__(self, variations_dict):
        self.lookup = {}

        for canonical, variants in variations_dict["variations"].items():
            for variant in variants:
                self.lookup[variant.lower()] = canonical.lower()

        self.sorted_variants = sorted(
            self.lookup.keys(),
            key=len,
            reverse=True
        )

    def normalize(self, text):
        text = text.lower()

        for variant in self.sorted_variants:
            canonical = self.lookup[variant]
            pattern = r"\b" + re.escape(variant) + r"\b"
            text = re.sub(pattern, canonical, text)

        return text


original = OriginalNormalizer(variations_data)
optimized = TranscriptNormalizer(variations_data)

# Representative test input based on the available variations.
all_variants = [
    variant
    for variants in variations_data["variations"].values()
    for variant in variants
]

if not all_variants:
    raise ValueError("No transcription variations were found.")

sample_text = " ".join(all_variants[:20])

# Confirm that both implementations produce identical results.
original_result = original.normalize(sample_text)
optimized_result = optimized.normalize(sample_text)

if original_result != optimized_result:
    raise AssertionError(
        "The original and optimized normalizers produced different results."
    )

# Warm-up.
for _ in range(20):
    original.normalize(sample_text)
    optimized.normalize(sample_text)


# Benchmark.
ITERATIONS = 2000
original_times = []
optimized_times = []

for _ in range(5):
    start = time.perf_counter()

    for _ in range(ITERATIONS):
        original.normalize(sample_text)

    original_times.append(time.perf_counter() - start)

    start = time.perf_counter()

    for _ in range(ITERATIONS):
        optimized.normalize(sample_text)

    optimized_times.append(time.perf_counter() - start)


original_avg = statistics.mean(original_times)
optimized_avg = statistics.mean(optimized_times)

print("\n===== NORMALIZER BENCHMARK =====")
print(f"Iterations per run: {ITERATIONS}")
print(f"Runs: 5")
print(f"Original average:  {original_avg:.6f} seconds")
print(f"Optimized average: {optimized_avg:.6f} seconds")

if optimized_avg > 0:
    improvement = (
        (original_avg - optimized_avg) / original_avg
    ) * 100

    print(f"Performance difference: {improvement:.2f}%")

    if improvement > 0:
        print("Result: Optimized implementation was faster.")
    elif improvement < 0:
        print("Result: Original implementation was faster.")
    else:
        print("Result: Both implementations performed equally.")

print("\nOutput comparison: PASSED")
print("================================")