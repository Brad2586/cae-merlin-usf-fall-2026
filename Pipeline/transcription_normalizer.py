import re


class TranscriptNormalizer:
    def __init__(self, variations_dict):
        self.lookup = {}

        for canonical, variants in variations_dict["variations"].items():
            for variant in variants:
                self.lookup[variant.lower()] = canonical.lower()

        # Compile regular expressions once instead of on every transcription.
        # Longer phrases are processed first to avoid partial replacements.
        self.compiled_variants = [
            (
                re.compile(r"\b" + re.escape(variant) + r"\b"),
                self.lookup[variant]
            )
            for variant in sorted(self.lookup.keys(), key=len, reverse=True)
        ]

    def normalize(self, text: str) -> str:
        text = text.lower()

        # Reuse precompiled patterns for faster normalization.
        for pattern, canonical in self.compiled_variants:
            text = pattern.sub(canonical, text)

        return text