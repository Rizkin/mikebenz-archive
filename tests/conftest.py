import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def _no_disk_admission(monkeypatch):
    """Adapter tests must not depend on this machine's free disk space;
    tests/test_guards.py exercises the real check directly."""
    from src.archive import guards
    monkeypatch.setattr(guards, "check_admission", lambda *a, **k: None)
