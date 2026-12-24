"""Phòng thi: chấm mỗi ý trong ngày đúng một lần. Hướng dẫn: docs/phong_thi.md.

    python -m backtest.exam try research/exam/yard/2027-01      (thử nhiều ý một lượt ở sân tập, không tính là lần thi: docs/san_tap.md)
    python -m backtest.exam register 001 --strategy strategy.ten_file:TenLop --title … --kind … --reason … --source …
                                         --vn-data no --since-2023 no
    python -m backtest.exam approve 001 --words "nguyên lời duyệt của người dùng"
    python -m backtest.exam run 001              (chỉ trên máy có kho nến và đẩy được tag lên GitHub)
    python -m backtest.exam forward              (thứ Bảy, sau khi lưu nến SSI: chạy thử các ý đã ĐẠT trên phiên mới; docs/chay_thu.md)
    python -m backtest.exam list                 (trạng thái mọi ý, kiểm khoá trên GitHub còn nguyên)
    python -m backtest.exam bars check           (kho nến khớp bản kê không; chỉ in số đếm; phải chạy trên máy thi trước khi thi)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Mapping, Optional, Sequence

from backtest.exam import bars, forward, ledger, lock, practice, registry, room
from backtest.exam import run as runner
from backtest.exam.rules import DAT, RULES
from backtest.fence import SealedDates
from core.calendar import TradingCalendar
from core.clock import SystemClock
from core.settings import REPO_ROOT, BadSettings, MissingSetting, Settings, load_holidays, load_settings
from utils.atomic_io import write_json_atomic

_TEXTS = {"title": "tên ý", "kind": "loại hiệu ứng", "reason": "lý do kinh tế", "source": "nguồn"}
EXPECTED = (registry.NotAllowed, lock.Refused, lock.Unsure, lock.Tampered, runner.NotGraded, runner.Killed, bars.BarsError, SealedDates,
            MissingSetting, BadSettings)


def here(settings: Settings) -> lock.Place:
    """Kho code này, và chỗ máy này nhớ các ý nó đã khoá."""
    return lock.Place(REPO_ROOT, settings.path("paths.state_dir") / "exam")


def default_store(data_dir: Path, cmd: str) -> Path:
    """`try` đo trên kho chỉ có nến sân tập (import_entrade_1m.py --yard): phiên AI không cần cầm nến phòng thi. `register` dùng đúng kho mà `run`
    sẽ dùng, khi máy này có kho đó."""
    full = Path(data_dir) / "ext" / "entrade_1m"
    yard = full.with_name("entrade_yard")
    if (cmd == "try" and yard.is_dir()) or (cmd in ("try", "register") and not full.is_dir()):
        return yard
    return full


def _unused(place: lock.Place, idea: str, now: datetime) -> tuple[dict[str, dict], dict[str, str], dict[str, str]]:
    """(mọi khoá, mọi chữ, mọi nhánh) trên GitHub, sau khi chắc khoá còn nguyên, số này chưa ai dùng và chưa tới lúc phải dừng. Ý đang hay đã chạy
    thử cũng nằm trong khoá và chữ: nó chiếm số, chiếm luật và chiếm lượt như ý đã thi."""
    if bad := lock.audit(place):
        raise lock.Tampered("; ".join(bad))
    locks = lock.locked(place)
    if idea in locks:
        raise registry.NotAllowed(f"số {idea} đã khoá trên GitHub, không đăng ký hay duyệt lại được; dùng số chưa dùng")
    there, words = runner.branches(place), lock.results(place)
    books = ledger.books(place, there)
    if why := ledger.used(books, idea):
        raise registry.NotAllowed(why)
    if registry.time_is_up(locks, words, now.date()):
        raise registry.NotAllowed(registry.OVER)
    begun, told = ledger.taken(books)
    return {**begun, **locks}, {**told, **words}, there


def _costs(settings: Settings) -> None:
    """Hai ô chi phí còn trống hay điền sai kiểu thì dừng ở đây."""
    try:
        room.exam_settings(settings)
    except (MissingSetting, ValueError) as e:
        raise registry.NotAllowed(f"config/settings.yaml: {e.args[0]}. Hai ô này lấy từ kết quả kiểm toán chi phí mà người dùng chạy trên laptop "
                                  "(python -m backtest.cost_audit; docs/phong_thi.md, bước 6). AI không tự điền") from None


def _register(a, place: lock.Place, settings: Settings, store: Path, now: datetime) -> int:
    root, text = place.root, {k: getattr(a, k) for k in (*_TEXTS, *registry.QUESTIONS)}
    locks, words, there = _unused(place, a.idea, now)
    commit = registry.ready(root, a.idea, a.strategy)               # soát code TRƯỚC khi chạy nó; sân tập mất vài phút
    if bad := (registry.unanswered(text) + registry.no_room(root, a.idea) + registry.conflicts(root, a.strategy, locks, words)
               + registry.entangled(root, a.idea, a.strategy, locks, words)):
        raise registry.NotAllowed("; ".join(bad))
    _costs(settings)
    ahead, merged = runner.versions(place, there, a.idea)
    others = {**merged, **ahead}
    for branch, x in runner.latest(others):
        print(f"Phải nói với người duyệt: số {a.idea} trên GitHub đang là {registry.card(x)}, {'đã' if x['approval'] else 'chưa'} duyệt, nhánh "
              f"{branch}; bản đăng ký bây giờ sẽ thay nó. Muốn giữ cả hai thì bấm Ctrl+C và đăng ký ý này bằng số chưa dùng.")
    rule, code = registry.rule(root, a.strategy, commit), next(iter(registry.sources(root, a.strategy, commit).values()))
    own = practice.off_template(root, commit, code)
    registry.gather(place)                                          # sau khi tải mọi nhánh về (`_unused`)

    def note(result: dict) -> None:
        about = {"title": a.title, "kind": a.kind, "rule": rule, "code": hashlib.sha256(code).hexdigest()}
        registry.log_yard(root, a.idea, a.strategy, commit, {**about, **result}, now.date(), place.state)
        print(f"Đã ghi lần đo này vào {registry.YARD_LOG}; nhớ commit, kể cả khi ý bị từ chối.")
    print("Đang đo ở sân tập, mất vài phút…", flush=True)
    try:
        with tempfile.TemporaryDirectory(prefix="phong-thi-", ignore_cleanup_errors=True) as tmp:
            runner.export(place, commit, Path(tmp))
            yard = runner.measure(Path(tmp), a.strategy, store)
    except registry.NotAllowed as e:
        note({"refused": str(e)})
        raise
    shown = {k: v for k, v in yard.items() if k != "entries"}
    print(f"Sân tập (không phải bằng chứng): {json.dumps(shown, ensure_ascii=False)}")
    note(shown)
    alike, ruler = registry.lookalikes(root, a.idea, yard["entries"], locks), registry.ruler_changes(root, locks)
    times, n = registry.times_measured(root, a.idea, a.strategy, rule), registry.yard_totals(root)
    print(f"Phải nói với người duyệt: ý này đã được đo {times} lần ở sân tập, trong tổng số {n['times']} lần đo của {n['rules']} luật, {n['kinds']} kiểu "
          f"({registry.YARD_LOG}).")
    if own:
        print(f"Phải nói với người duyệt: ý này không theo khuôn vào/ra chung ({'; '.join(own)}), nên phải đọc cả phần vào, ra và stop của nó.")
    if why := registry.skips_exam({"answers": text}):
        print(f"Phải nói với người duyệt: ý này không vào phòng thi vì {why}. Duyệt xong nó đi thẳng bước chạy thử trên phiên mới, mỗi lần nhìn phải đạt "
              f"p < {RULES.idea_alpha / len(RULES.looks):.5f}, và vẫn mất một lượt trong quỹ.")
    for idea, share in alike.items():
        print(f"Phải nói với người duyệt: {share:.0%} lệnh sân tập trùng ngày và chiều với ý {idea}.")
    if ruler:
        print(f"Phải nói với người duyệt: từ lần khoá gần nhất, máy chấm đã đổi: {'; '.join(ruler)}")
    registry.register(root, a.idea, a.strategy, text, yard, room.min_per_day(settings), now, commit, alike, ruler,
                      {mark for x in others.values() for mark in registry.marks(x)}, own)
    print(f"Đã ghi {registry.IDEAS}/{a.idea}.json. Commit cả hai file, rồi hỏi người dùng duyệt.")
    return 0


def _record(place: lock.Place, there: dict[str, str], idea: str, sealed: str) -> tuple[str, Optional[dict]]:
    """(nhánh, hồ sơ của ý). Nhánh là "" khi hồ sơ nằm ở đây. Nhánh khác có bản đã thay bản ở đây, hoặc có lời duyệt của chính bản này, thì lấy ở đó: phiên
    AI ghi hồ sơ và lời duyệt ở nhánh của nó. `sealed`: hash của bản đã khoá hay đang chạy thử; từ lúc đó không bản nào thay được nữa."""
    x = registry.load(place.root, idea)
    if x and sealed:
        return "", x
    ahead, merged = runner.versions(place, there, idea)
    every = {**merged, **ahead}
    for branch, other in [(b, v) for b, v in every.items() if registry.content_hash(v) == sealed] + runner.latest(every):
        if x is None or registry.marks(x)[-1] in other["seen"] or (
                other["approval"] and not x["approval"] and registry.content_hash(other) == registry.content_hash(x)):
            return branch, other
    return "", x


def _state(x: Optional[dict], note: Optional[dict], word: str, book: ledger.Book) -> list[str]:
    """Ý đang ở đâu, chưa kể phần chạy thử. `note`: hồ sơ ghi trong khoá, nếu đã khoá."""
    mine, idle = registry.content_hash(x) if x else "", [] if book.rows or book.trouble else ["chưa bắt đầu chạy thử"]
    if note and x and mine != note["content"]:
        return ["hồ sơ ở đây KHÁC bản đã khoá, chưa bao giờ được chấm"]
    if word or note:
        return [word or "đã khoá, chưa có kết quả", *(idle if word == DAT else [])]
    if book.rows or not x:
        return ["hồ sơ ở đây KHÁC bản đang chạy thử"] if x and mine != book.rows[0]["content"] else []
    if not x["approval"]:
        return ["chờ duyệt"]
    return ["đã duyệt, không phải thi", *idle] if registry.skips_exam(x) else ["đã duyệt, chưa thi"]


def _elsewhere(place: lock.Place, used: Mapping[str, Mapping]) -> str:
    """Những lượt đã trừ mà research/log.md ở đây chưa có dòng: ý và lần thử ở nhánh chưa gộp về, ý đã khoá hay đã chạy thử (`used`) mà nhánh không còn."""
    lost = registry.astray(place.root)
    out = [registry.where(lost)] * bool(lost)
    out += [f"ý {i}: không nhánh nào còn dòng lần thử của nó, chép lại từ git show {used[i]['commit'][:12]}:{registry.LOG}"
            for i in registry.away(place.root, used) if i not in dict(lost)]
    return f", chưa kể {' và '.join(out)}" if out else ""


def _runs(idea: str, books: Mapping[str, ledger.Book], today: date, cal: TradingCalendar) -> tuple[list[str], bool]:
    """(các lượt chạy thử của ý, bằng lời; có lượt nào đang kẹt hay sổ hỏng không)."""
    out, trouble = [], False
    for name, what in ((idea, ""), (idea + ledger.AGAIN, "lượt thứ hai: ")):
        book = books.get(name, ledger.Book([]))
        bad = [x for x in (ledger.stuck(book.rows, today, cal) if book.rows else "", book.trouble) if x]
        out += ([what + ledger.status(book.rows)] if book.rows else []) + bad
        trouble = trouble or bool(bad)
    return out, trouble


def overview(place: lock.Place, now: datetime) -> tuple[list[str], bool]:
    """(mỗi ý một dòng, quỹ, khoá trên GitHub; có chỗ nào hỏng không). Không có con số lãi lỗ nào."""
    out: list[str] = []
    bad, words, there = lock.audit(place), lock.results(place), runner.branches(place)
    locks = {i: x for i, x in lock.locked(place).items() if x}      # tag làm tay không có nội dung: đã nằm trong `bad`
    books, twice = ledger.books(place, there), registry.doubled(place.root)
    trouble = bool(twice)
    cal = TradingCalendar.from_dates(load_holidays(place.root / forward.HOLIDAYS))
    for idea in sorted({*locks, *map(ledger.idea_of, books), *runner.registered(place, there)}):
        book = books.get(idea, ledger.Book([]))
        said, wrong = _runs(idea, books, now.date(), cal)
        note = locks[idea]["note"] if idea in locks else None
        try:
            branch, x = _record(place, there, idea, note["content"] if note else book.rows[0]["content"] if book.rows else "")
            title = x["title"] + (f" (nhánh {branch})" if branch else "") if x else "không còn hồ sơ trên nhánh nào"
            line = f"{title}: {'; '.join([*_state(x, note, words.get(idea, ''), book), *said])}"
        except registry.NotAllowed as e:                            # hồ sơ hỏng: các ý khác vẫn phải hiện ra
            line, trouble = "; ".join([e.args[0], *said]), True
        trouble = trouble or wrong
        out.append(f"{idea}  {line}")
    out.append(". ".join([f"Quỹ: đã dùng {registry.trials_used(place.root)}/{RULES.quota} lượt{_elsewhere(place, {**ledger.taken(books)[0], **locks})}", *twice]) + ".")
    if registry.time_is_up(locks, words, now.date()):
        out.append(f"Dừng: {registry.OVER}")
    out.append("Khoá trên GitHub: " + ("; ".join(bad) if bad else "còn nguyên."))
    return out, bool(bad) or trouble


def _bars(a, place: lock.Place, settings: Settings, store: Path) -> int:
    f, first, last, cal = place.root / registry.MANIFEST, RULES.first_day, RULES.last_day, TradingCalendar.default()
    old = registry.bars_manifest(place.root) if a.what == "check" or f.is_file() else None
    n = bars.survey(bars.load(store, first, last, cal, "exam", settings.require("contract.roll_days_before_expiry")), first, last, cal, settings)
    print(f"{n['sessions']} phiên có nến, thiếu {n['missing']} phiên so với lịch, quãng thiếu dài nhất {n['longest']} phiên.")
    print(f"{n['rolls']} lần đổi hợp đồng, đo được chênh giá ở {n['measured']} lần.")
    bars.must_be_whole(n, store)
    if a.what == "manifest":
        want = bars.manifest(store, last)
        if short := bars.too_short(want, RULES, cal):
            raise bars.BarsError(f"{'; '.join(short)}. Tháng thiếu phiên: {bars.thin(want, first, cal)}. {bars.RELOAD}")
        if old and old["sha256"] != want["sha256"]:
            raise registry.NotAllowed(
                f"đã có {registry.MANIFEST} và nó khác kho này ở {bars.different_months(want, old)}. Máy thi thứ hai không lập bản kê, chỉ chạy "
                "bars check. Muốn mọi ý từ nay chấm trên kho này thì chấm xong các ý đã khoá, xoá file đó rồi gõ lại")
        write_json_atomic(want, f)
        print(f"Đã ghi {registry.MANIFEST} (chỉ hash và số đếm). Commit file này, rồi chạy bars check.")
        return 0
    bars.check_manifest(store, old)
    write_json_atomic({"stamp": bars.stamp(store, old)}, place.state / bars.CHECKED)
    print("Kho nến khớp bản kê.")
    return 0


def main(argv: Optional[Sequence[str]] = None, place: Optional[lock.Place] = None, now: Optional[datetime] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m backtest.exam", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="kho nến Entrade 1 phút (mặc định <data_dir>/ext/entrade_1m; đo ở sân tập thì "
                    "<data_dir>/ext/entrade_yard nếu có)")
    ap.add_argument("--reports", type=Path, default=Path.home() / "phong-thi", help="nơi ghi báo cáo của ý ĐẠT, ngoài repo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("try", help="thử nhiều ý một lượt ở sân tập")
    p.add_argument("what", nargs="+", type=Path, help=f"file hoặc thư mục trong {practice.FOLDER}/")
    p = sub.add_parser("register", help="đo ở sân tập rồi đăng ký ý")
    p.add_argument("idea")
    p.add_argument("--strategy", required=True, help="strategy.<file>:<Lớp>")
    for k, what in _TEXTS.items():
        p.add_argument(f"--{k}", required=True, help=what)
    for k, what in registry.QUESTIONS.items():
        p.add_argument(f"--{k.replace('_', '-')}", required=True, choices=["yes", "no"], help=f"{what}?")
    p = sub.add_parser("approve", help="ghi lời duyệt của người dùng")
    p.add_argument("idea")
    p.add_argument("--words", required=True, help="nguyên lời duyệt")
    p = sub.add_parser("run", help="khoá rồi chấm, đúng một lần")
    p.add_argument("idea")
    p.add_argument("--take-over", action="store_true", help="nhận tiếp ý đã khoá ở máy khác nhưng chưa có kết quả")
    sub.add_parser("list", help="trạng thái các ý và khoá trên GitHub")
    p = sub.add_parser("forward", help="chạy thử trên phiên mới: ghi thêm các phiên vừa lưu vào sổ")
    p.add_argument("--gone", metavar="NGÀY", nargs="+", type=date.fromisoformat, default=[],
                   help="các phiên (YYYY-MM-DD) SSI không còn nến và người dùng đã đồng ý bỏ: ghi là thiếu dữ liệu")
    p.add_argument("--report", metavar="MÃ", default="", help="chỉ làm lại báo cáo các lần nhìn đã có của một ý; không thêm phiên nào vào sổ")
    p = sub.add_parser("bars", help="kho nến")
    p.add_argument("what", choices=["manifest", "check"])
    a = ap.parse_args(argv)
    try:
        registry.must_be_settled(place.root if place else REPO_ROOT)
        settings = load_settings((place.root if place else REPO_ROOT) / "config" / "settings.yaml")
        TradingCalendar.default()                                   # lịch nghỉ gõ sai thì nói ngay, đừng đợi tiến trình con vấp phải
        place = place or here(settings)
        now, store = now or SystemClock().now(), a.store or default_store(settings.path("paths.data_dir"), a.cmd)
        if a.cmd == "try":
            _costs(settings)
            return practice.run(place, a.what, store, room.min_per_day(settings), now)
        if a.cmd == "register":
            return _register(a, place, settings, store, now)
        if a.cmd == "approve":
            locks, words, there = _unused(place, a.idea, now)
            x = registry.load(place.root, a.idea)
            bad = runner.elsewhere(place, there, a.idea, x)         # không để lời duyệt rơi vào một bản đã cũ, hay một luật vừa có chữ dưới số khác
            if x and not bad:
                bad = registry.conflicts(place.root, x["strategy"], locks, words) + registry.entangled(place.root, a.idea, x["strategy"], locks, words)
            if bad:
                raise registry.NotAllowed("; ".join(bad))
            registry.approve(place.root, a.idea, a.words, now)
            print(f"Đã ghi lời duyệt ý {a.idea} {registry.card(x)} và một dòng lần thử vào {registry.LOG}. Commit rồi push.")
            return 0
        if a.cmd == "list":
            lines, trouble = overview(place, now)
            print("\n".join(lines))
            return 1 if trouble else 0
        if a.cmd == "bars":
            return _bars(a, place, settings, store)
        if a.cmd == "forward":
            return forward.run(place, now, a.reports, a.gone, a.report)
        word, report = runner.run(place, a.idea, store, now.date(), a.reports, a.take_over), a.reports / f"{a.idea}.html"
        print(word)
        if word == DAT and report.is_file():
            print(f"Báo cáo: {report} (chỉ bạn mở; không dán vào phiên AI trước khi chạy thử xong)")
        return 0                                                    # ĐẠT và KHÔNG cùng một mã thoát
    except EXPECTED as e:
        print(e.args[0], file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Đã dừng. Làm tiếp: gõ lại đúng lệnh vừa rồi.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():                                     # ống hay file trên Windows dùng bảng mã cũ, không có chữ "Đ", "Ạ"
            stream.reconfigure(encoding="utf-8", line_buffering=True)
    raise SystemExit(main())
