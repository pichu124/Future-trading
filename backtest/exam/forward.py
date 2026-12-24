"""Chạy thử trên phiên mới (CLAUDE.md mục 6b; research/log.md 23/12/2026, luật 3). Hướng dẫn: docs/chay_thu.md.

Mỗi thứ Bảy, sau khi lưu nến SSI, phát lại các phiên vừa qua bằng đúng code đã đóng băng rồi ghi thêm vào sổ của ý (`ledger.py`). Không có đường đặt lệnh.
Lãi lỗ chỉ được nhìn sau 120 / 240 / 480 phiên ĐÃ CHƠI.

- Lần nào cũng tính lại từ dòng đầu rồi so với sổ: lệch một dòng là dừng, không ghi gì.
- Dòng đầu lên GitHub trước phiên đầu tiên, và bản lên trước là bản đúng: xoá đi làm lại không đổi được gì.
- Nến của một phiên là BẢN ĐẦU TIÊN được lưu sau khi phiên đó xong (SSI có sửa ngược); mỗi dòng ghi dấu của đúng những file đã dùng.
- Phiên đã ghi thì chính sổ nói ngày nào là phiên; sửa lịch nghỉ sau đó chỉ ảnh hưởng tới các phiên chưa ghi.
- Một ý chỉ chạy thử lần thứ hai khi bot đã khoá nó vì chạm trần sụt giảm và người dùng xin mở lại (`second`).
"""
from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Callable, Iterable, Iterator, Mapping, Optional, Sequence

from backtest import fence
from backtest.exam import bars, ledger, lock, registry
from backtest.exam import run as runner
from backtest.exam.ledger import BEFORE, BROKE, GONE, NO, NOT_YET, PLAYED, SHORT, YES, Rows, vn, where
from backtest.exam.registry import ARCHIVE, NotAllowed
from backtest.exam.rules import DAT, RULES
from core import contracts
from core.calendar import TradingCalendar
from core.clock import to_vn
from core.models import Bar
from core.settings import BadSettings, MissingSetting, Settings, load_holidays, load_settings

BARS = "ssi/ohlc1m"                                        # thư mục nến hợp đồng trên nhánh lưu nến (docs/ssi_archive.md)
EXTRA = 5                                                  # nạp dư chừng này phiên so với lịch sử mà ý cần
OVER = time(15)                                            # file lưu trước giờ này của chính ngày đó thì chưa đủ phiên
LATE = 31                                                  # ngày. Kho nến lưu mỗi tuần, nên cũ hơn thế thì hoặc kho bị bỏ quên, hoặc đồng hồ máy sai
HOLIDAYS = "config/holidays.yaml"
_TROUBLE = (NotAllowed, lock.Unsure, lock.Tampered, runner.Killed, fence.SealedDates, MissingSetting, BadSettings)
Key = tuple[str, date]                                     # (hợp đồng, phiên)


@dataclass(frozen=True)
class Job:
    """Một ý ở bước này: hồ sơ `x` và commit chứa code đã đóng băng."""
    commit: str
    x: dict


@dataclass(frozen=True)
class Day:
    """Một phiên: các file nến đưa cho ý, và vì sao thiếu (nếu thiếu)."""
    day: date
    contract: str                                          # hợp đồng bot giao dịch hôm đó
    files: dict[str, str]                                  # hợp đồng → dấu của file
    why: str = ""
    gone: bool = False                                     # không chơi được phiên này


@dataclass(frozen=True)
class Files:
    """Nến trên nhánh lưu: bản đầu tiên lưu sau khi phiên đã xong, mọi bản từng có, và các file đang nằm trên nhánh."""
    first: Mapping[Key, str]
    ever: frozenset[tuple[Key, str]]
    now: frozenset[Key]


@dataclass(frozen=True)
class Week:
    """Một lần gõ lệnh."""
    place: lock.Place
    files: Files
    cal: TradingCalendar                                   # config/holidays.yaml hôm nay
    today: date
    reports: Path
    gone: frozenset[date]                                  # các phiên người dùng đã đồng ý bỏ vì không còn nến
    say: Callable[[str], None]


# -------------------------------------------------------------------- nến ----

def _key(file: str) -> Optional[Key]:
    m = re.fullmatch(rf"{BARS}/(VN30F\d{{4}})/(\d{{4}}-\d\d-\d\d)\.parquet", file)
    return m and (m[1], date.fromisoformat(m[2]))


def _files(place: lock.Place, ref: str) -> Files:
    first, ever = {}, set()
    for _, at, _, file, sha in lock.history(place, [ref], BARS):
        if (key := _key(file)) and sha.strip("0"):
            ever.add((key, sha))
            if to_vn(datetime.fromisoformat(at)) >= datetime.combine(key[1], OVER):
                first.setdefault(key, sha)
    there = lock.must(place, "ls-tree", "-r", "-z", "--name-only", ref, "--", BARS).decode("utf-8").split("\0")
    return Files(first, frozenset(ever), frozenset(key for file in there if (key := _key(file))))


