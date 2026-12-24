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
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Mapping, Optional

from backtest.exam import bars, ledger, lock, registry, room
from backtest.exam.child import BAD_BARS, BROKEN, FAILED, PASSED
from backtest.exam.idea_process import KEPT_ENV
from backtest.exam.registry import NotAllowed
from backtest.exam.rules import DAT, KHONG, RULES
from core.calendar import TradingCalendar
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


class Killed(RuntimeError):
    """Tiến trình đo sân tập chết mà không nói gì. Chưa biết gì về ý."""


def plain_url(url: str) -> str:
    """`github.com/chủ/kho`, dù viết kiểu https, ssh, kèm tên đăng nhập hay đuôi .git."""
    bare = re.sub(r"^[^/@]*@", "", re.sub(r"^\w+://", "", url.strip()))
    return re.sub(r"(\.git)?/?$", "", bare.replace(":", "/", 1)).lower()


def _text(place: lock.Place, *args: str) -> str:
    return lock.must(place, *args).decode("utf-8").strip()


def branches(place: lock.Place) -> dict[str, str]:
    """{nhánh đang có trên GitHub: ref vừa tải về}. `--prune`: máy này còn nhớ nhánh đã xoá thì nhánh mới trùng một phần tên không tải về được.
    Bản chép cụt (phiên cloud chỉ tải vài chục commit) thì tải nốt lịch sử: bản đầu tiên của sổ và của file nến nằm ở đó.

    Nhánh lưu nến chỉ được dài thêm: ai xoá nó, đẩy đè một bản cũ lên, hay tạo lại nó thì sổ chạy thử biến mất như chưa từng có. Ý đang chạy bị quên,
    số của nó lại đăng ký được, ý đã bị loại được đếm lại từ đầu."""
    _archive_grew(place)                                           # nhớ trước lúc tải: một lần `git fetch` trước đó có thể đã mang về bản dài hơn
    names = [ln.split("\trefs/heads/", 1)[1] for ln in _text(place, "ls-remote", "--heads", place.remote).splitlines()]
    if registry.ARCHIVE not in names:
        raise lock.Tampered(_archive_is_gone(place))
    whole = ["--unshallow"] * (_text(place, "rev-parse", "--is-shallow-repository") == "true")
    lock.must(place, "fetch", "-q", "--prune", "--no-tags", *whole, place.remote, f"+refs/heads/*:refs/remotes/{place.remote}/*", timeout=600)
    archive_only_grows(place)
    return {n: f"refs/remotes/{place.remote}/{n}" for n in names}


KEPT = "refs/phong-thi/nhanh-nen"      # bản dài nhất của nhánh lưu nến mà máy này từng thấy. `git fetch`, `git pull` thay bản tải về thường, không thay ref này


def _archive_grew(place: lock.Place) -> bool:
    """Bản tải về của nhánh lưu nến có còn chứa đủ `KEPT` không; còn thì từ nay nhớ bản này. Chưa tải về bao giờ thì chưa có gì để nhớ."""
    ref = f"refs/remotes/{place.remote}/{registry.ARCHIVE}"
    if not _text(place, "for-each-ref", ref):
        return True
    if _text(place, "for-each-ref", KEPT):
        rc, _, err = lock.git(place.root, "merge-base", "--is-ancestor", KEPT, ref)
        if rc not in (0, 1):
            raise lock.Unsure(f"git merge-base lỗi: {err}")
        if rc:
            return False
    lock.must(place, "update-ref", KEPT, ref)
    return True


def archive_only_grows(place: lock.Place) -> None:
    """Nhánh lưu nến vừa tải về mà thiếu commit máy này từng thấy thì `Tampered`, kèm các lệnh gộp hai bản lại: bản cũ thắng ở chỗ hai bên khác nhau."""
    if not _archive_grew(place):
        name, kept = registry.ARCHIVE, _text(place, "rev-parse", "--short=12", KEPT)
        lost = _text(place, "rev-list", "--count", f"refs/remotes/{place.remote}/{name}..{KEPT}")
        raise lock.Tampered(
            f"nhánh {name} trên GitHub đã bị đẩy đè, hoặc bị xoá rồi tạo lại: mất {lost} commit, trong đó có thể có sổ chạy thử. Báo người dùng. "
            f"Máy này còn giữ đủ: trong thư mục của nhánh đó gõ git merge --no-edit --allow-unrelated-histories -X theirs {kept}, "
            f"git pull --no-rebase --no-edit --allow-unrelated-histories -X ours {place.remote} {name}, rồi git push {place.remote} HEAD:{name}. "
            "Đừng đẩy đè lần nữa")


