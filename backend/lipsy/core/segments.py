"""Pure logic: group word timestamps into utterances."""

from __future__ import annotations

from dataclasses import asdict, dataclass

SENTENCE_END = (".", "?", "!", "…")


@dataclass
class Word:
    text: str
    start: float
    end: float
    probability: float = 1.0


@dataclass
class Segment:
    index: int
    start: float
    end: float
    text: str

    def as_dict(self) -> dict:
        return asdict(self)


def group_words(words: list[Word], split_pause_s: float, max_segment_s: float) -> list[Segment]:
    """Split on pauses, sentence ends, and (at a comma if possible) over-long runs."""
    groups: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current:
            previous = current[-1]
            pause = word.start - previous.end
            sentence_done = previous.text.strip().endswith(SENTENCE_END)
            if pause >= split_pause_s or sentence_done:
                groups.append(current)
                current = []
            elif word.end - current[0].start > max_segment_s:
                commas = [i for i, w in enumerate(current) if w.text.strip().endswith(",")]
                cut = commas[-1] + 1 if commas else len(current)
                groups.append(current[:cut])
                current = current[cut:]
        current.append(word)
    if current:
        groups.append(current)
    return [
        Segment(i, round(g[0].start, 3), round(g[-1].end, 3), "".join(w.text for w in g).strip())
        for i, g in enumerate(groups)
    ]
