"""Thi một ý: kiểm → diễn tập trên nến giả → khoá trên GitHub → chấm trong tiến trình riêng → công bố một chữ.

Nến thật chỉ được mở sau khi thấy khoá của chính máy này trên GitHub. Người gọi chỉ nhận ĐẠT hoặc KHÔNG; dừng ở bước nào
cũng gõ lại được đúng lệnh cũ, máy chấm lại đúng bản đã khoá và ra đúng kết quả cũ.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Callable, Optional

from backtest.exam import bars, lock, registry, room
from backtest.exam.child import BAD_BARS, BROKEN, FAILED, PASSED
from backtest.exam.registry import NotAllowed
from backtest.exam.rules import DAT, KHONG, RULES
from core.settings import MissingSetting, load_settings

OFFICIAL = "github.com/pichu124/future-trading"            # khoá ở kho khác thì máy kia không thấy
MIN_TRADES = 20
REHEARSAL_SECONDS = 1800
# mọi biến môi trường khác bị bỏ: không khoá API, không PYTHONPATH, không thư mục nhà
_KEEP = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "NUMBER_OF_PROCESSORS", "LD_LIBRARY_PATH"}


class NotGraded(RuntimeError):
    """Đã khoá mà chưa có phán quyết. Không phải KHÔNG; chạy lại được."""


def plain_url(url: str) -> str:
    """`github.com/chủ/kho`, dù viết kiểu https, ssh, kèm tên đăng nhập hay đuôi .git."""
    bare = re.sub(r"^[^/@]*@", "", re.sub(r"^\w+://", "", url.strip()))
    return re.sub(r"(\.git)?/?$", "", bare.replace(":", "/", 1)).lower()


def _text(place: lock.Place, *args: str) -> str:
    return lock.must(place, *args).decode("utf-8").strip()


def preflight(place: lock.Place, idea: str, store: Path, today: date) -> tuple[str, dict]:
    """(commit sẽ chấm, hồ sơ ghi vào khoá), hoặc `NotAllowed` nêu mọi điều còn thiếu. Không mở file nến nào."""
    root = place.root
    bad = registry.obstacles(root, idea)
    x = registry.load(root, idea)
    if x is None:
        raise NotAllowed("; ".join(bad))
    urls = _text(place, "remote", "get-url", "--all", place.remote) + "\n" + _text(place, "remote", "get-url", "--all", "--push", place.remote)
    if {plain_url(u) for u in urls.splitlines()} != {OFFICIAL}:
        bad.append(f"{place.remote} phải trỏ tới {OFFICIAL}")
    head = _text(place, "rev-parse", "HEAD")
    if not _text(place, "for-each-ref", "--contains", head, f"refs/remotes/{place.remote}/"):
        bad.append("commit hiện tại chưa có trên GitHub (git push nhánh này trước)")
    try:
        room.exam_settings(load_settings(root / "config" / "settings.yaml"))
    except (MissingSetting, ValueError) as e:
        bad.append(str(e.args[0]))
    if gone := bars.absent(store, json.loads((root / registry.MANIFEST).read_text(encoding="utf-8"))):
        bad.append(f"kho nến {store} thiếu {len(gone)} file: {', '.join(gone[:5])}")
    if registry.time_is_up(lock.locked(place), lock.results(place), today):
        bad.append("đã quá hai năm kể từ ý thi đầu tiên mà chưa ý nào ĐẠT: dừng (CLAUDE.md mục 6b)")
    if bad:
        raise NotAllowed("; ".join(bad))
    return head, {"content": registry.content_hash(x), "skeleton": x["frozen"]["skeleton"]}


def export(place: lock.Place, commit: str, dest: Path) -> None:
    """Chép đúng từng byte code, cấu hình và sổ ý của `commit`; cây làm việc, autocrlf, .gitattributes không ảnh hưởng."""
    rows = [row.split("\t", 1) for row in
            lock.must(place, "ls-tree", "-r", "-z", commit, "--", *registry.CODE_DIRS, "research/exam").decode("utf-8").split("\0") if row]
    files = [(meta.split()[2], name) for meta, name in rows if not name.endswith(".pyc")]      # Python chạy .pyc thay mã nguồn đã duyệt
    data, at = lock.must(place, "cat-file", "--batch", data="".join(f"{sha}\n" for sha, _ in files).encode()), 0
    for _, name in files:
        start = data.index(b"\n", at) + 1
        at = start + int(data[at:start].split()[2])
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data[start:at])
        at += 1


def child(tree: Path, mode: str, *args, hash_seed: int = 0, timeout: Optional[float] = None) -> tuple[Optional[int], str]:
    """(mã thoát | None khi hết giờ, chữ nó in) của `child.py` trong `tree`, với môi trường trắng."""
    with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
        env = {k: v for k, v in os.environ.items() if k.upper() in _KEEP}
        env |= dict.fromkeys(("TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA"), tmp)
        env |= {"PYTHONHASHSEED": str(hash_seed), "OPENBLAS_NUM_THREADS": "1"}
        cmd = [sys.executable, "-s", "-P", "-B", "-X", "utf8", str(tree / "backtest" / "exam" / "child.py"), str(mode), *map(str, args)]
        code, out, err = lock.call(cmd, env, cwd=Path(tmp), timeout=timeout)
    return code, (err + out).decode("utf-8", "replace")     # đầu ra thường đứng cuối: dòng cuối là câu trả lời, không phải cảnh báo


def rehearse(tree: Path, idea: str) -> None:
    """Chơi trọn đường chấm trên nến giả, hai lượt với hai cách băm: hỏng ở đây thì chưa mất lượt thi."""
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda seed: child(tree, "rehearse", idea, hash_seed=seed, timeout=REHEARSAL_SECONDS), (0, 1)))
    for code, said in got:
        if code is None:
            raise NotAllowed(f"diễn tập quá lâu (hơn {REHEARSAL_SECONDS // 60} phút)")
        if code != 0:
            raise NotAllowed(f"diễn tập trên nến giả bị lỗi:\n{said[-3000:]}")
    one, two = (json.loads(said.splitlines()[-1]) for _, said in got)
    if one != two:
        raise NotAllowed("diễn tập: hai lượt trên cùng kho nến ra hai kết quả khác nhau (thứ tự của set, hash, giờ máy?)")
    if one["trades"] < MIN_TRADES:
        raise NotAllowed(f"diễn tập chỉ ra {one['trades']} lệnh trên hơn năm năm nến giả, cần ít nhất {MIN_TRADES}")


def score(tree: Path, idea: str, store: Path, report: Path) -> str:
    code, said = child(tree, "score", idea, Path(store).resolve(), Path(report).resolve())
    if code in (PASSED, FAILED):
        return DAT if code == PASSED else KHONG
    why = {BAD_BARS: f"{said}. Kiểm kho: python -m backtest.exam bars check; sửa xong gõ lại đúng lệnh này",
           BROKEN: f"máy chấm hỏng ({said.strip()}), không phải ý trượt. Báo lại trong phiên AI"}
    raise NotGraded(f"ý {idea} chưa chấm xong: " + why.get(code, f"tiến trình chấm bị ngắt (mã {code}); gõ lại đúng lệnh này"))


def run(place: lock.Place, idea: str, store: Path, today: date, reports: Path, take_over: bool = False,
        say: Callable[[str], None] = print) -> str:
    if bad := lock.audit(place):
        raise lock.Tampered("; ".join(bad))
    if word := lock.results(place).get(idea):
        return word                                        # đã chấm: chỉ đọc lại chữ
    was = lock.opened(place, idea)
    commit, note = (was["commit"], was["note"]) if was else preflight(place, idea, store, today)
    with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
        tree = Path(tmp)
        export(place, commit, tree)
        if not was:
            say("Diễn tập trên nến giả, mất vài phút…")
            rehearse(tree, idea)
        sha = lock.acquire(place, idea, commit, note, take_over)
        say(f"Đã khoá ý {idea} trên GitHub. Đang chấm, mất vài phút…")
        word = score(tree, idea, store, Path(reports) / f"{idea}.html")
    lock.publish(place, idea, sha, word)
    return word