def _archive_is_gone(place: lock.Place) -> str:
    rc, at, _ = lock.git(place.root, "log", "-1", "--format=%cd", "--date=format:%d/%m/%Y %H:%M", KEPT)
    back = (f"Máy này còn bản tải về, commit cuối lúc {at.decode().strip()}; không máy nào có bản mới hơn thì đẩy lại bằng git push {place.remote} "
            f"{KEPT}:refs/heads/{registry.ARCHIVE}") if rc == 0 else "Tìm bản mới nhất ở các máy khác (thư mục ssi-archive) rồi đẩy lại từ đó"
    return (f"GitHub không còn nhánh {registry.ARCHIVE}, nơi giữ nến SSI và mọi sổ chạy thử: có ai đã xoá nó. Báo người dùng, đừng tạo nhánh mới. {back}")


def registered(place: lock.Place, there: Mapping[str, str]) -> set[str]:
    """Các số có hồ sơ, ở đây hay ở bất kỳ nhánh nào trên GitHub."""
    found = {Path(n).stem for ref in there.values() for n in registry.names(place.root, ref, registry.IDEAS)}
    return {i for i in found | {f.stem for f in (place.root / registry.IDEAS).glob("0??.json")} if lock.valid_id(i)}


def versions(place: lock.Place, there: Mapping[str, str], idea: str) -> tuple[dict[str, dict], dict[str, dict]]:
    """{nhánh trên GitHub: hồ sơ của ý ở đó}, tách hai phần: nhánh có commit mà ở đây chưa có, và nhánh đã nằm trọn trong commit hiện tại
    (hồ sơ hỏng ở đó thì bỏ qua)."""
    name, out = f"{registry.IDEAS}/{idea}.json", ({}, {})
    merged = _text(place, "for-each-ref", "--format=%(refname)", "--merged", "HEAD", f"refs/remotes/{place.remote}/").split()
    for branch, ref in there.items():
        if row := _text(place, "ls-tree", ref, "--", name).split():
            try:
                out[ref in merged][branch] = registry.parse(lock.must(place, "cat-file", "blob", row[2]), f"{name} ở nhánh {branch} trên GitHub")
            except NotAllowed:
                if ref not in merged:
                    raise
    return out


def latest(there: Mapping[str, dict]) -> list[tuple[str, dict]]:
    """[(nhánh, bản)] của các bản chưa bị bản nào khác trong đó thay, ghi sau cùng đứng đầu. Bản nào thay bản nào thì xem lúc đăng ký nó đã biết
    bản nào (`seen`), không xem giờ: đồng hồ các máy lệch nhau. Một bản nằm ở nhiều nhánh thì lấy nhánh có lời duyệt."""
    saved = lambda found: registry.saved_at(found[1])
    replaced = {mark for x in there.values() for mark in x["seen"]}
    left = [found for found in there.items() if registry.marks(found[1])[-1] not in replaced]
    by = {registry.content_hash(x): (branch, x) for branch, x in sorted(left, key=lambda found: (bool(found[1]["approval"]), saved(found)))}
    return sorted(by.values(), key=saved, reverse=True)


def elsewhere(place: lock.Place, there: Mapping[str, str], idea: str, x: Optional[Mapping]) -> list[str]:
    """Các bản của ý trên GitHub mà hồ sơ `x` ở đây chưa tính tới, và lời duyệt của chính bản này nếu nó chỉ nằm ở nhánh khác. Bản chưa ai duyệt
    ở một nhánh đã gộp vào đây thì thôi: người gộp đã chọn."""
    ahead, merged = versions(place, there, idea)
    mine, out = registry.marks(x) if x else [], []
    for branch, other in latest({**ahead, **merged} if x else ahead):
        its, go = registry.marks(other), f"git switch {branch} rồi git pull --rebase"       # trơn thì git không chạy khi hai bên cùng có commit mới
        what = f"{registry.card(other)}, {'đã' if other['approval'] else 'chưa'} duyệt"
        if not x:
            out.append(f"nhánh {branch} trên GitHub có hồ sơ ý {idea}, {what}: {go}")
        elif its[0] == mine[0]:
            if other["approval"] and not x["approval"]:
                out.append(f"nhánh {branch} trên GitHub có lời duyệt của chính bản này: {go}")
        elif mine[-1] in other["seen"]:
            out.append(f"nhánh {branch} trên GitHub có bản mới hơn của ý {idea}, {what}: {go}. Vẫn muốn thi bản ở đây thì đăng ký lại nó (miễn "
                       "phí) rồi duyệt")
        elif its[-1] not in x["seen"] and (branch in ahead or other["approval"]):
            out.append(f"nhánh {branch} trên GitHub có bản khác của ý {idea}, {what}, mà bản ở đây chưa biết. Muốn thi bản nào thì ở nhánh của bản "
                       "đó đăng ký lại nó (miễn phí) rồi duyệt")
    return out