def _calendar(today: TradingCalendar, rows: Rows) -> TradingCalendar:
    """Lịch của riêng cuốn sổ: tới phiên cuối đã ghi thì phiên là đúng những ngày có trong sổ, sau đó theo lịch hôm nay."""
    kept = {date.fromisoformat(r["day"]) for r in rows if "state" in r}
    if not kept:
        return today
    first, last = min(kept), max(kept)
    span = {first + timedelta(i) for i in range((last - first).days + 1)}
    return TradingCalendar.from_dates({*(d for d in today.holidays if d not in span), *(d for d in span - kept if d.weekday() < 5)})


def _sessions(first: date, last: date, cal: TradingCalendar) -> list[date]:
    return [d for i in range((last - first).days + 1) if cal.is_trading_day(d := first + timedelta(i))]


def _wanted(d: date, cal: TradingCalendar, roll_days: int) -> tuple[list[str], list[str]]:
    """(hợp đồng phải có đủ nến thì mới chơi được phiên này, hợp đồng chỉ cần để đo chênh giá lúc đổi)."""
    now = {contracts.trading_contract(d, cal, roll_days), contracts.front_month(d, cal)}
    return sorted(now), sorted({contracts.trading_contract(cal.next_trading_day(d), cal, roll_days)} - now)


def _new_day(d: date, first: Mapping[Key, str], read: Mapping[Key, Optional[list[Bar]]], cal: TradingCalendar, settings: Settings) -> Day:
    roll_days = settings.require("contract.roll_days_before_expiry")
    must, extra = _wanted(d, cal, roll_days)

    def wrong(symbol: str) -> str:
        if (symbol, d) not in first:
            return "không có file"
        got = read[symbol, d]
        return "file không dùng được" if got is None else bars.cut_short([b.start for b in got], settings) if symbol in must else ""
    why = {s: w for s in (*must, *extra) if (w := wrong(s))}
    gone = any(s in why for s in must)
    return Day(d, contracts.trading_contract(d, cal, roll_days), {} if gone else {s: first[s, d] for s in (*must, *extra) if s not in why},
               "; ".join(f"{s}: {w}" for s, w in why.items()), gone)


def _cost_of_giving_up(absent: Sequence[Key], cal: TradingCalendar, roll_days: int) -> str:
    """Bỏ các file này thì mất những phiên nào: người dùng phải biết trước khi đồng ý."""
    out = ["sổ sẽ ghi các phiên đó là thiếu dữ liệu"]
    for d in sorted({d for _, d in absent}):
        must, extra = _wanted(d, cal, roll_days)
        if extra:
            plays = "" if any((s, d) in absent for s in must) else "phiên đó vẫn được chơi, nhưng "
            out.append(f"riêng {vn(d)} là phiên cuối trước khi đổi hợp đồng: {plays}không đo được chênh giá thì ít nhất {RULES.adr_days} phiên đầu của "
                       "hợp đồng mới không được đếm")
    return "; ".join(out)


def _new_days(week: Week, new: Sequence[date], cal: TradingCalendar, settings: Settings) -> list[Day]:
    """Các phiên chưa có trong sổ. File chưa bao giờ được lưu thì tải lại được, nên dừng lại hỏi trước khi ghi là thiếu, và chỉ bỏ đúng ngày đã hỏi."""
    files, roll = week.files, settings.require("contract.roll_days_before_expiry")
    if poor := sorted({d.year for d in new if not week.cal.known(d.year)}):
        raise NotAllowed(_unknown(poor[0]))
    keys = [(s, d) for d in new for part in _wanted(d, cal, roll) for s in part]
    if absent := [(s, d) for s, d in keys if (s, d) not in files.first and d not in week.gone]:
        early = " (bản đang có được lưu trước khi hết phiên: xoá nó, commit và push, rồi mới tải lại)"
        names = ", ".join(f"{s}/{d}{early * ((s, d) in files.now)}" for s, d in absent[:6])
        raise NotAllowed(f"nhánh {ARCHIVE} thiếu {len(absent)} file: {names}{' …' if len(absent) > 6 else ''}. Tải lại tuần đó "
                         f"(docs/ssi_archive.md) rồi gõ lại. SSI không trả về nến thì hỏi người dùng hôm đó sàn có nghỉ không: có nghỉ thì thêm ngày đó vào "
                         f"{HOLIDAYS}, commit, push rồi gõ lại; không nghỉ thì gõ lại kèm --gone {' '.join(sorted({str(d) for _, d in absent}))}, "
                         f"{_cost_of_giving_up(absent, cal, roll)}")
    read = _read(week.place, [(k, files.first[k]) for k in keys if k in files.first])
    return [_new_day(d, files.first, read, cal, settings) for d in new]


