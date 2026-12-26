"""Pure logic: word error rate for the round-trip check."""

from __future__ import annotations

import re


def normalise(text: str) -> list[str]:
    return re.sub(r"[^\w' ]+|_", " ", text.lower()).split()


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref, hyp = normalise(reference), normalise(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    row = list(range(len(hyp) + 1))
    for i, expected in enumerate(ref, 1):
        previous, row[0] = row[0], i
        for j, got in enumerate(hyp, 1):
            previous, row[j] = row[j], min(
                row[j] + 1, row[j - 1] + 1, previous + (expected != got)
            )
    return row[-1] / len(ref)