def preflight(place: lock.Place, idea: str, store: Path, today: date) -> tuple[str, dict]:
    """(commit sẽ chấm, hồ sơ ghi vào khoá), hoặc `NotAllowed` nêu mọi điều còn thiếu. Không mở file nến nào."""
    root, there, x = place.root, branches(place), registry.load(place.root, idea)
    if bad := elsewhere(place, there, idea, x) + registry.obstacles(root, idea):       # lời duyệt thường nằm ở nhánh của phiên AI
        raise NotAllowed("; ".join(bad))
    urls = _text(place, "remote", "get-url", "--all", place.remote) + "\n" + _text(place, "remote", "get-url", "--all", "--push", place.remote)
    if other := {plain_url(u) for u in urls.splitlines()} - {OFFICIAL}:
        bad.append(f"{place.remote} chỉ được trỏ tới {OFFICIAL}, đang có {', '.join(sorted(other))} (git remote -v)")
    head, branch = _text(place, "rev-parse", "HEAD"), _text(place, "rev-parse", "--abbrev-ref", "HEAD")
    if not {*_text(place, "for-each-ref", "--format=%(refname)", "--contains", head).split()} & {*there.values()}:
        bad.append("commit hiện tại chưa có trên GitHub: " + (
            f"git push -u {place.remote} {branch}" if branch != "HEAD" else
            f"đang không đứng ở nhánh nào, nên git switch -c thi-{idea} rồi git push -u {place.remote} thi-{idea}"))
    if x["min_per_day"] != room.min_per_day(load_settings(root / "config" / "settings.yaml")):
        bad.append("số lệnh/phiên tối thiểu trong hồ sơ khác luật")
    want, locks, words, books = registry.bars_manifest(root), lock.locked(place), lock.results(place), ledger.books(place, there)
    if why := ledger.used(books, idea):
        bad.append(why)
    bad += [f"bản kê nến: {p}" for p in bars.too_short(want, RULES, TradingCalendar.default())]
    if gone := bars.absent(store, want):
        bad.append(f"kho nến {store} thiếu {len(gone)} file: {', '.join(gone[:5])}")
    elif read_json(place.state / bars.CHECKED, {}).get("stamp") != bars.stamp(store, want):
        bad.append(f"kho nến {store} chưa đối chiếu với bản kê trên máy này, hoặc đã đổi từ lần đối chiếu trước: chạy "
                   "python -m backtest.exam bars check rồi gõ lại")
    begun, told = ledger.taken(books)
    everyone = {**begun, **locks}, {**told, **words}
    bad += registry.conflicts(root, x["strategy"], *everyone) + registry.entangled(root, idea, x["strategy"], *everyone)
    if registry.time_is_up(locks, words, today):
        bad.append(registry.OVER)
    if bad:
        raise NotAllowed("; ".join(bad))
    return head, {"content": registry.content_hash(x)}


def export(place: lock.Place, commit: str, dest: Path) -> None:
    """Chép đúng từng byte code, cấu hình và sổ ý của `commit`; cây làm việc, autocrlf, .gitattributes không ảnh hưởng."""
    rows = [row.split("\t", 1) for row in
            lock.must(place, "ls-tree", "-r", "-z", commit, "--", *registry.CODE_DIRS, "research/exam").decode("utf-8").split("\0") if row]
    files = [(meta.split()[2], name) for meta, name in rows if not name.endswith(".pyc")]      # Python chạy .pyc thay mã nguồn đã duyệt
    for (_, name), data in zip(files, lock.blobs(place, [sha for sha, _ in files])):
        out = dest / name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)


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


