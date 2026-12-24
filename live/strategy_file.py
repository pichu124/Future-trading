"""File ghi tổng lãi nhiều ngày của từng chiến lược: `<state_dir>/strategies/<chiến lược>.json` (CLAUDE.md mục 5, trần sụt giảm).

Trong file có hai tổng riêng cho chạy giấy và chạy thật, một khoá CHUNG cho cả hai, và lần mở lại duy nhất được phép. Người dùng bật từng chiến lược một lần bằng
`python scripts/strategy_switch.py on`. Bot chỉ đọc và ghi tiếp, không bao giờ tự tạo: file bị mất trông giống hệt chưa bật, tự tạo là xoá ngầm trần sụt giảm.

File không đọc được thì bot để nguyên và không mở lệnh mới. Mỗi lần ghi, bot chép nguyên nội dung vào log ngày (sự kiện `strategy_total`), nên mất file thì `on`
lấy lại được số cũ và khoá cũ từ log.
"""
from __future__ import annotations

import copy
import json
import logging
import math
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Sequence

from core.models import StrategyTotal
from monitoring.logger import iter_files, log_event, read_events
from utils.atomic_io import write_json_atomic
from utils.text import vn

log = logging.getLogger(__name__)
log.addHandler(logging.NullHandler())

MODES = {"paper": "chạy giấy", "live": "chạy thật"}
EVENT = "strategy_total"
LOG_PREFIX = "strategy"                                # log của lệnh người dùng gõ; log của bot (`bot_…`) chỉ có việc bot làm
_SPEC = re.compile(r"[A-Za-z_][\w.]*:[A-Za-z_]\w*")


class NotNow(Exception):
    """Vì sao chưa bật hoặc chưa mở lại được; nội dung là câu nói với người dùng."""


@dataclass(frozen=True)
class Held:
    """Một vị thế chưa đóng lúc ghi file: bot chết rồi chạy lại thì còn biết mà tính nốt."""
    broker: str
    symbol: str
    qty: int
    price: float
    stop: Optional[float]


def _number(x: Any) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError(f"{x!r} không phải con số")
    return float(x)


def _when(x: Any) -> datetime:
    return datetime.fromisoformat(x)


def _held(x: Any) -> Held:
    h = Held(str(x["broker"]), str(x["symbol"]), x["qty"], _number(x["price"]), None if x["stop"] is None else _number(x["stop"]))
    if isinstance(h.qty, bool) or not isinstance(h.qty, int) or h.qty == 0:
        raise ValueError(f"số lượng {h.qty!r}")
    return h


def _checked(doc: Any, spec: str) -> dict:
    """Trả lại nguyên `doc` nếu dùng được; không thì ném lỗi."""
    if doc["strategy"] != spec:
        raise ValueError(f"file của chiến lược khác ({doc['strategy']})")
    for mode in MODES:
        if (count := doc[mode]) is None:
            continue
        _when(count["since"])
        if _number(count["peak"]) < max(0.0, _number(count["net"])):
            raise ValueError("mức cao nhất thấp hơn tổng")
        if not isinstance(count["held"], list):
            raise ValueError("danh sách vị thế")
        for h in count["held"]:
            _held(h)
    if (lock := doc["lock"]) is not None:
        _when(lock["at"])
        if lock["mode"] not in MODES or not lock["why"]:
            raise ValueError("phần khoá")
    if (again := doc["reopened"]) is not None:
        _when(again["at"])
        again["idea"]
    if not isinstance(doc["past"], list):
        raise ValueError("phần lịch sử")
    return doc


