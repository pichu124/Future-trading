"""Kiểm dữ liệu bị nguồn SỬA NGƯỢC (as-of audit) trên kho lưu trữ `claude/ssi-bar-archive` — CHỈ MÔ TẢ.

Vì sao (12/12/2026, bài học arXiv 2612.08019 §5.2): bảng lịch sử tải lại có thể đã bị nguồn ghi đè; backtest/kiểm định
dùng bản tải SAU có thể khác cái bot THẤY lúc đó. Kho lưu snapshot nguyên văn theo ngày lấy ⇒ so cùng một dòng (cùng mã,
cùng ngày giao dịch) giữa các snapshot liên tiếp. Đã gặp: SSI sửa nến 1 phút VN30F2612 ngày 04/12/2026 (open 20 nến,
close 40 nến, lệch 0,1–0,3 điểm) — chỉ thấy qua lịch sử git của file parquet.

Nguồn đọc:
- `ssi_daily/D/*.json`  : `data.stocks`, khoá (mã, ngày); trùng ⇒ giữ dòng `close_raw` ≠ "0" (mã tên cũ luôn "0").
- `dnse_prop/D/*.json`  : `data.x` + `data.data[].label/y`, khoá (tên file, ngày); chuỗi "lũy kế" được khử luỹ kế
  (cửa sổ 20 phiên trượt ⇒ số luỹ kế đổi dù số ngày không đổi).
- `market_daily/D/`     : `index_*` (`data.indices`), `fx_*` (`data.rates`), `foreign_*_finhay` (`data[]`, trường lồng
  nhau làm phẳng `a.b.c`); bỏ `contracts_*`, `news_*`.
- `--git`               : mọi phiên bản trong git của `ssi/**/*.parquet`, khoá `start`.

Dòng có ngày giao dịch ≥ ngày lấy của snapshot cũ ("cùng ngày") được tách riêng: số trong phiên/ngay sau phiên còn có
thể được nguồn hoàn thiện, không phải sửa ngược thật.

    python scripts/audit_revisions.py --archive ../ssi-archive [--git] [--json out.json]
"""
from __future__ import annotations

import argparse
import io
import json
import math
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

SOURCES = ("ssi_daily", "dnse_prop", "market_daily")
REL_TOL = 1e-9
MAX_EXAMPLES = 20
PARQUET_FIELDS = ("open", "high", "low", "close", "volume")


# ------------------------------------------------------------------ tiện ích ----
def _iso(d: str) -> str:
    """'11/12/2026' | '2026-12-11' | '2026-12-11T00:00:00Z' → '2026-12-11'."""
    d = str(d).strip()
    if "/" in d:
        return datetime.strptime(d, "%d/%m/%Y").date().isoformat()
    return d[:10]


def _num(v: Any) -> Optional[float]:
    if isinstance(v, bool) or v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _flatten(obj: Any, prefix: str = "") -> dict:
    if isinstance(obj, dict):
        out: dict = {}
        for k, v in obj.items():
            out.update(_flatten(v, f"{prefix}{k}."))
        return out
    return {prefix[:-1]: obj}