def _read(place: lock.Place, files: Sequence[tuple[Key, str]]) -> dict[Key, Optional[list[Bar]]]:
    return {key: bars.archived(data, *key) for (key, _), data in zip(files, lock.blobs(place, [sha for _, sha in files]))}


def _old_day(row: Mapping, files: Files) -> Day:
    """Phiên đã ghi thì dùng đúng các file đã ghi; file tới muộn hay bị sửa sau đó không đổi được gì."""
    d = date.fromisoformat(row.get("day") or row["closed"])
    if other := [s for s, sha in row["bars"].items() if ((s, d), sha) not in files.ever]:
        raise lock.Tampered(f"nến {other[0]} phiên {vn(d)} trên nhánh {ARCHIVE} khác bản đã dùng trong sổ: nhánh đó bị viết lại lịch sử? Báo người dùng")
    return Day(d, row["contract"], dict(row["bars"]), row.get("why", ""), row.get("state") == GONE)


def _check_contracts(days: Iterable[Day], cal: TradingCalendar, roll_days: int) -> None:
    """Lịch nghỉ sửa sau có thể dời ngày đáo hạn, và một phiên đã ghi đáng ra phải chơi bằng hợp đồng khác."""
    for d in days:
        if d.files and (now := contracts.trading_contract(d.day, cal, roll_days)) != d.contract:
            raise NotAllowed(f"phiên {vn(d.day)} đã chơi bằng {d.contract}, mà theo {HOLIDAYS} bây giờ thì phải là {now}: ngày nghỉ vừa sửa đã dời ngày đáo "
                             "hạn. Sổ không tính tiếp được. Báo người dùng, đừng sửa sổ hay lịch cho khớp nhau")


def _unknown(year: int) -> str:
    return (f"{HOLIDAYS} chưa khai đủ ngày nghỉ năm {year}: điền theo thông báo của sở (python scripts/check_calendar.py), commit rồi gõ lại. Thiếu ngày nghỉ "
            "thì số phiên và ngày đáo hạn đều có thể sai")


# ------------------------------------------------------------------ các ý ----

def _job(place: lock.Place, there: Mapping[str, str], idea: str, rows: Rows, locks: Mapping[str, Mapping], words: Mapping[str, str]) -> Optional[Job]:
    """Ý này chạy thử bằng bản nào; None = nó không ở bước này. Có sổ rồi thì chính dòng đầu của sổ trả lời, hồ sơ trên các nhánh sau đó ra sao cũng vậy."""
    if rows:
        commit = rows[0]["commit"]
        if idea in locks and commit != locks[idea]["commit"]:
            raise lock.Tampered(f"dòng đầu của sổ ghi commit {commit[:12]}, khác bản đã khoá để thi ({locks[idea]['commit'][:12]}). Báo người dùng")
        return Job(commit, registry.as_locked(place.root, idea, {"commit": commit}))       # đúng hồ sơ hay không thì `_same` so ở dòng đầu
    if idea in locks:
        return Job(locks[idea]["commit"], registry.as_locked(place.root, idea, locks[idea])) if words.get(idea) == DAT else None
    return _approved(place, there, idea)


def _approved(place: lock.Place, there: Mapping[str, str], idea: str) -> Optional[Job]:
    """Ý không phải thi, đã duyệt, chưa có sổ: bản duy nhất còn hiệu lực trên GitHub. Mốc đăng ký là lúc lời duyệt có mặt ở đó."""
    ahead, merged = runner.versions(place, there, idea)
    ready = lambda x: registry.skips_exam(x) and x["approval"]
    found, mine = runner.latest({**merged, **ahead}), registry.load(place.root, idea)
    if mine and ready(mine) and not any(registry.marks(mine)[-1] in (registry.marks(x)[-1], *x["seen"]) for _, x in found):
        raise NotAllowed("lời duyệt chưa có trên GitHub: push rồi gõ lại. Phiên mới chỉ tính từ lúc đó")
    if not any(ready(x) for _, x in found):
        return None
    if len(found) > 1:
        raise NotAllowed("GitHub có nhiều bản mà chưa bản nào thay bản nào: " + "; ".join(
            f"nhánh {branch} có {registry.card(x)}, {'đã' if x['approval'] else 'chưa'} duyệt" for branch, x in found) +
            ". Muốn chạy bản nào thì ở nhánh của bản đó đăng ký lại nó (miễn phí) rồi duyệt")
    [(branch, x)] = found
    if x["approval"].get("of") != registry.content_hash(x):
        raise NotAllowed("hồ sơ bị sửa sau khi duyệt: đăng ký và duyệt lại")
    return Job(_home(place, there, branch, idea, x), x)


