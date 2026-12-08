import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campusfix import db  # noqa: E402


@pytest.fixture()
def temp_db(tmp_path, monkeypatch):
    path = tmp_path / "campusfix-test.db"
    monkeypatch.setattr(db, "DB_PATH", path)
    db.init_db()
    return path