def _yard(spec: str, code: Optional[int], said: str) -> dict:
    if code == BAD_BARS:                                   # lỗi của kho, không phải của ý
        raise bars.BarsError(f"sân tập: {said.strip()}")
    if code and not said.strip():
        raise Killed(f"tiến trình đo {spec} bị ngắt giữa chừng (mã {code}), thường là do máy hết bộ nhớ: chưa đo được gì, gõ lại lệnh")
    if code != 0:
        raise NotAllowed(f"sân tập: {said[-3000:].strip() or 'đo quá lâu'}")
    return json.loads(said.splitlines()[-1])


def measure(tree: Path, spec: str, store: Path, *how: str, stop: Callable[[], bool] = lambda: False) -> dict:
    """Số đo sân tập của ý `spec`, chạy trong bản chép sạch `tree` của một commit. `how`: xem `child.py`."""
    return _yard(spec, *child(tree, "yard", spec, Path(store).resolve(), *how, timeout=REHEARSAL_SECONDS, stop=stop))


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
        compare_yard(_yard(x["strategy"], *yard[:2]), x["yard"])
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


def _one_word_a_rule(place: lock.Place, idea: str, commit: str) -> None:
    """Dừng khi một ý khác cùng luật đã có chữ. Hỏi cả trước lẫn sau khi chấm: hai cửa sổ có thể chấm hai số của một luật cùng lúc."""
    words = {i: w for i, w in lock.results(place).items() if i != idea}
    if twins := registry.twins_of_locked(place.root, idea, {"commit": commit}, lock.locked(place), words):
        raise NotAllowed(f"ý {idea} đã khoá, nhưng là cùng một luật với ý {', '.join(twins)} đã có chữ: ý {idea} không được chữ nào nữa")


def run(place: lock.Place, idea: str, store: Path, today: date, reports: Path, take_over: bool = False,
        say: Callable[[str], None] = print) -> str:
    if bad := lock.audit(place):
        raise lock.Tampered("; ".join(bad))
    x, was = registry.load(place.root, idea), lock.opened(place, idea)
    word = lock.results(place).get(idea)
    if was and x and registry.content_hash(x) != was["note"]["content"]:
        raise NotAllowed(f"số {idea} đã khoá cho một hồ sơ KHÁC hồ sơ ở đây: {registry.card(registry.as_locked(place.root, idea, was))}, "
                         f"{'đã' if word else 'chưa'} có chữ. " +
                         ("" if word else f"Chấm nốt bản đó: git checkout {was['commit'][:12]} -- {registry.IDEAS}/{idea}.json rồi gõ lại. ") +
                         "Bản ở đây chưa bao giờ được chấm; muốn thi nó thì đăng ký bằng số chưa dùng")
    if word:
        return word                                        # đã chấm: chỉ đọc lại chữ
    if was:
        _one_word_a_rule(place, idea, was["commit"])
    if was and was["note"]["python"] != PYTHON:
        raise NotGraded(f"ý {idea} đã khoá trên Python {was['note']['python']}, máy này là {PYTHON}: cài đúng bản đó rồi gõ lại")
    commit, note = (was["commit"], was["note"]) if was else preflight(place, idea, store, today)
    Path(reports).mkdir(parents=True, exist_ok=True)       # không ghi được vào đây thì biết trước khi khoá
    with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
        tree = Path(tmp)
        export(place, commit, tree)
        if not was:
            say(f"Sắp khoá ý {idea}: {x['title']}. Lời duyệt lúc {datetime.fromisoformat(x['approval']['at']):%H:%M %d/%m}: "
                f"“{x['approval']['words']}”. Không phải ý này thì bấm Ctrl+C.")
            say("Diễn tập trên nến giả và đo lại ở sân tập, mất vài phút…")
            note |= {"python": PYTHON, "frame": rehearse(tree, x, store)}
        sha = lock.acquire(place, idea, commit, note, take_over)
        say(f"Đã khoá ý {idea} trên GitHub. Đang chấm. Ý nào cũng đợi đúng {note['frame'] // 60} phút mới có kết quả.")
        word = score(place, tree, idea, store, note["frame"])
        _one_word_a_rule(place, idea, commit)
        if word == DAT:
            try:
                shutil.copyfile(tree / REPORT, page := Path(reports) / f"{idea}.html")
            except OSError as e:
                raise NotGraded(f"chưa ghi được báo cáo {page} ({e.strerror}): đóng file đó hoặc dọn chỗ rồi gõ lại đúng lệnh này") from None
    lock.publish(place, idea, sha, word)
    return word
