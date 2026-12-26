import numpy as np
import pytest

from lipsy.core.mel import MEL_STEP, chunk_for_frame, melspectrogram
from lipsy.core.metrics import word_error_rate
from lipsy.core.pose import Detection, estimate_yaw, smooth_boxes, usable_frames
from lipsy.core.segments import Word, group_words
from lipsy.core.timing import plan_timeline, slot_for


def words(*items):
    return [Word(text, start, end) for text, start, end in items]


def test_segments_split_on_pause_and_sentence_end():
    result = group_words(
        words((" Hola.", 0, 0.5), (" Soy", 0.6, 0.9), (" yo", 1.0, 1.2), (" otra", 2.5, 2.9)),
        split_pause_s=0.6, max_segment_s=12,
    )
    assert [s.text for s in result] == ["Hola.", "Soy yo", "otra"]


def test_long_segment_is_cut_at_a_comma():
    result = group_words(
        words((" a,", 0, 1), (" b", 1, 2), (" c", 2, 3), (" d", 3, 4)),
        split_pause_s=5, max_segment_s=3,
    )
    assert [s.text for s in result] == ["a,", "b c d"]


def test_short_lines_stay_pinned_to_original_starts():
    plan = plan_timeline([0.5, 4.0], [2.0, 1.0], video_duration=8)
    assert [p.start for p in plan.placements] == [0.5, 4.0]
    assert {p.action for p in plan.placements} == {"fit"}
    assert plan.total_duration == 8


def test_mild_overrun_is_stretched_not_delayed():
    plan = plan_timeline([0.0, 2.0], [2.0, 1.0], video_duration=5, min_gap=0.08)
    first, second = plan.placements
    assert first.action == "stretch" and 1.0 < first.stretch <= 1.10
    assert second.delay == 0


def test_large_overrun_pushes_next_line_and_extends_video():
    plan = plan_timeline([0.0, 2.0], [3.0, 3.0], video_duration=5)
    first, second = plan.placements
    assert first.action == "overflow"
    assert second.start >= first.end
    assert plan.total_duration > 5 and plan.extension > 0
    assert all(p.stretch <= 1.15 for p in plan.placements)


def test_slot_and_length_validation():
    assert slot_for([1.0, 3.0], 0, 10, 0.1) == pytest.approx(1.9)
    with pytest.raises(ValueError):
        plan_timeline([0.0], [], 1)


def test_yaw_is_zero_when_frontal_and_large_when_turned():
    assert estimate_yaw((0, 0), (10, 0), (5, 6)) == pytest.approx(0)
    assert estimate_yaw((0, 0), (10, 0), (9, 6)) > 30
    # A tilted but frontal head is not reported as turned.
    assert estimate_yaw((0, 0), (8, 6), (0.4, 7.8)) == pytest.approx(0, abs=0.5)


def test_skip_reasons():
    box = (0, 0, 50, 50)
    detections = [Detection(box, 0.95), Detection(None), Detection(box, 0.6),
                  Detection(box, 0.95, yaw=45)]
    assert [r for _, r in usable_frames(detections, 0.75, 0.15, 30)] == [
        "", "no_face", "low_confidence", "head_turned"]


def test_smoothing_does_not_cross_a_gap():
    boxes = [(0, 0, 10, 10), (0, 0, 10, 10), None, (100, 100, 110, 110)]
    result = smooth_boxes(boxes, [True, True, False, True])
    assert result == [(0, 0, 10, 10), (0, 0, 10, 10), None, (100, 100, 110, 110)]


def test_word_error_rate():
    assert word_error_rate("Hello, world!", "hello world") == 0
    assert word_error_rate("one two three four", "one two tree four") == 0.25


def test_mel_shape_and_clamped_chunks():
    mel = melspectrogram(np.random.default_rng(0).normal(0, 0.1, 16000).astype(np.float32))
    assert mel.shape[0] == 80 and np.abs(mel).max() <= 4
    assert chunk_for_frame(mel, 0, 25).shape == (80, MEL_STEP)
    assert chunk_for_frame(mel, 10_000, 25).shape == (80, MEL_STEP)
    assert chunk_for_frame(mel[:, :5], 0, 25).shape == (80, MEL_STEP)


def test_word_error_rate_keeps_spanish_letters():
    assert word_error_rate("¿Cómo está el niño?", "cómo está el niño") == 0
    assert word_error_rate("año", "ano") == 1