def _load(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _asof(payload: Any) -> str:
    meta = payload.get("meta") if isinstance(payload, dict) else None
    return str(meta.get("asOfUtc") or "") if isinstance(meta, dict) else ""


# ------------------------------------------------------------------ đọc từng khuôn ----
def read_ssi_daily(path: Path) -> dict:
    payload = _load(path)
    stocks = ((payload or {}).get("data") or {}).get("stocks") or []
    out: dict = {}
    for r in stocks:
        if not isinstance(r, dict) or not r.get("symbol") or not r.get("trading_date"):
            continue
        key = (r["symbol"], _iso(r["trading_date"]))
        if key not in out or (str(out[key].get("close_raw")) == "0" and str(r.get("close_raw")) != "0"):
            out[key] = r
    return {k: {f: v for f, v in r.items() if f not in ("symbol", "trading_date")} for k, r in out.items()}


def read_dnse_prop(path: Path) -> dict:
    payload = _load(path)
    data = (payload or {}).get("data") or {}
    xs = [_iso(x) for x in data.get("x") or []]
    out: dict = {}
    for series in data.get("data") or []:
        label, ys = series.get("label"), list(series.get("y") or [])
        if label is None:
            continue
        if "lũy kế" in label.lower():
            ys = [y if i == 0 or y is None or ys[i - 1] is None else y - ys[i - 1] for i, y in enumerate(ys)]
        for x, y in zip(xs, ys):
            out.setdefault((Path(path).stem, x), {})[label] = y
    return out


def read_market_daily(path: Path) -> dict:
    path = Path(path)
    stem = path.stem
    if stem.startswith(("news_", "contracts_")):
        return {}
    payload = _load(path)
    tag = "_".join(stem.split("_")[:2])
    out: dict = {}
    if stem.startswith("index_"):
        for r in ((payload or {}).get("data") or {}).get("indices") or []:
            out[(tag, r["symbol"], _iso(r["trading_date"]))] = {k: v for k, v in r.items()
                                                                if k not in ("symbol", "trading_date")}
    elif stem.startswith("fx_"):
        for r in ((payload or {}).get("data") or {}).get("rates") or []:
            out[(tag, r["currency_name"], _iso(r["trading_date"]))] = {
                k: v for k, v in r.items() if k not in ("currency_name", "trading_date")}
    elif stem.startswith("foreign_") and stem.endswith("_finhay"):
        for r in (payload or {}).get("data") or []:
            body = {k: v for k, v in r.items() if k != "date"}
            out[(stem, payload.get("index"), _iso(r["date"]))] = _flatten(body)
    return out


READERS: dict[str, Callable[[Path], dict]] = {"ssi_daily": read_ssi_daily, "dnse_prop": read_dnse_prop,
                                              "market_daily": read_market_daily}


# ------------------------------------------------------------------ so sánh ----
def diff_rows(old: dict, new: dict) -> dict:
    """{trường: (cũ, mới, |chênh| hoặc None)} cho trường khác nhau; số so theo giá trị ('5' == '5.0')."""
    out: dict = {}
    for f in sorted(set(old) | set(new)):
        a, b = old.get(f), new.get(f)
        if f not in old or f not in new:
            out[f] = (a, b, None)
            continue
        na, nb = _num(a), _num(b)
        if na is not None and nb is not None:
            if not math.isclose(na, nb, rel_tol=REL_TOL, abs_tol=1e-12):
                out[f] = (a, b, abs(nb - na))
        elif a != b:
            out[f] = (a, b, None)
    return out


def _snapshots(source_dir: Path, reader: Callable[[Path], dict]) -> list[tuple[tuple, str, dict]]:
    """[(thứ tự (ngày lấy, asOf, tên file), ngày lấy, dòng)] — mỗi file là một snapshot."""
    snaps = []
    if not source_dir.is_dir():
        return snaps
    for day in sorted(p for p in source_dir.iterdir() if p.is_dir()):
        for f in sorted(day.glob("*.json")):
            try:
                rows = reader(f)
                asof = _asof(_load(f))
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                print(f"bỏ {f}: {exc}", file=sys.stderr)
                continue
            if rows:
                snaps.append(((day.name, asof, f.name), day.name, rows))
    snaps.sort(key=lambda s: s[0])
    return snaps


def audit_source(source_dir: Path, reader: Callable[[Path], dict]) -> dict:
    snaps = _snapshots(source_dir, reader)
    last: dict = {}                                     # khoá → (ngày lấy, dòng) lần gần nhất thấy
    rep = {"n_snapshots": len(snaps), "n_compared": 0, "n_revised": 0, "n_revised_same_day": 0,
           "fields": {}, "max_abs": {}, "revisions": [], "revisions_same_day": []}
    for _, fetched, rows in snaps:
        for key, row in rows.items():
            prev = last.get(key)
            last[key] = (fetched, row)
            if prev is None:
                continue
            rep["n_compared"] += 1
            d = diff_rows(prev[1], row)
            if not d:
                continue
            same_day = key[-1] >= prev[0]
            item = {"key": key, "old_fetched": prev[0], "new_fetched": fetched, "fields": d}
            if same_day:
                rep["n_revised_same_day"] += 1
                if len(rep["revisions_same_day"]) < MAX_EXAMPLES:
                    rep["revisions_same_day"].append(item)
                continue
            rep["n_revised"] += 1
            if len(rep["revisions"]) < MAX_EXAMPLES:
                rep["revisions"].append(item)
            for f, (_, _, diff) in d.items():
                rep["fields"][f] = rep["fields"].get(f, 0) + 1
                if diff is not None:
                    rep["max_abs"][f] = max(rep["max_abs"].get(f, 0.0), diff)
    return rep


def audit_archive(root: Path) -> dict:
    root = Path(root)
    return {s: audit_source(root / s, READERS[s]) for s in SOURCES}


# ------------------------------------------------------------------ phiên bản trong git ----
def _git(repo: Path, *args: str, text: bool = True):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=text).stdout