def _home(place: lock.Place, there: Mapping[str, str], branch: str, idea: str, x: Mapping) -> str:
    """Commit trên GitHub có đúng hồ sơ đã duyệt, đúng code đã đo, và dòng trừ quỹ của ý: đầu nhánh `branch`; ở đó code đã đổi thì một commit từng
    ghi hồ sơ này, trên nhánh nào cũng được."""
    name, why = f"{registry.IDEAS}/{idea}.json", []
    tip, sha = runner._text(place, "rev-parse", there[branch], f"{there[branch]}:{name}").split()
    for commit in (tip, *(c for c, *_, blob in lock.history(place, [*there.values()], name) if blob == sha)):
        if other := _changed(place, commit, x):
            why.append(f"thư mục {', '.join(other)} ở commit {commit[:12]} khác bản đã đo ở sân tập: đăng ký và duyệt lại")
        elif not registry.has_row(place.root, commit, idea):
            why.append(f"{registry.LOG} ở commit {commit[:12]} chưa có dòng lần thử của ý (lệnh approve ghi nó vào đó): commit cả file ấy rồi push")
        elif twice := registry.doubled(place.root, commit):
            why.append(f"ở nhánh {branch}, {'; '.join(twice)}, rồi commit và push")
        else:
            return commit
    raise NotAllowed(why[0])


def _may_begin(place: lock.Place, idea: str, job: Job, locks: Mapping[str, Mapping], books: Mapping[str, ledger.Book]) -> None:
    """Ý bỏ qua phòng thi: dòng đầu của sổ là khoá của nó, nên phải qua hai phép thử mà `run` làm trước khi khoá. Lúc đăng ký và lúc duyệt đã hỏi rồi, nhưng
    một nhánh khác có thể vừa thi đúng luật đó dưới số khác, hoặc vừa dùng lượt cuối. Khoá mà chưa có chữ cũng tính: chữ có thể ra ngay sau đây."""
    if full := registry.no_room(place.root, idea):
        raise NotAllowed(f"{full[0]}. Chưa ghi gì. Hỏi người dùng giữ ý nào; ý nào không giữ thì gỡ hồ sơ và dòng lần thử của nó ở mọi nhánh, commit "
                         "rồi push")
    begun, told = ledger.taken(books)
    if twins := registry.twins(place.root, job.x["strategy"], job.commit, {**begun, **locks}, {**told, **locks}):
        raise NotAllowed(f"{job.x['strategy']} là cùng một luật với ý {', '.join(twins)} đã khoá để thi hoặc đã chạy thử; mỗi luật một lần. Chưa ghi gì. "
                         f"Đăng ký số {idea} cho ý khác thì không mất thêm lượt; chưa có ý khác thì xoá {registry.IDEAS}/{idea}.json ở mọi nhánh rồi "
                         "push")


def _changed(place: lock.Place, commit: str, x: Mapping) -> list[str]:
    """Thư mục nào ở `commit` khác bản đã đo ở sân tập."""
    return [d for d, sha in registry.trees(place.root, commit).items() if x["frozen"]["trees"].get(d) != sha]


def _must_be_measured(place: lock.Place, job: Job) -> None:
    if other := _changed(place, job.commit, job.x):
        raise lock.Tampered(f"thư mục {', '.join(other)} ở commit {job.commit[:12]} khác bản đã đo ở sân tập. Báo người dùng")


# ------------------------------------------------------------------- chơi ----

@contextmanager
def _tree(place: lock.Place, commit: str, cal: TradingCalendar) -> Iterator[tuple[Path, Path]]:
    """(bản chép đúng từng byte của `commit`, chỉ thay lịch nghỉ, chỗ để kết quả)."""
    with tempfile.TemporaryDirectory(prefix="chay-thu-", ignore_cleanup_errors=True) as tmp:
        tree = Path(tmp) / "cay"
        runner.export(place, commit, tree)
        (tree / HOLIDAYS).write_text("".join(f'"{d}": nghỉ\n' for d in sorted(cal.holidays)), encoding="utf-8")
        yield tree, Path(tmp) / "ra"


def _play(tree: Path, idea: str, start: str, data: Sequence[Bar], out: Path) -> dict:
    """Giao việc cho tiến trình chấm của bản đóng băng. α và các mốc nhìn cũng do bản đó trả lời."""
    task = {"idea": ledger.idea_of(idea), "start": start, "bars": [[b.symbol, b.start.isoformat(), b.open, b.high, b.low, b.close] for b in data]}
    out.mkdir()
    (f := out / "viec.json").write_text(json.dumps(task), encoding="utf-8")
    code, said = runner.child(tree, "forward", f, out, timeout=runner.SCORING_SECONDS)
    if code != 0:
        raise runner.Killed(f"chưa chơi xong: {said.strip() or f'tiến trình bị ngắt (mã {code})'}. Chưa ghi gì vào sổ; gõ lại đúng lệnh này")
    return json.loads(said.splitlines()[-1])


