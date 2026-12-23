"""Thi một ý: kiểm → diễn tập trên nến giả và đo lại sân tập → khoá trên GitHub → chấm trong tiến trình riêng → công bố một chữ.

Nến thật chỉ được mở sau khi thấy khoá của chính máy này trên GitHub. Người gọi chỉ nhận ĐẠT hoặc KHÔNG, và nhận vào một mốc giờ
định trước: chấm xong sớm hay muộn cũng nói lên ý trượt vì lý do gì. Dừng ở bước nào cũng gõ lại được đúng lệnh cũ, máy chấm lại
đúng bản đã khoá và ra đúng kết quả cũ.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Callable, Mapping, Optional

from backtest.exam import bars, lock, registry, room
from backtest.exam.child import BAD_BARS, BROKEN, FAILED, PASSED
from backtest.exam.idea_process import KEPT_ENV
from backtest.exam.registry import NotAllowed
from backtest.exam.rules import DAT, KHONG, RULES
from core.settings import load_settings
from utils.atomic_io import read_json

OFFICIAL = "github.com/pichu124/future-trading"            # khoá ở kho khác thì máy kia không thấy
MIN_TRADES = 20
REHEARSAL_SECONDS = 1800
SCORING_SECONDS = 6 * 3600                                 # ý lặp vô tận thì máy chấm tự ngắt sớm hơn nhiều; quá mốc này là máy treo hoặc ngủ
PYTHON = f"{sys.version_info[0]}.{sys.version_info[1]}"
REPORT = "bao_cao.html"


class NotGraded(RuntimeError):
    """Đã khoá mà chưa có phán quyết. Không phải KHÔNG; chạy lại được."""


def plain_url(url: str) -> str:
    """`github.com/chủ/kho`, dù viết kiểu https, ssh, kèm tên đăng nhập hay đuôi .git."""
    bare = re.sub(r"^[^/@]*@", "", re.sub(r"^\w+://", "", url.strip()))
    return re.sub(r"(\.git)?/?$", "", bare.replace(":", "/", 1)).lower()


def _text(place: lock.Place, *args: str) -> str:
    return lock.must(place, *args).decode("utf-8").strip()


def _branches(place: lock.Place) -> dict[str, str]:
    """{nhánh ĐANG có trên GitHub: ref vừa tải về}. Nhánh đã xoá ở đó thì máy này vẫn còn giữ ref cũ, nên không nhìn vào ref để đếm."""
    lock.must(place, "fetch", "-q", "--no-tags", place.remote, f"+refs/heads/*:refs/remotes/{place.remote}/*", timeout=600)
    names = [ln.split("\trefs/heads/", 1)[1] for ln in _text(place, "ls-remote", "--heads", place.remote).splitlines()]
    return {n: f"refs/remotes/{place.remote}/{n}" for n in names}


def _newer(place: lock.Place, branches: Mapping[str, str], name: str) -> list[str]:
    """Các nhánh có bản MỚI HƠN của file `name`: nhánh đi tiếp từ đây, hoặc nhánh rẽ mà lần sửa file ở đó không cũ hơn ở đây. Bản sửa dở
    ở một nhánh đã bỏ thì không tính, vì `git pull` cũng không làm nó mất đi."""
    def when(ref: str) -> int:
        return int(_text(place, "log", "-1", "--format=%ct", ref, "--", name) or 0)
    mine, at, out = _text(place, "rev-parse", f"HEAD:{name}"), when("HEAD"), []
    for branch, ref in branches.items():
        there = lock.git(place.root, "rev-parse", "-q", "--verify", f"{ref}:{name}")[1].decode().strip()
        if there != mine and _text(place, "rev-list", "-1", ref, "^HEAD", "--", name) and (
                when(ref) >= at or lock.git(place.root, "merge-base", "--is-ancestor", "HEAD", ref)[0] == 0):
            out.append(branch)
    return out


def preflight(place: lock.Place, idea: str, store: Path, today: date) -> tuple[str, dict]:
    """(commit sẽ chấm, hồ sơ ghi vào khoá), hoặc `NotAllowed` nêu mọi điều còn thiếu. Không mở file nến nào."""
    root = place.root
    if bad := registry.obstacles(root, idea):
        raise NotAllowed("; ".join(bad))
    x = registry.load(root, idea)
    urls = _text(place, "remote", "get-url", "--all", place.remote) + "\n" + _text(place, "remote", "get-url", "--all", "--push", place.remote)
    if {plain_url(u) for u in urls.splitlines()} != {OFFICIAL}:
        bad.append(f"{place.remote} phải trỏ tới {OFFICIAL}")
    head = _text(place, "rev-parse", "HEAD")
    branches = _branches(place)
    if newer := _newer(place, branches, f"{registry.IDEAS}/{idea}.json"):
        bad.append(f"nhánh {', '.join(newer)} trên GitHub có hồ sơ ý {idea} mới hơn bản ở đây: git switch {newer[0]} rồi git pull")
    if not {*_text(place, "for-each-ref", "--format=%(refname)", "--contains", head).split()} & {*branches.values()}:
        bad.append("commit hiện tại chưa có trên GitHub (git push nhánh này trước)")
    if x["min_per_day"] != room.min_per_day(load_settings(root / "config" / "settings.yaml")):
        bad.append("số lệnh/phiên tối thiểu trong hồ sơ khác luật")
    want, locks, words = json.loads((root / registry.MANIFEST).read_text(encoding="utf-8")), lock.locked(place), lock.results(place)
    bad += bars.too_short(want, RULES)
    if gone := bars.absent(store, want):
        bad.append(f"kho nến {store} thiếu {len(gone)} file: {', '.join(gone[:5])}")
    elif read_json(place.state / bars.CHECKED, {}).get("stamp") != bars.stamp(store, want):
        bad.append(f"kho nến {store} chưa đối chiếu với bản kê trên máy này, hoặc đã đổi từ lần đối chiếu trước: chạy "
                   "python -m backtest.exam bars check rồi gõ lại")
    bad += registry.conflicts(root, x["strategy"], locks, words)
    if registry.time_is_up(locks, words, today):
        bad.append("đã quá hai năm kể từ ý thi đầu tiên mà chưa ý nào ĐẠT: dừng (CLAUDE.md mục 6b)")
    if bad:
        raise NotAllowed("; ".join(bad))
    return head, {"content": registry.content_hash(x)}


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


def child(tree: Path, mode: str, *args, hash_seed: int = 0, timeout: Optional[float] = None,
          stop: Callable[[], bool] = lambda: False) -> tuple[Optional[int], str]:
    """(mã thoát | None khi hết giờ hay `stop()`, chữ nó in) của `child.py` trong `tree`, với môi trường trắng."""
    with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
        env = {k: v for k, v in os.environ.items() if k.upper() in KEPT_ENV}
        env |= dict.fromkeys(("TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA"), tmp)
        env |= {"PYTHONHASHSEED": str(hash_seed), "OPENBLAS_NUM_THREADS": "1"}
        cmd = [sys.executable, "-s", "-P", "-B", "-X", "utf8", str(tree / "backtest" / "exam" / "child.py"), str(mode), *map(str, args)]
        code, out, err = lock.call(cmd, env, cwd=Path(tmp), timeout=timeout, stop=stop)
    return code, (err + out).decode("utf-8", "replace")     # đầu ra thường đứng cuối: dòng cuối là câu trả lời, không phải cảnh báo


def _yard(code: Optional[int], said: str) -> dict:
    if code != 0:
        raise NotAllowed(f"sân tập: {said[-3000:].strip() or 'đo quá lâu'}")
    return json.loads(said.splitlines()[-1])


def measure(tree: Path, spec: str, store: Path) -> dict:
    """Số đo sân tập của ý `spec`, chạy trong bản chép sạch `tree` của commit sẽ được đóng băng."""
    return _yard(*child(tree, "yard", spec, Path(store).resolve(), timeout=REHEARSAL_SECONDS))


def compare_yard(now: Mapping, then: Mapping) -> None:
    if now["bars"] != then["bars"]:
        raise NotAllowed("nến sân tập trên máy này khác lúc đăng ký: đăng ký và duyệt lại trên máy này")
    if diff := [k for k, v in now.items() if (abs(v - then[k]) > 0.01 if isinstance(v, float) else v != then[k])]:
        raise NotAllowed(f"đo lại ở sân tập ra khác hồ sơ ({', '.join(diff)}): đăng ký và duyệt lại")


def _frame(slowest: float) -> int:
    """Khung giờ chấm, giây: gấp đôi lượt diễn tập chậm nhất, tròn 5 phút, không dưới 10 phút."""
    return max(600, 300 * math.ceil(2 * slowest / 300))


def rehearse(tree: Path, x: Mapping, store: Path) -> int:
    """Trước khi khoá, ba việc cùng lúc: chơi trọn đường chấm trên nến giả hai lượt với hai cách băm, và đo lại sân tập trên máy này.
    Hỏng ở đây thì chưa mất lượt thi. Trả về khung giờ chấm."""
    halt = threading.Event()

    def go(seed: int, mode: str, *args) -> tuple[Optional[int], str, float]:
        begun = time.monotonic()
        code, said = child(tree, mode, *args, hash_seed=seed, timeout=REHEARSAL_SECONDS, stop=halt.is_set)
        return code, said, time.monotonic() - begun
    with ThreadPoolExecutor(3) as pool:
        try:
            jobs = [pool.submit(go, 0, "rehearse", x["id"]), pool.submit(go, 1, "rehearse", x["id"]),
                    pool.submit(go, 0, "yard", x["strategy"], Path(store).resolve())]
            while not all(j.done() for j in jobs) and all(j.result()[0] in (0, PASSED, FAILED) for j in jobs if j.done()):
                time.sleep(0.2)                            # chờ từng nhịp: Windows không ngắt được một lần chờ khoá dài
        finally:
            halt.set()                                     # một việc hỏng hay Ctrl+C ⇒ dừng luôn các việc kia
    *plays, yard = [j.result() for j in jobs]
    for code, said, _ in sorted(plays, key=lambda p: p[0] is None):
        if code not in (None, PASSED, FAILED):
            raise NotAllowed(f"diễn tập trên nến giả bị lỗi:\n{said[-3000:]}")
    if yard[0] is not None:
        compare_yard(_yard(*yard[:2]), x["yard"])
    if None in (yard[0], *(p[0] for p in plays)):
        raise NotAllowed(f"diễn tập hoặc đo lại sân tập quá lâu (hơn {REHEARSAL_SECONDS // 60} phút)")
    one, two = (json.loads(said.splitlines()[-1]) for _, said, _ in plays)
    if one != two:
        raise NotAllowed("diễn tập: hai lượt trên cùng kho nến ra hai kết quả khác nhau (thứ tự của set, hash, giờ máy?)")
    if one["trades"] < MIN_TRADES:
        raise NotAllowed(f"diễn tập chỉ ra {one['trades']} lệnh trên hơn năm năm nến giả, cần ít nhất {MIN_TRADES}")
    return _frame(max(p[2] for p in plays))


def score(place: lock.Place, tree: Path, idea: str, store: Path, frame: int) -> str:
    """Chấm, rồi đợi tới mốc giờ định trước. Kho nến hỏng hay máy chấm hỏng thì báo ngay: điều đó không nói gì về ý."""
    begun = time.monotonic()
    code, said = child(tree, "score", idea, Path(store).resolve(), tree / REPORT, timeout=SCORING_SECONDS)
    if code in (PASSED, FAILED):
        place.wait(frame - (time.monotonic() - begun) % frame)
        return DAT if code == PASSED else KHONG
    why = {None: f"quá {SCORING_SECONDS / 3600:g} giờ (máy ngủ giữa chừng?); gõ lại đúng lệnh này, vẫn vậy thì báo trong phiên AI",
           BAD_BARS: f"{said}. Kiểm kho: python -m backtest.exam bars check; sửa xong gõ lại đúng lệnh này",
           BROKEN: f"{said.strip()}. Đây không phải chữ KHÔNG. Gõ lại đúng lệnh này một lần; vẫn vậy thì dán dòng này vào phiên AI"}
    raise NotGraded(f"ý {idea} chưa chấm xong: " + why.get(code, f"tiến trình chấm bị ngắt (mã {code}); gõ lại đúng lệnh này"))


def run(place: lock.Place, idea: str, store: Path, today: date, reports: Path, take_over: bool = False,
        say: Callable[[str], None] = print) -> str:
    if bad := lock.audit(place):
        raise lock.Tampered("; ".join(bad))
    x, was = registry.load(place.root, idea), lock.opened(place, idea)
    if was and x and registry.content_hash(x) != was["note"]["content"]:
        raise NotAllowed(f"số {idea} đã khoá cho một hồ sơ KHÁC hồ sơ trên máy này (thử git pull). Bản ở đây chưa bao giờ được chấm; "
                         "muốn thi nó thì đăng ký bằng số chưa dùng")
    if word := lock.results(place).get(idea):
        return word                                        # đã chấm: chỉ đọc lại chữ
    if was and (twins := registry.twins_of_locked(place.root, idea, was, lock.locked(place), lock.results(place))):
        raise NotAllowed(f"ý {idea} đã khoá nhưng chưa chấm, và là cùng một luật với ý {', '.join(twins)} đã có chữ: không chấm nữa")
    if was and was["note"]["python"] != PYTHON:
        raise NotGraded(f"ý {idea} đã khoá trên Python {was['note']['python']}, máy này là {PYTHON}: cài đúng bản đó rồi gõ lại")
    commit, note = (was["commit"], was["note"]) if was else preflight(place, idea, store, today)
    Path(reports).mkdir(parents=True, exist_ok=True)       # không ghi được vào đây thì biết trước khi khoá
    with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
        tree = Path(tmp)
        export(place, commit, tree)
        if not was:
            say("Diễn tập trên nến giả và đo lại ở sân tập, mất vài phút…")
            note |= {"python": PYTHON, "frame": rehearse(tree, x, store)}
        sha = lock.acquire(place, idea, commit, note, take_over)
        say(f"Đã khoá ý {idea} trên GitHub. Đang chấm. Ý nào cũng đợi đúng {note['frame'] // 60} phút mới có kết quả.")
        word = score(place, tree, idea, store, note["frame"])
        if word == DAT:
            try:
                shutil.copyfile(tree / REPORT, page := Path(reports) / f"{idea}.html")
            except OSError as e:
                raise NotGraded(f"chưa ghi được báo cáo {page} ({e.strerror}): đóng file đó hoặc dọn chỗ rồi gõ lại đúng lệnh này") from None
    lock.publish(place, idea, sha, word)
    return word