def _compare_frames(old, new) -> dict:
    o, n = old.set_index("start"), new.set_index("start")
    common = o.index.intersection(n.index)
    fields, max_abs, changed = {}, {}, set()
    for f in PARQUET_FIELDS:
        if f not in o.columns or f not in n.columns:
            continue
        a, b = o.loc[common, f].astype(float), n.loc[common, f].astype(float)
        diff = (b - a).abs()
        mask = diff > 1e-9
        if mask.any():
            fields[f] = int(mask.sum())
            max_abs[f] = float(diff[mask].max())
            changed.update(common[mask.to_numpy()])
    return {"n_rows": (len(o), len(n)), "n_changed_rows": len(changed), "fields": fields, "max_abs": max_abs,
            "only_old": int(len(o.index.difference(n.index))), "only_new": int(len(n.index.difference(o.index)))}


def git_parquet_revisions(repo: Path, pathspec: str = "ssi") -> list[dict]:
    """So từng cặp phiên bản liên tiếp của mỗi file parquet dưới `pathspec` trong lịch sử git (khoá `start`)."""
    import pandas as pd

    repo = Path(repo)
    files = [p for p in _git(repo, "ls-files", "--", pathspec).splitlines() if p.endswith(".parquet")]
    out = []
    for path in files:
        shas = _git(repo, "log", "--diff-filter=AMT", "--format=%H", "--", path).split()[::-1]      # cũ → mới; bỏ commit xoá file
        if len(shas) < 2:
            continue
        frames = [pd.read_parquet(io.BytesIO(_git(repo, "show", f"{s}:{path}", text=False))) for s in shas]
        for (s0, f0), (s1, f1) in zip(zip(shas, frames), list(zip(shas, frames))[1:]):
            r = _compare_frames(f0, f1)
            if r["n_changed_rows"] or r["only_old"] or r["only_new"]:
                out.append({"path": path, "old_commit": s0[:7], "new_commit": s1[:7], **r})
    return out


# ------------------------------------------------------------------ báo cáo ----
def render(rep: dict, git: Optional[list] = None) -> str:
    lines = ["Kiểm dữ liệu bị sửa ngược — CHỈ MÔ TẢ (không sửa file, không đổi luật kiểm định)."]
    for src, s in rep.items():
        lines.append(f"\n[{src}] {s['n_snapshots']} snapshot, so {s['n_compared']} dòng: sửa ngược "
                     f"{s['n_revised']}, cùng ngày {s['n_revised_same_day']}")
        for f, n in sorted(s["fields"].items(), key=lambda kv: -kv[1]):
            m = s["max_abs"].get(f)
            lines.append(f"  - {f}: {n} dòng" + ("" if m is None else f", lệch lớn nhất {m:g}"))
        for ex in s["revisions"][:5]:
            parts = ", ".join(f"{f} {a}→{b}" for f, (a, b, _) in list(ex["fields"].items())[:4])
            lines.append(f"    {ex['key']} ({ex['old_fetched']} → {ex['new_fetched']}): {parts}")
    if git is not None:
        lines.append(f"\n[git parquet] {len(git)} lần sửa")
        for r in git:
            fl = ", ".join(f"{f} {n} (≤{r['max_abs'][f]:g})" for f, n in r["fields"].items())
            lines.append(f"  - {r['path']} {r['old_commit']}→{r['new_commit']}: dòng {r['n_rows'][0]}→"
                         f"{r['n_rows'][1]}, đổi {r['n_changed_rows']} [{fl}], chỉ cũ {r['only_old']}, "
                         f"chỉ mới {r['only_new']}")
    return "\n".join(lines)


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--archive", type=Path, required=True, help="thư mục gốc kho lưu trữ (worktree ssi-bar-archive)")
    ap.add_argument("--git", action="store_true", help="so cả các phiên bản parquet trong lịch sử git")
    ap.add_argument("--json", type=Path, help="ghi báo cáo đầy đủ ra file JSON")
    a = ap.parse_args(argv)
    rep = audit_archive(a.archive)
    git = git_parquet_revisions(a.archive) if a.git else None
    print(render(rep, git))
    if a.json:
        a.json.write_text(json.dumps({"snapshots": rep, "git": git}, ensure_ascii=False, indent=1, default=str),
                          encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