def _replay(place: lock.Place, idea: str, job: Job, rows: Rows, days: Sequence[Day], tree: Path, out: Path) -> Rows:
    """Cả cuốn sổ, chơi lại từ dòng đầu trên đúng các file của `days`; phần đã ghi phải ra y như cũ."""
    given = _read(place, [((s, d.day), sha) for d in days for s, sha in d.files.items()])
    if bad := [f"{s}/{d}" for (s, d), got in given.items() if got is None]:
        raise lock.Tampered(f"file nến {bad[0]} đã dùng trong sổ mà nay không đọc được")
    data = sorted((b for got in given.values() for b in got), key=lambda b: (b.start, b.symbol))
    got = _play(tree, idea, rows[0]["start"], data, out)
    mine = json.loads(json.dumps(_rows(rows[0]["start"], rows[0]["from"], rows[0].get("python"), job, days, got)))
    _same(rows, mine)
    return mine


def _rows(start: str, first: str, python: Optional[str], job: Job, days: Sequence[Day], got: Mapping) -> Rows:
    """Cả cuốn sổ, tính lại từ đầu; chỉ ngày bắt đầu (`start`, `first`) là lấy từ sổ, GitHub đã giữ hộ."""
    played, looks = {x["day"]: x for x in got["days"]}, {x["day"]: x for x in got["seen"]}
    seal = {"commit": job.commit}
    head = {"start": start, "from": first, **seal, "content": registry.content_hash(job.x), "alpha": got["alpha"], "looks": [*got["looks"]],
            "python": python}
    out = [head]
    for d in days:
        day = str(d.day)
        if day == got["fault"]:
            return [*out, {"closed": day, "word": BROKE, "contract": d.contract, "bars": d.files, **seal}]
        ready = not d.gone and day >= head["start"] and played[day]["ready"]
        row = {"day": day, "state": BEFORE if day < head["start"] else GONE if d.gone else PLAYED if ready else SHORT}
        row |= {k: played[day][k] for k in ("trades", "hash") if ready}
        out.append(row | {"contract": d.contract, "bars": d.files} | ({"why": d.why} if d.why else {}) | seal)
        if x := looks.get(day):
            word = YES if x["p"] is not None and x["p"] < got["alpha"] else NO if x["after"] == got["looks"][-1] else NOT_YET
            out.append({"look": x["after"], **{k: x[k] for k in ("day", "p", "net_adr", "trades")}, "word": word, **seal})
            if word != NOT_YET:
                return out
    return out


def _same(rows: Rows, mine: Rows) -> None:
    """`mine`, tính lại hôm nay, phải bắt đầu đúng như sổ. Mục mà dòng cũ chưa có thì thôi: máy chấm về sau có thể ghi thêm."""
    for i, was in enumerate(rows):
        now = mine[i] if i < len(mine) else {}
        if keys := [k for k in was if k not in now or was[k] != now[k]]:
            here = "" if rows[0].get("python") == runner.PYTHON else f" (sổ lập trên Python {rows[0].get('python')}, máy này {runner.PYTHON})"
            raise lock.Tampered(f"tính lại {where(was)} ra khác sổ ở {', '.join(keys)}{here}. Không ghi thêm gì. Báo người dùng: sổ bị sửa tay, hoặc "
                                "máy chấm không ra lại đúng kết quả cũ")


# ---------------------------------------------------------- một ý, một lần ----

def _name(idea: str, job: Job) -> str:
    return f"Ý {ledger.idea_of(idea)} “{job.x['title']}”" + ", lượt chạy thử thứ hai" * idea.endswith(ledger.AGAIN)


def _nothing_new(idea: str, job: Job, rows: Rows) -> str:
    return f"{_name(idea, job)}: {ledger.status(rows)}.{_see_again(idea, rows)}"


def _see_again(idea: str, rows: Rows) -> str:
    """Lệnh xem lại lần nhìn gần nhất đã nằm trong sổ: lần gõ trước có thể đã ghi xong mà chưa kịp in ra."""
    looks = [r["look"] for r in rows if "look" in r]
    return f" Xem lại lần nhìn sau {looks[-1]} phiên: python -m backtest.exam forward --report {idea}" if looks else ""


def _load_from(start: date, history: int, cal: TradingCalendar) -> date:
    """Nạp nến từ phiên nào để ý đủ lịch sử ngay phiên đầu, nếu các ngày đó được đọc."""
    first = start
    for _ in range(max(history, RULES.adr_days) + EXTRA):
        if not fence.allowed(before := cal.previous_trading_day(first), "forward"):
            break
        first = before
    return first


