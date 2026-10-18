"""Routing/priority rules for scripts/transcript_pipeline.py (pure logic, no network)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import transcript_pipeline as tp  # noqa: E402


def item(platform="rumble", sub=0, dur=3600.0, cap="none"):
    return tp.Item(1, platform, "id", "https://example.invalid/x", sub, dur, cap)


def test_short_videos_ignored_even_with_captions():
    assert tp.decide(item(dur=899, cap="available")) == "skip_short"
    assert tp.decide(item(dur=600, cap="none")) == "skip_short"


def test_15_minute_boundary_is_included():
    assert tp.decide(item(dur=900, cap="none")) == "asr"


def test_captions_preferred_over_asr():
    assert tp.decide(item(dur=3600, cap="available")) == "captions"
    assert tp.decide(item(dur=3600, cap="none")) == "asr"


def test_unknown_duration_or_captions_requires_probe():
    assert tp.decide(item(dur=None, cap="available")) == "probe"
    assert tp.decide(item(dur=3600, cap=None)) == "probe"


def test_x_subscriber_first_then_x_public_then_rumble():
    order = sorted([item("rumble", 0, 9000), item("x", 0, 5000), item("x", 1, 100)], key=tp.priority)
    assert [(i.platform, i.subscriber) for i in order] == [("x", 1), ("x", 0), ("rumble", 0)]


def test_gate_b_blocks_real_runs(tmp_path):
    import pytest
    from src.archive import guards
    with pytest.raises(guards.DownloadBlocked):
        guards.require_gate_b(tmp_path / "GATE_B_APPROVED")
