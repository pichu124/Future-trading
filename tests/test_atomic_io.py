import json
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq
import pytest

from utils import atomic_io


def test_write_dataframe_roundtrip_and_no_tmp_left(tmp_path):
    out = tmp_path / "sub" / "bars.parquet"
    df = pd.DataFrame({"symbol": ["VN30F2611"] * 2, "close": [1350.1, 1350.4]})
    atomic_io.write_dataframe_atomic(df, out)
    back = pq.read_table(out).to_pandas()
    pd.testing.assert_frame_equal(back, df)
    assert [p.name for p in out.parent.iterdir()] == ["bars.parquet"]


def test_json_roundtrip_and_default(tmp_path):
    out = tmp_path / "state.json"
    assert atomic_io.read_json(out, default={"x": 1}) == {"x": 1}
    atomic_io.write_json_atomic({"tiếng": "Việt", "n": 2}, out)
    assert atomic_io.read_json(out) == {"tiếng": "Việt", "n": 2}
    assert "Việt" in out.read_text(encoding="utf-8")     # ensure_ascii=False


def test_unserializable_payload_never_truncates_old_file(tmp_path):
    out = tmp_path / "state.json"
    atomic_io.write_json_atomic({"ok": True}, out)

    class Boom:
        def __str__(self):
            raise ValueError("không serialize được")

    with pytest.raises(ValueError):
        atomic_io.write_json_atomic({"bad": Boom()}, out)
    assert json.loads(out.read_text(encoding="utf-8")) == {"ok": True}
    assert len(list(tmp_path.iterdir())) == 1


def test_replace_retries_transient_permission_error(tmp_path, monkeypatch):
    calls = {"n": 0}
    real_replace = atomic_io.os.replace

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("file đang bị khoá")
        return real_replace(src, dst)

    monkeypatch.setattr(atomic_io.os, "replace", flaky)
    monkeypatch.setattr(atomic_io.time, "sleep", lambda s: None)
    atomic_io.write_json_atomic({"a": 1}, tmp_path / "x.json")
    assert calls["n"] == 3


def test_a_name_already_taken_is_not_waited_for(tmp_path, monkeypatch):
    """Chỉ-tạo-mới (`move`): file bị giữ thì thử lại, còn tên đã có người lấy thì nói ngay."""
    calls = []

    def taken(src, dst):
        calls.append(src)
        raise PermissionError("đang bị giữ") if len(calls) == 1 else FileExistsError("đã có")
    monkeypatch.setattr(atomic_io.time, "sleep", lambda s: None)
    with pytest.raises(FileExistsError):
        atomic_io.replace_with_retry(tmp_path / "nhap", tmp_path / "x", move=taken)
    assert len(calls) == 2


def test_replace_gives_up_and_cleans_tmp(tmp_path, monkeypatch):
    def always_locked(src, dst):
        raise PermissionError("khoá mãi")

    monkeypatch.setattr(atomic_io.os, "replace", always_locked)
    monkeypatch.setattr(atomic_io.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        atomic_io.write_json_atomic({"a": 1}, tmp_path / "x.json")
    assert list(tmp_path.iterdir()) == []


def test_write_bytes_atomic_writes_and_leaves_no_tmp(tmp_path):
    atomic_io.write_bytes_atomic(b"\x00\x01", tmp_path / "sub" / "a.bi5")
    assert (tmp_path / "sub" / "a.bi5").read_bytes() == b"\x00\x01"
    assert [p.name for p in (tmp_path / "sub").iterdir()] == ["a.bi5"]


def test_write_bytes_atomic_failure_keeps_old_file(tmp_path, monkeypatch):
    dest = tmp_path / "a.zip"
    dest.write_bytes(b"old")

    def always_locked(src, dst):
        raise PermissionError("locked")
    monkeypatch.setattr(atomic_io.os, "replace", always_locked)
    monkeypatch.setattr(atomic_io.time, "sleep", lambda s: None)
    with pytest.raises(PermissionError):
        atomic_io.write_bytes_atomic(b"new", dest)
    assert dest.read_bytes() == b"old" and [p.name for p in tmp_path.iterdir()] == ["a.zip"]


# ---- fsync: dữ liệu phải xuống đĩa TRƯỚC khi tráo tên (sự cố 02/12/2026: reset cứng ⇒ daily_state.json toàn byte 0) ----

def test_tmp_file_is_fsynced_before_replace(tmp_path, monkeypatch):
    events = []
    real_replace = atomic_io.replace_with_retry
    monkeypatch.setattr(atomic_io, "_fsync_path", lambda p: events.append(("fsync", Path(p).name)))
    monkeypatch.setattr(atomic_io, "replace_with_retry",
                        lambda tmp, dest, *a, **k: (events.append(("replace", Path(dest).name)), real_replace(tmp, dest))[1])
    atomic_io.write_json_atomic({"a": 1}, tmp_path / "state.json")
    assert [e[0] for e in events[:2]] == ["fsync", "replace"]
    assert events[0][1].startswith("state.json.") and events[0][1].endswith(".tmp")     # fsync file TẠM, không phải đích


def test_every_writer_fsyncs(tmp_path, monkeypatch):
    import pandas as pd
    calls = []
    monkeypatch.setattr(atomic_io, "_fsync_path", lambda p: calls.append(p))
    atomic_io.write_text_atomic("x", tmp_path / "a.txt")
    atomic_io.write_bytes_atomic(b"x", tmp_path / "b.bin")
    atomic_io.write_dataframe_atomic(pd.DataFrame({"a": [1]}), tmp_path / "c.parquet")
    assert len(calls) == 3


def test_real_fsync_works_on_this_os(tmp_path):
    atomic_io.write_json_atomic({"ok": True}, tmp_path / "s.json")
    assert json.loads((tmp_path / "s.json").read_text(encoding="utf-8")) == {"ok": True}


def test_fsync_failure_keeps_old_file_and_no_tmp(tmp_path, monkeypatch):
    dest = tmp_path / "s.json"
    dest.write_text('{"old": 1}', encoding="utf-8")

    def boom(p):
        raise OSError("disk")
    monkeypatch.setattr(atomic_io, "_fsync_path", boom)
    with pytest.raises(OSError):
        atomic_io.write_json_atomic({"new": 1}, dest)
    assert json.loads(dest.read_text(encoding="utf-8")) == {"old": 1} and [p.name for p in tmp_path.iterdir()] == ["s.json"]