def _begin(week: Week, idea: str, job: Job, after: date = date.min) -> Rows:
    """Dòng đầu: đếm từ phiên giao dịch đầu tiên mà chưa ai thấy giá, và phải sau ngày `after`. Ngày này lên GitHub rồi thì không sửa được nữa, nên ngờ đồng hồ
    của máy sai là dừng."""
    cal, newest = week.cal, max((d for _, d in week.files.first), default=week.today)
    start = free = cal.next_trading_day(max(week.today, newest))
    if (week.today - newest).days > LATE:
        raise NotAllowed(f"kho nến mới lưu tới {vn(newest)} mà theo đồng hồ của máy này hôm nay đã là {vn(week.today)}: ngày giờ của máy sai, hoặc nhiều tuần rồi "
                         "chưa lưu nến (docs/ssi_archive.md). Chưa ghi gì. Sửa chỗ sai rồi gõ lại")
    if start <= after:
        raise NotAllowed(f"theo đồng hồ của máy này thì chỉ đếm được từ phiên {vn(start)}, không sau ngày chiến lược bị khoá ({vn(after)}): ngày giờ của máy đang sai, "
                         f"hoặc đã sai lúc khoá. Chưa ghi gì. Sửa ngày giờ rồi gõ lại; ngày giờ đang đúng thì đợi qua ngày {vn(after)} rồi gõ lại")
    while not fence.allowed(free, "forward"):
        free = cal.next_trading_day(free)
    if free != start:                                              # ghi ngày bắt đầu rồi thì không dời lại được nữa, tức là máy đã quyết thay
        raise NotAllowed(f"các phiên tới {vn(free - timedelta(1))} đang để dành cho #12, P1 và kiểm toán chi phí, và chưa ai quyết ý đã qua vòng trước có được "
                         f"chạy thử trên đó không: hỏi người dùng (docs/chay_thu.md). Chưa ghi gì. Người dùng không cho, hoặc chưa trả lời, thì cứ để vậy: "
                         f"lần chạy đầu tiên từ tối {vn(free - timedelta(1))} sẽ tự bắt đầu")
    if not cal.known(start.year):
        raise NotAllowed(_unknown(start.year))
    # đã thi thì tag của khoá giữ code; lượt thứ hai thì sổ của lượt đầu đã giữ
    keep = ledger.snapshot(week.place, idea, job.commit) if registry.skips_exam(job.x) and idea == ledger.idea_of(idea) else ""
    job = replace(job, commit=keep or job.commit)
    with _tree(week.place, job.commit, cal) as (tree, out):
        got = _play(tree, idea, str(start), [], out)               # chưa đưa nến nào: chỉ hỏi ý cần bao nhiêu phiên lịch sử, và luật của bản khoá
    rows = _rows(str(start), str(_load_from(start, got["history"], cal)), runner.PYTHON, job, [], got)
    ledger.append(week.place, idea, [], rows, keep)
    week.say(f"{_name(idea, job)}: đếm từ phiên {vn(start)}. Đã ghi lên GitHub.")
    return rows


def _more(week: Week, idea: str, job: Job, rows: Rows) -> None:
    """Thêm các phiên vừa lưu."""
    place, name, files, cal = week.place, _name(idea, job), week.files, _calendar(week.cal, rows)
    first, old = date.fromisoformat(rows[0]["from"]), {date.fromisoformat(r["day"]): r for r in rows if "state" in r}
    newest = max((d for _, d in files.first), default=date.min)
    if newest < date.fromisoformat(rows[0]["start"]):
        return week.say(f"{name}: chưa có phiên mới nào, đếm từ {vn(rows[0]['start'])}.")
    todo = _sessions(first, newest, cal)
    if off := sorted({d for _, d in files.now if max(old, default=first) <= d <= newest} - {*todo}):
        raise NotAllowed(f"kho có nến ngày {vn(off[0])} mà theo {HOLIDAYS} hôm đó không có phiên. Lịch sai thì sửa lịch; file đặt sai ngày thì xoá nó khỏi nhánh "
                         f"{ARCHIVE}. Commit, push rồi gõ lại")
    if not (new := [d for d in todo if d not in old]):
        return week.say(_nothing_new(idea, job, rows))
    try:
        fence.check(new, "forward", "kho nến SSI")
    except fence.SealedDates:
        raise NotAllowed(f"sổ đếm từ {vn(rows[0]['start'])}, mà ở nhánh đang đứng các phiên đó vẫn đang để dành. Người dùng đã cho dùng chúng thì gộp nhánh có chỗ "
                         "sửa backtest/fence.py về đây rồi gõ lại; chưa cho thì báo người dùng") from None
    with _tree(place, job.commit, cal) as (tree, out):
        settings, was = load_settings(tree / "config" / "settings.yaml"), [_old_day(r, files) for r in old.values()]
        _check_contracts(was, cal, settings.require("contract.roll_days_before_expiry"))
        mine = _replay(place, idea, job, rows, [*was, *_new_days(week, new, cal, settings)], tree, out)
        pages = _keep(week, idea, mine[len(rows):], out)           # ghi được báo cáo rồi mới ghi sổ
    ledger.append(place, idea, rows, mine[len(rows):])
    week.say(f"{name}: {ledger.status(mine)}. Đã ghi lên GitHub.{_see_again(idea, rows)}")
    for x in mine[len(rows):]:
        if x.get("why"):
            week.say(f"  Phiên {vn(x['day'])}: {x['why']}.")
        if "look" in x:
            week.say(_look_line(x, mine[0]["alpha"], pages[x["look"]]))
        if "closed" in x:
            week.say(f"  Code của ý báo lỗi ở phiên {vn(x['closed'])}: {BROKE}. Sửa code là một ý mới, phải đăng ký bằng số chưa dùng.")
    _tell_the_user(week, idea, job, mine)


