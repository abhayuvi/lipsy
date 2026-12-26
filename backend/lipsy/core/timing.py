"""Pure logic: place dubbed segments on the original timeline.

Each segment is pinned to its original start. Overruns are absorbed by mild time
stretch first, then by pushing later segments into their pauses.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass
class Placement:
    index: int
    original_start: float
    start: float
    source_duration: float
    stretch: float
    duration: float
    slot: float
    delay: float
    action: str

    @property
    def end(self) -> float:
        return self.start + self.duration

    def as_dict(self) -> dict:
        return {**asdict(self), "end": round(self.end, 3)}


@dataclass
class TimingPlan:
    placements: list[Placement]
    video_duration: float
    total_duration: float

    @property
    def extension(self) -> float:
        """Seconds of held final frame needed to fit the dub."""
        return max(0.0, self.total_duration - self.video_duration)


def slot_for(starts: list[float], index: int, total: float, min_gap: float) -> float:
    """Time available before the next segment begins."""
    boundary = starts[index + 1] - min_gap if index + 1 < len(starts) else total
    return max(0.05, boundary - starts[index])


def plan_timeline(
    starts: list[float],
    durations: list[float],
    video_duration: float,
    min_gap: float = 0.08,
    max_stretch: float = 1.10,
    emergency_stretch: float = 1.15,
) -> TimingPlan:
    if len(starts) != len(durations):
        raise ValueError("starts and durations must have the same length")

    def layout(limit: float) -> list[Placement]:
        placements: list[Placement] = []
        cursor = 0.0
        for i, (original, duration) in enumerate(zip(starts, durations, strict=True)):
            start = max(original, cursor)
            boundary = starts[i + 1] - min_gap if i + 1 < len(starts) else video_duration
            slot = max(0.05, boundary - start)
            stretch = min(max(duration / slot, 1.0), limit)
            final = duration / stretch
            if duration <= slot + 1e-6:
                action = "fit"
            elif final <= slot + 1e-6:
                action = "stretch"
            else:
                action = "overflow"
            placements.append(
                Placement(i, round(original, 3), round(start, 3), round(duration, 3),
                          round(stretch, 4), round(final, 3), round(slot, 3),
                          round(start - original, 3), action)
            )
            cursor = start + final + min_gap
        return placements

    placements = layout(max_stretch)
    if placements and placements[-1].end > video_duration + 1e-3:
        placements = layout(emergency_stretch)
    end = placements[-1].end if placements else 0.0
    return TimingPlan(placements, video_duration, round(max(video_duration, end), 3))