class StrategyFile:
    """Tổng lãi của một chiến lược ở một chế độ. `load` trước, rồi mới `save`."""

    def __init__(self, state_dir: Path | str, spec: str, mode: str):
        if mode not in MODES:
            raise ValueError(f"chế độ {mode!r}: chỉ có {' và '.join(MODES)}")
        if not _SPEC.fullmatch(spec):
            raise ValueError(f"tên chiến lược {spec!r}: phải có dạng module:Class")
        self.spec, self.mode = spec, mode
        self.path = Path(state_dir) / "strategies" / f"{spec.replace(':', '-')}.json"          # Windows không cho dấu hai chấm trong tên file
        self._doc: Optional[dict] = None               # nội dung đọc hoặc ghi được lần cuối; None = chưa đọc được, cấm ghi
        self._logged: Optional[dict] = None

    # ------------------------------------------------------------------ bot dùng ----

    @property
    def loaded(self) -> bool:
        """Đã đọc được file, nên được ghi tiếp."""
        return self._doc is not None

    def load(self) -> tuple[StrategyTotal, tuple[Held, ...]]:
        """Không bao giờ ném lỗi: không đọc được thì `unusable` nói vì sao."""
        self._doc = None
        try:
            doc = self._read()
        except NotNow as exc:
            return StrategyTotal(unusable=str(exc)), ()
        lock = doc["lock"] or {"why": "", "at": None}
        total = StrategyTotal(locked=lock["why"], locked_at=lock["at"] and _when(lock["at"]))
        if (mine := doc[self.mode]) is None:
            total.unusable = f"chiến lược chưa bật cho chế độ {self.mode}"
            return total, ()
        self._doc = doc
        total.net, total.peak = float(mine["net"]), float(mine["peak"])
        return total, tuple(_held(h) for h in mine["held"])

    def save(self, total: StrategyTotal, held: Sequence[Held]) -> None:
        """Ghi phần của chế độ này; phần của chế độ kia và khoá đã có trên file thì giữ. Không đổi gì thì không ghi. Ghi trượt thì ném lỗi."""
        if self._doc is None:
            raise RuntimeError(f"chưa đọc được {self.path.name} thì không được ghi đè")
        try:
            now = self._read()
        except NotNow:
            now = None                                 # file vừa mất hoặc hỏng trong lúc bot chạy: bản trong bộ nhớ là bản đúng
        doc = copy.deepcopy(now or self._doc)
        doc[self.mode] = {"since": (doc[self.mode] or self._doc[self.mode])["since"], "net": total.net, "peak": total.peak, "held": [asdict(h) for h in held]}
        if total.locked and doc["lock"] is None:
            doc["lock"] = {"at": total.locked_at.isoformat(), "mode": self.mode, "why": total.locked}
        if doc != now:
            self._write(doc)
        self._doc = doc

    def command(self, verb: str) -> str:
        """Lệnh người dùng gõ trên máy chạy bot (Windows), trong thư mục của bot."""
        return rf".venv\Scripts\python.exe scripts\strategy_switch.py {verb} {self.spec}" + (" --live" if verb == "on" and self.mode == "live" else "")

    def line(self, total: StrategyTotal, ceiling: float) -> str:
        """Một câu cho người đọc: tổng, mức cao nhất, còn cách trần bao xa."""
        if self._doc is None:
            return f"Tổng lãi nhiều ngày: chưa biết ({total.unusable})."
        text = f"Tổng lãi từ {_when(self._doc[self.mode]['since']):%d/%m/%Y} ({MODES[self.mode]}): {vn(total.net, sign=True)} điểm, cao nhất {vn(total.peak, sign=True)}."
        if total.locked:
            return f"{text} ĐANG KHOÁ."
        if total.unusable:
            return f"{text} Không mở lệnh mới: {total.unusable}."
        if total.peak > total.net:
            return f"{text} Đang tụt {vn(total.peak - total.net)} điểm, tới {vn(ceiling)} thì khoá."
        return f"{text} Tụt tới {vn(ceiling)} điểm so với mức cao nhất thì khoá."

    # ------------------------------------------------------------------ người dùng gõ lệnh ----

    def switch_on(self, now: datetime, logs: Optional[Path]) -> str:
        """Bật cho chế độ này, đếm từ 0. File mất hoặc hỏng thì lấy lại số cũ từ log trước. Đang khoá thì từ chối."""
        said = []
        try:
            doc = self._read()
        except NotNow as exc:
            aside = self._set_aside(now)
            doc = self._from_logs(logs)
            if aside:
                said.append(f"{exc}. Đã cất file đó sang tên {aside}.")
            if doc is not None:
                self._write(doc)
                count = doc[self.mode]
                said.append("Đã lấy lại số cũ từ log của bot" + (f": tổng {vn(count['net'], sign=True)} điểm, cao nhất {vn(count['peak'], sign=True)}." if count else "."))
            else:
                doc = {"strategy": self.spec, "paper": None, "live": None, "lock": None, "reopened": None, "past": []}
                said.append("Trong log của bot không tìm thấy số cũ nào của chiến lược này." if aside else
                            f"Nếu trước đây chiến lược này chạy ở máy khác thì chép file {self.path.name} của máy đó đè lên file ở đây, để không mất số cũ.")
        if doc["lock"]:
            raise NotNow(" ".join([*said, self._locked(doc)]))
        if doc[self.mode]:
            return " ".join([*said, f"Chiến lược đã bật từ {_when(doc[self.mode]['since']):%H:%M %d/%m/%Y} ({MODES[self.mode]}), đếm tiếp."])
        doc[self.mode] = self._fresh(now)
        self._write(doc)
        return " ".join([f"Đã bật ({MODES[self.mode]}), tổng lãi bắt đầu từ 0.", *said])

    def may_reopen(self) -> datetime:
        """Bị khoá lúc nào, nếu còn được mở lại; không thì ném `NotNow`."""
        try:
            doc = self._read()
        except NotNow as exc:
            raise NotNow(f"{exc}. Lấy lại số cũ và khoá cũ từ log trước đã:\n{self.command('on')}") from None
        if not doc["lock"]:
            raise NotNow("Chiến lược này không bị khoá.")
        if doc["reopened"]:
            raise NotNow(f"Mỗi ý chỉ được mở lại một lần, và chiến lược này đã mở lại ngày {_when(doc['reopened']['at']):%d/%m/%Y}.")
        return _when(doc["lock"]["at"])

    def reopen(self, idea: str, now: datetime) -> None:
        """Bỏ khoá và đếm lại từ 0 ở cả hai chế độ; số cũ cất trong file. Người gọi phải tự kiểm là lượt chạy thử mới đã xong."""
        self.may_reopen()
        doc = self._read()
        doc["past"].append({**{mode: doc[mode] for mode in MODES}, "lock": doc["lock"]})
        doc.update({mode: self._fresh(now) for mode in MODES if doc[mode]}, lock=None, reopened={"at": now.isoformat(), "idea": idea})
        self._write(doc)

    # ------------------------------------------------------------------ trong nhà ----

    @staticmethod
    def _fresh(now: datetime) -> dict:
        return {"since": now.isoformat(), "net": 0.0, "peak": 0.0, "held": []}

    def _locked(self, doc: dict) -> str:
        return f"Chiến lược đang bị khoá từ {_when(doc['lock']['at']):%H:%M %d/%m/%Y}: {doc['lock']['why']}"

    def _read(self) -> dict:
        try:
            return _checked(json.loads(self.path.read_text(encoding="utf-8")), self.spec)
        except FileNotFoundError:
            raise NotNow(f"không thấy file {self.path.name}") from None
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise NotNow(f"file {self.path.name} hỏng hoặc không đọc được ({type(exc).__name__}: {exc})") from exc

    def _write(self, doc: dict) -> None:
        if doc != self._logged:                        # vào log trước: ghi file có trượt thì số vẫn còn một bản
            log_event(log, EVENT, strategy=self.spec, data=doc)
            self._logged = copy.deepcopy(doc)
        write_json_atomic(doc, self.path)

    def _set_aside(self, now: datetime) -> str:
        """Đổi tên file hỏng, không bao giờ xoá. Trả về tên mới, hoặc "" khi không có file nào."""
        if not self.path.exists():
            return ""
        aside = self.path.with_name(f"{self.path.stem}.hong-{now:%Y%m%d-%H%M%S}")
        self.path.rename(aside)
        return aside.name

    def _from_logs(self, logs: Optional[Path]) -> Optional[dict]:
        """Bản ghi mới nhất còn dùng được của chiến lược này, trong log của bot và log của lệnh người dùng gõ."""
        newest = []
        for prefix in ("bot", LOG_PREFIX) if logs is not None else ():
            for path in reversed(list(iter_files(logs, prefix))):
                if found := [x for x in map(self._record, read_events(path, EVENT)) if x]:
                    newest.append(found[-1])
                    break
        return max(newest, key=lambda x: x[0])[1] if newest else None

    def _record(self, row: dict) -> Optional[tuple[datetime, dict]]:
        try:
            return (_when(row["ts"]), _checked(row["data"], self.spec)) if row["strategy"] == self.spec else None
        except (ValueError, KeyError, TypeError):
            return None