def _tell_the_user(week: Week, idea: str, job: Job, rows: Rows) -> None:
    """Lượt thứ hai đã XÁC NHẬN thì phiên AI thứ Bảy nhắn lại câu này. Lệnh xem lại cũng in nó: lần gõ ghi sổ có thể đã bị ngắt trước khi in ra."""
    if idea != ledger.idea_of(idea) and ledger.progress(rows)["word"] == YES:
        week.say("  Người dùng mở lại được chiến lược: trên máy chạy bot, tắt bot rồi gõ "
                 rf".venv\Scripts\python.exe scripts\strategy_switch.py reopen {job.x['strategy']}")


def _again(week: Week, idea: str, job: Job, rows: Rows) -> None:
    """Làm lại báo cáo của các lần nhìn đã có trong sổ. Không chơi thêm phiên nào, không ghi gì vào sổ."""
    if not (looks := [r for r in rows if "look" in r]):
        raise NotAllowed("chưa tới lần nhìn nào nên chưa có báo cáo")
    cal = _calendar(week.cal, rows)
    with _tree(week.place, job.commit, cal) as (tree, out):
        days = [_old_day(r, week.files) for r in rows if "state" in r or "closed" in r]
        _check_contracts(days, cal, load_settings(tree / "config" / "settings.yaml").require("contract.roll_days_before_expiry"))
        _replay(week.place, idea, job, rows, days, tree, out)
        pages = _keep(week, idea, rows, out)
    week.say(f"{_name(idea, job)}: {ledger.status(rows)}.")
    for x in looks:
        week.say(_look_line(x, rows[0]["alpha"], pages[x["look"]]))
    _tell_the_user(week, idea, job, rows)


def _keep(week: Week, idea: str, rows: Rows, out: Path) -> dict[int, Path]:
    """Chép báo cáo của các lần nhìn trong `rows` ra chỗ người dùng mở."""
    pages = {x["look"]: Path(week.reports) / f"{idea}-{x['look']}.html" for x in rows if "look" in x}
    try:
        for n, page in pages.items():
            page.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(out / f"{n}.html", page)
    except OSError as e:
        raise NotAllowed(f"chưa ghi được báo cáo {page} ({e.strerror}): đóng file đó hoặc dọn chỗ rồi gõ lại") from None
    return pages


def _look_line(x: Mapping, alpha: float, page: Path) -> str:
    number = lambda v, form: format(v, form).replace(".", ",")
    p = "không tính được vì chưa đủ ba ngày có lệnh" if x["p"] is None else number(x["p"], ".4g")
    return (f"  Lần nhìn sau {x['look']} phiên (tới {vn(x['day'])}): {x['trades']} lệnh, lãi ròng {number(x['net_adr'], '+.2f')} lần ADR10, p = {p} (cần dưới "
            f"{number(alpha, '.3g')}): {x['word']}. Báo cáo cho người dùng: {page}")


def _github(place: lock.Place, now: datetime, reports: Path, gone: Iterable[date], say: Callable[[str], None]):
    """(lần gõ lệnh này, nhánh, khoá, chữ, sổ), sau khi tải GitHub về và chắc khoá còn nguyên."""
    there = runner.branches(place)
    registry.clean(place.root, but=(registry.YARD_LOG,))
    if bad := lock.audit(place):
        raise lock.Tampered("; ".join(bad))
    cal = TradingCalendar.from_dates(load_holidays(place.root / HOLIDAYS))
    week = Week(place, _files(place, there[ARCHIVE]), cal, now.date(), reports, frozenset(gone), say)
    return week, there, lock.locked(place), lock.results(place), ledger.books(place, there)


def second(place: lock.Place, now: datetime, spec: str, locked_at: datetime, say: Callable[[str], None] = print) -> tuple[str, Rows]:
    """Lượt chạy thử thứ hai, điều kiện để mở lại chiến lược `spec` mà bot đã khoá lúc `locked_at` (scripts/strategy_switch.py): (số của ý, sổ của lượt đó).
    Chưa có sổ thì ghi dòng đầu ngay, đúng code và luật của lượt đầu; từ đó `run` ghi tiếp mỗi tuần. Mỗi ý một lần."""
    week, there, locks, words, books = _github(place, now, Path(), (), say)
    first = {i: b.rows for i, b in books.items() if b.rows and i == ledger.idea_of(i)}
    mine = {i: rows for i, rows in first.items() if registry.as_locked(place.root, i, rows[0])["strategy"] == spec}
    if not mine:
        raise NotAllowed(f"{spec} không có sổ chạy thử nào, mà chỉ ý đã được {YES} mới mở lại được. Muốn dùng tiếp nó thì đăng ký như một ý mới, "
                         "trong file mang tên khác (docs/phong_thi.md)")
    if not (done := [i for i, rows in mine.items() if ledger.progress(rows)["word"] == YES]):
        raise NotAllowed(f"chỉ ý đã được {YES} mới mở lại được. " + ". ".join(f"Ý {i} chưa được: {ledger.status(rows)}" for i, rows in mine.items()))
    here, differ = registry.sources(place.root, spec), {}
    for i in done:
        was = registry.sources(place.root, spec, mine[i][0]["commit"])
        differ[i] = sorted(f for f in here if here[f] != was.get(f))      # thêm hay bớt một file phụ thì dòng import cũng đổi, nên file gọi nó đã khác
    if not (same := [i for i in done if not differ[i]]):
        raise NotAllowed(f"{', '.join(differ[done[-1]])} ở đây khác bản đã được {YES} (ý {done[-1]}), nên chạy thử lại bản cũ không nói gì về bản bot đang "
                         "chạy. Trả code về bản cũ rồi gõ lại, hoặc đăng ký bản mới như một ý mới, trong file mang tên khác")
    idea, again = same[-1], same[-1] + ledger.AGAIN
    for book in (books[idea], books.get(again, ledger.Book([]))):
        if book.trouble:
            raise lock.Tampered(book.trouble)
    if again not in books:
        books[again] = ledger.Book(_begin(week, again, _job(place, there, idea, mine[idea], locks, words), locked_at.date()))
        runner.archive_only_grows(place)
    rows = books[again].rows
    if date.fromisoformat(rows[0]["start"]) <= locked_at.date():
        raise NotAllowed(f"lượt chạy thử thứ hai của ý {idea} bắt đầu từ {vn(rows[0]['start'])}, trước lúc chiến lược bị khoá ({locked_at:%d/%m/%Y}), nên "
                         "không nói gì về những phiên sau đó. Mỗi ý chỉ được chạy thử lại một lần: không mở lại được nữa")
    return idea, rows


def run(place: lock.Place, now: datetime, reports: Path, gone: Iterable[date] = (), again: str = "", say: Callable[[str], None] = print) -> int:
    """Mỗi ý ở bước chạy thử: thêm các phiên vừa lưu; hoặc chỉ làm lại báo cáo của ý `again`. Ý này trục trặc thì các ý khác vẫn chạy.
    Mã thoát 1 = còn việc phải làm."""
    week, there, locks, words, books = _github(place, now, reports, gone, say)
    ideas, busy, trouble = [again] if again else sorted({*books, *locks, *runner.registered(place, there)}), False, 0
    for idea in ideas:
        book = books.get(idea, ledger.Book([]))
        try:
            if again and not book.rows:
                raise NotAllowed("chưa có sổ chạy thử")
            if book.trouble:
                raise lock.Tampered(book.trouble)
            if not (job := _job(place, there, ledger.idea_of(idea), book.rows, locks, words)):
                continue
            busy = True
            _must_be_measured(place, job)
            if again:
                _again(week, idea, job, book.rows)
            elif not book.rows:
                if registry.skips_exam(job.x):
                    _may_begin(place, idea, job, locks, books)
                books[idea] = replace(book, rows=_begin(week, idea, job))
            elif ledger.progress(book.rows)["word"]:
                say(_nothing_new(idea, job, book.rows))
            else:
                _more(week, idea, job, book.rows)
        except _TROUBLE as e:
            print(f"Ý {idea}: {e.args[0]}", file=sys.stderr)
            trouble = 1
    runner.archive_only_grows(place)                               # các dòng vừa ghi cũng phải còn đó ở lần gõ sau
    if not busy and not trouble:
        say("Chưa có ý nào ở bước chạy thử.")
    if busy and not again:
        newest, due = max((d for _, d in week.files.first), default=date.min), week.cal.previous_trading_day(now.date())
        if newest < due:
            say(f"Kho nến mới lưu tới {vn(newest)}; các phiên tới {vn(due)} chưa lưu (docs/ssi_archive.md).")
    return trouble
