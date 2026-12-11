"""Thăm dò API giao dịch DNSE — bước "gọi thử" BẮT BUỘC trước khi đặt `brokers.dnse.api_verified: true`
(CLAUDE.md mục 8, docs/broker_notes.md §1.5).

Ba mức, từ an toàn nhất:

1. `--payload-only` — không cần khoá, không gọi mạng: in payload mà adapter SẼ gửi (dry-run).
2. mặc định — CHỈ ĐỌC: /accounts, balances, loan-packages, sổ lệnh, lịch sử lệnh, vị thế, secdef.
   Chốt: số tiểu khoản phái sinh, `loanPackageId`, khuôn response sổ lệnh/vị thế, chữ ký có được
   chấp nhận không (path không kèm query).
3. `--sandbox --order-test` — Sandbox (tiền ảo, OTP 666666, lệnh tự khớp): đặt/[sửa]/huỷ 1 LO.
4. `--prod-order-test` — PRODUCTION, TIỀN THẬT (thêm 03/12/2026 vì Sandbox tự khớp nên chưa thử được sửa/huỷ):
   1 HĐ LO MUA đúng GIÁ SÀN (chỉ khớp nếu giá rơi sàn −7 %), [sửa giá +0,1 nếu `--with-modify`], HUỶ ngay, đọc
   `/executions/{id}`. Chốt: chuỗi `orderStatus` production, sửa giữ hay đổi orderId, huỷ trả gì, `averagePrice`.
   Chỉ chạy khi: TRADING_MODE=live + `--live` + trong phiên liên tục (còn ≥ 10 phút tới nghỉ trưa/ATC) + gõ đúng
   câu xác nhận. Lỗi giữa chừng ⇒ vẫn cố huỷ; không huỷ được ⇒ in cảnh báo huỷ tay trên app.
5. `--stop-test` (PRODUCTION) — lệnh STOP mua: kích hoạt khi giá ≥ GIÁ TRẦN, lệnh sinh ra là LO MUA ở GIÁ SÀN
   (kích hoạt rồi cũng không khớp được), hiệu lực GTD tới 14:30 phiên kế tiếp; lưu id vào
   `data/probe/dnse_stop_pending.json`. Sáng phiên sau chạy `--stop-check`: đọc trạng thái (còn `New` ⇒ lệnh điều
   kiện SỐNG QUA ĐÊM) rồi huỷ. Cùng chốt TRADING_MODE + `--live` + câu xác nhận (không cần trong phiên).

Đường 3–5 đi qua adapter `brokers/dnse.py` (chốt TRADING_MODE=live + `--live`). Đây là công cụ kiểm tay, KHÔNG đi
qua risk_manager — an toàn nhờ 1 HĐ, giá không khớp được, huỷ ngay.

Response được ghi NGUYÊN VĂN vào `data/probe/dnse_trading_<thời điểm>/` (bỏ header/chữ ký; xoá
`passcode` và `tradingToken`) cùng `summary.json` — gửi thư mục đó lại để chốt các ❓.

    python scripts/dnse_trading_probe.py --payload-only
    python scripts/dnse_trading_probe.py
    python scripts/dnse_trading_probe.py --sandbox --order-test --live          (cần TRADING_MODE=live)
    python scripts/dnse_trading_probe.py --prod-order-test --live --with-modify (cần TRADING_MODE=live)
    python scripts/dnse_trading_probe.py --stop-test --live    →    hôm sau:    --stop-check --live
"""
from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import sys
import urllib.parse
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from brokers.base import assert_live_trading_allowed  # noqa: E402
from brokers.dnse import (BASE_URL_SANDBOX, BASE_URL_UAT, INSTRUMENTS_PATH, MARKET_TYPE, ORDER_PARAMS,  # noqa: E402
                          TEST_BASE_URLS, DnseApiError, DnseBroker,
                          DnseConfig, DnseHttp, DnseTransportError, _requests_transport, build_place_payload, to_krx)
from core.models import Order, OrderType, Side  # noqa: E402

REDACT_KEYS = ("passcode", "tradingToken", "trading-token", "trading_token", "token", "accessToken", "refreshToken")
SANDBOX_OTP = "666666"          # developers.dnse.com.vn/docs/guide/sandbox: OTP mô phỏng, không gửi mã thật
CONFIRM_PHRASE = "TOI DONG Y DAT LENH THAT"
SAFETY_MINUTES = 10             # lệnh production chỉ đặt khi còn ≥ 10 phút phiên liên tục (để kịp huỷ)
STOP_STATE_FILE = "dnse_stop_pending.json"
_PAGE = {"pageIndex": 0, "pageSize": 100}


def redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("***" if k in REDACT_KEYS else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


class RecordingTransport:
    """Bọc transport thật: ghi (method, path, params, body đã xoá bí mật, status, response) ra file."""

    def __init__(self, inner, out_dir: Path):
        self.inner, self.out_dir = inner, Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.records: list[dict] = []

    async def __call__(self, method, url, params, json_body, headers, timeout):
        path = urllib.parse.urlsplit(url).path
        rec: dict = {"n": len(self.records) + 1, "at": datetime.now().isoformat(timespec="seconds"),
                     "method": method, "path": path, "params": params, "json": redact(json_body)}
        try:
            status, rheaders, text = await self.inner(method, url, params, json_body, headers, timeout)
        except Exception as exc:
            rec.update(status=None, error=f"{type(exc).__name__}: {exc}")
            self._write(rec)
            raise
        try:
            body: Any = json.loads(text) if text and text.strip() else None
        except ValueError:
            body = {"raw_text": text[:2000]}
        rec.update(status=status, body=redact(body),
                   rate_limit={k: v for k, v in (rheaders or {}).items()
                               if k.lower().startswith(("x-ratelimit", "retry-after"))})
        self._write(rec)
        return status, rheaders, text

    def _write(self, rec: dict) -> None:
        self.records.append(rec)
        slug = rec["path"].strip("/").replace("/", "_") or "root"
        name = f"{rec['n']:03d}_{rec['method']}_{slug}.json"
        (self.out_dir / name).write_text(json.dumps(rec, ensure_ascii=False, indent=1, default=str),
                                         encoding="utf-8")


def summarize(records: list[dict]) -> dict:
    """Tóm tắt các điểm ❓: chuỗi orderStatus thấy được, khoá field, status HTTP từng endpoint."""
    statuses: set[str] = set()
    order_keys: set[str] = set()
    deal_keys: set[str] = set()
    endpoints: dict[str, list] = {}

    def items(body):
        if isinstance(body, dict):
            for k in ("orders", "data"):
                if isinstance(body.get(k), list):
                    return body[k]
            if "orderStatus" in body:
                return [body]
        return body if isinstance(body, list) else []

    for r in records:
        endpoints.setdefault(f"{r['method']} {r['path']}", []).append(r.get("status"))
        body = r.get("body")
        if "/orders" in r["path"]:
            for it in items(body):
                if isinstance(it, dict):
                    order_keys.update(it)
                    if it.get("orderStatus") is not None:
                        statuses.add(str(it["orderStatus"]))
        if r["path"].endswith("/positions") and isinstance(body, dict):
            for d in body.get("positions") or body.get("deals") or []:      # server thật: "positions"
                if isinstance(d, dict):
                    deal_keys.update(d)
    return {"order_status_values": sorted(statuses), "order_item_keys": sorted(order_keys),
            "deal_keys": sorted(deal_keys), "endpoints": endpoints}


# ------------------------------------------------------------------ các bước ----

def sample_payloads(cfg: DnseConfig, symbol: str) -> list[dict]:
    now = datetime.now()
    lo = Order("PROBE1", symbol, Side.BUY, 1, OrderType.LIMIT, now, price=1000.0)
    mtl = Order("PROBE2", symbol, Side.SELL, 1, OrderType.MARKET, now)
    acc = cfg.account_no or "<DNSE_ACCOUNT_NO>"
    return [
        {"what": "đặt LO mua", "method": "POST", "path": f"/accounts/{acc}/orders", "params": ORDER_PARAMS,
         "json": build_place_payload(lo, cfg)},
        {"what": "đặt MTL bán (stop chạm / đóng vị thế)", "method": "POST", "path": f"/accounts/{acc}/orders",
         "params": ORDER_PARAMS, "json": build_place_payload(mtl, cfg)},
        {"what": "sửa giá (phái sinh: giá HOẶC khối lượng)", "method": "PUT", "path": f"/accounts/{acc}/orders/<orderId>",
         "params": ORDER_PARAMS, "json": {"price": 1000.1}},
        {"what": "huỷ", "method": "DELETE", "path": f"/accounts/{acc}/orders/<orderId>",
         "params": ORDER_PARAMS, "json": None},
    ]


async def read_only(http: DnseHttp, account: Optional[str], krx: str) -> Optional[str]:
    """Các GET chỉ đọc. Trả số tiểu khoản phái sinh dùng tiếp (đã điền hoặc tìm thấy)."""
    r = await http.request("GET", "/accounts")
    accs = r.body.get("accounts", []) if isinstance(r.body, dict) else []
    deriv = [str(a.get("id")) for a in accs if isinstance(a, dict) and a.get("derivativeAccount")]
    print(f"/accounts → {r.status}; tiểu khoản phái sinh: {deriv or 'không thấy'}")
    acc = account or (deriv[0] if len(deriv) == 1 else None)
    if acc is None:
        print("⚠️ Không chọn được tiểu khoản — điền DNSE_ACCOUNT_NO rồi chạy lại")
        return None
    calls = [
        ("GET", f"/accounts/{acc}/balances", None),
        ("GET", f"/accounts/{acc}/loan-packages", {"marketType": MARKET_TYPE, "symbol": krx}),
        ("GET", f"/accounts/{acc}/orders", {**ORDER_PARAMS, **_PAGE}),
        ("GET", f"/accounts/{acc}/orders", {"marketType": MARKET_TYPE, "orderCategory": "STOP", **_PAGE}),
        ("GET", f"/accounts/{acc}/orders", {"marketType": MARKET_TYPE, "orderCategory": "OCO", **_PAGE}),
        ("GET", f"/accounts/{acc}/orders/history", {"marketType": MARKET_TYPE,
                                                     "from": date.today().isoformat(), "to": date.today().isoformat()}),
        ("GET", f"/accounts/{acc}/positions", {"marketType": MARKET_TYPE, "pageSize": 100}),
        ("GET", f"/price/{krx}/secdef", {"boardId": "G1"}),
        ("GET", INSTRUMENTS_PATH, {"marketId": "DVX", "securityGroupId": "FU", "limit": 100, "page": 1}),
        ("GET", "/market/trading-session", {"boardId": "G1", "tscProdGrpId": "FIO"}),
    ]
    for method, path, params in calls:
        r = await http.request(method, path, params=params)
        cat = f" [{params['orderCategory']}]" if params and "orderCategory" in params else ""
        print(f"{method} {path}{cat} → {r.status}")
        if path.endswith("loan-packages") and isinstance(r.body, dict):
            for p in r.body.get("loanPackages") or []:
                print(f"   gói vay id={p.get('id')} {p.get('name')} (initialRate={p.get('initialRate')})")
    return acc


async def order_test(broker: DnseBroker, symbol: str, price: float, *, with_modify: bool,
                     read_otp: Callable[[], str], sleep=asyncio.sleep, polls: int = 5, flatten: bool = False) -> None:
    """Môi trường thử (Sandbox/UAT): đặt 1 LO → [sửa] → huỷ; đọc sổ lệnh sau mỗi bước để thấy chuỗi trạng thái.
    `flatten`: Sandbox tự khớp lệnh (PendingNew → New → PartiallyFilled → Filled) ⇒ còn vị thế thì đặt lệnh đối ứng."""
    await broker.connect()
    if not broker.token_valid():
        if not await broker.submit_otp(read_otp()):
            raise SystemExit("❌ OTP không được chấp nhận")
    o = Order("PROBE" + datetime.now().strftime("%H%M%S"), symbol, Side.BUY, 1, OrderType.LIMIT,
              datetime.now(), price=price, tag="probe")

    async def watch(label, cid):
        for _ in range(polls):
            await sleep(1)
            await broker.sync()
        cur = broker.order(cid)
        print(f"{label}: {cur.status.value} orderId={cur.broker_order_id} khớp={cur.filled_qty}")
        return cur

    placed = await broker.place(o)
    print(f"đặt: {placed.status.value} orderId={placed.broker_order_id} {placed.reject_reason}")
    if placed.status.is_terminal:
        return
    cur = await watch("sau đặt", o.client_order_id)
    if with_modify and not cur.status.is_terminal:
        m = await broker.modify(o.client_order_id, price=round(price + broker.config.tick_size, 1))
        print(f"sửa: orderId {placed.broker_order_id} → {m.broker_order_id}")
        cur = await watch("sau sửa", o.client_order_id)
    if not cur.status.is_terminal:
        await broker.cancel(o.client_order_id)
        await watch("sau huỷ", o.client_order_id)
    if flatten:
        pos = (await broker.positions()).get(symbol)
        print(f"vị thế sau test: {pos.qty if pos else 0}")
        if pos and pos.qty:
            side = Side.SELL if pos.qty > 0 else Side.BUY
            back = Order("PROBEX" + datetime.now().strftime("%H%M%S"), symbol, side, abs(pos.qty), OrderType.LIMIT,
                         datetime.now(), price=price, tag="probe")
            b = await broker.place(back)
            print(f"đối ứng {side.value} {abs(pos.qty)}: {b.status.value} orderId={b.broker_order_id}")
            if not b.status.is_terminal:
                await watch("sau đối ứng", back.client_order_id)


# ------------------------------------------------------------ production (tiền thật) ----

def production_guard(env, live_flag: bool, market_clock, *, confirm: Callable[[str], str]) -> Optional[str]:
    """None nếu được đặt lệnh thử production; ngược lại là lý do từ chối. Hỏi xác nhận SAU CÙNG."""
    try:
        assert_live_trading_allowed(live_flag, env)
    except Exception as exc:
        return f"❌ {exc} (đặt TRADING_MODE=live chỉ cho lần thăm dò này, rồi trả về paper)"
    from core.clock import SessionState
    now = market_clock.now()
    later = now + timedelta(minutes=SAFETY_MINUTES)
    if market_clock.session_state(now) is not SessionState.CONTINUOUS or \
            market_clock.session_state(later) is not SessionState.CONTINUOUS:
        return (f"❌ Chỉ đặt lệnh thử trong phiên liên tục và còn ≥ {SAFETY_MINUTES} phút tới nghỉ trưa/ATC "
                f"(bây giờ {now:%a %H:%M}) — huỷ lệnh chỉ làm được trong phiên liên tục")
    typed = confirm(f"Sắp đặt 1 HĐ LO MUA ở GIÁ SÀN trên tài khoản THẬT rồi huỷ ngay. Gõ '{CONFIRM_PHRASE}' để tiếp: ")
    if str(typed).strip() != CONFIRM_PHRASE:
        return "❌ Không đúng câu xác nhận — không đặt lệnh"
    return None


async def _ensure_token(broker: DnseBroker, read_otp: Callable[[], str]) -> None:
    await broker.connect()                       # chưa có token ⇒ adapter tự xin OTP gửi về email
    if not broker.token_valid() and not await broker.submit_otp(read_otp()):
        raise SystemExit("❌ OTP không được chấp nhận")


async def prod_order_test(broker: DnseBroker, symbol: str, floor: float, *, with_modify: bool,
                          read_otp: Callable[[], str], sleep=asyncio.sleep, polls: int = 5) -> None:
    """1 LO MUA giá sàn → [sửa +0,1] → huỷ (qua `order_test`); lỗi giữa chừng ⇒ vẫn cố huỷ mọi lệnh thử còn sống."""
    try:
        await order_test(broker, symbol, floor, with_modify=with_modify, read_otp=read_otp, sleep=sleep, polls=polls)
    finally:
        await _cancel_leftovers(broker, sleep)
        for o in list(broker._tracks.values()):
            bid = o.order.broker_order_id
            if bid and not str(bid).startswith("local:"):
                r = await broker.http.request("GET", f"/accounts/{broker.config.account_no}/executions/{bid}",
                                              params=ORDER_PARAMS)
                body = r.body if isinstance(r.body, dict) else {}
                print(f"executions/{bid} → {r.status}; orderStatus={body.get('orderStatus')} "
                      f"averagePrice={body.get('averagePrice')} reports={len(body.get('reports') or [])}")


async def _cancel_leftovers(broker: DnseBroker, sleep) -> None:
    try:
        await broker.sync()
    except Exception as exc:                     # vẫn thử huỷ theo trạng thái đã biết
        print(f"⚠️ đọc sổ lệnh lỗi: {exc}")
    for cid, t in list(broker._tracks.items()):
        if t.order.status.is_terminal:
            continue
        try:
            await broker.cancel(cid)
            for _ in range(5):
                await sleep(1)
                await broker.sync()
                if broker.order(cid).status.is_terminal:
                    break
        except Exception as exc:
            print(f"⚠️ huỷ {cid} lỗi: {exc}")
        cur = broker.order(cid)
        if not cur.status.is_terminal:
            print(f"🚨 LỆNH THỬ {cid} (orderId {cur.broker_order_id}) CHƯA HUỶ ĐƯỢC — VÀO APP DNSE HUỶ TAY NGAY")


def stop_payload(krx: str, loan_package_id: int, *, floor: float, ceiling: float, until: datetime) -> dict:
    """STOP mua: kích hoạt khi giá ≥ trần, lệnh sinh ra là LO MUA giá sàn ⇒ kích hoạt cũng không khớp."""
    return {"symbol": krx, "side": "NB", "orderType": "LO", "price": floor, "quantity": 1,
            "loanPackageId": loan_package_id, "stopPrice": ceiling, "conditionOperator": ">=",
            "durationType": "GTD", "durationDateTime": until.strftime("%Y-%m-%dT%H:%M:%S.000+07:00")}


def _stop_params() -> dict:
    return {"marketType": MARKET_TYPE, "orderCategory": "STOP"}


async def stop_test(broker: DnseBroker, payload: dict, state_path: Path, *, read_otp: Callable[[], str]) -> None:
    assert_live_trading_allowed(broker.live_flag, broker.env)
    await _ensure_token(broker, read_otp)
    assert_live_trading_allowed(broker.live_flag, broker.env)      # kiểm lại ngay trước lệnh (CLAUDE.md §7)
    acc = broker.config.account_no
    r = await broker.http.request("POST", f"/accounts/{acc}/orders", params=_stop_params(), json_body=payload,
                                  trading_token=broker._token)
    if not r.ok:
        raise DnseApiError(r.status, r.body)
    oid = str(r.body.get("id")) if isinstance(r.body, dict) else None
    print(f"STOP: {r.status} id={oid} orderStatus={r.body.get('orderStatus') if isinstance(r.body, dict) else None}")
    if not oid:
        print("🚨 Không đọc được id lệnh STOP — vào app DNSE kiểm và huỷ tay")
        return
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps({"id": oid, "account": acc, "symbol": payload["symbol"],
                                      "placed_at": datetime.now().isoformat(timespec="seconds"),
                                      "until": payload["durationDateTime"]}, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    d = await broker.http.request("GET", f"/accounts/{acc}/orders/{oid}", params=_stop_params())
    print(f"chi tiết STOP → {d.status} orderStatus={d.body.get('orderStatus') if isinstance(d.body, dict) else None}")
    print(f"Đã lưu {state_path}. SÁNG PHIÊN SAU chạy --stop-check --live để xem lệnh còn sống qua đêm không và huỷ.")


async def stop_check(broker: DnseBroker, state_path: Path, *, read_otp: Callable[[], str]) -> None:
    st = json.loads(state_path.read_text(encoding="utf-8"))
    acc, oid = st["account"], st["id"]
    d = await broker.http.request("GET", f"/accounts/{acc}/orders/{oid}", params=_stop_params())
    status = d.body.get("orderStatus") if isinstance(d.body, dict) else None
    print(f"STOP {oid} đặt lúc {st['placed_at']}: → {d.status} orderStatus={status}")
    low = str(status).lower()
    if low == "activated":
        print("🚨 STOP đã KÍCH HOẠT — đã sinh lệnh LO mua giá sàn: mở sổ lệnh thường trên app DNSE, huỷ nếu còn chờ khớp")
    if low != "new":
        if status is None:
            print("⚠️ Không đọc được trạng thái — giữ file, thử lại sau")
            return
        print(f"⚠️ Không còn chờ kích hoạt ({status}) — gửi lại thư mục probe để chốt broker_notes")
        state_path.unlink()
        return
    print("✅ Lệnh điều kiện vẫn chờ kích hoạt sau qua đêm (GTD) — DNSE giữ lệnh STOP qua đêm")
    assert_live_trading_allowed(broker.live_flag, broker.env)
    await _ensure_token(broker, read_otp)
    assert_live_trading_allowed(broker.live_flag, broker.env)
    r = await broker.http.request("DELETE", f"/accounts/{acc}/orders/{oid}", params=_stop_params(),
                                  trading_token=broker._token)
    print(f"huỷ STOP → {r.status}")
    d = await broker.http.request("GET", f"/accounts/{acc}/orders/{oid}", params=_stop_params())
    after = d.body.get("orderStatus") if isinstance(d.body, dict) else None
    print(f"sau huỷ: orderStatus={after}")
    if str(after).lower() in ("canceled", "cancelled"):
        state_path.unlink()
    else:
        print(f"🚨 STOP {oid} chưa huỷ — vào app DNSE huỷ tay")


def _first_loan_package(records: list[dict]) -> Optional[int]:
    """loanPackageId đầu tiên từ GET …/loan-packages đã ghi (Sandbox có gói vay riêng, khác production)."""
    for r in reversed(records):
        if r["path"].endswith("/loan-packages") and isinstance(r.get("body"), dict):
            for p in r["body"].get("loanPackages") or []:
                if isinstance(p, dict) and p.get("id") is not None:
                    return int(p["id"])
    return None


def _secdef_price(body: Any, *keys: str) -> Optional[float]:
    if isinstance(body, list) and len(body) == 1:            # production trả DANH SÁCH một phần tử (09/11/2026)
        body = body[0]
    if isinstance(body, dict):
        for k in keys:
            if body.get(k) is not None:
                return float(body[k])
    return None


def _floor_price(body: Any) -> Optional[float]:
    return _secdef_price(body, "floor", "floorPrice", "floor_price")


def _ceiling_price(body: Any) -> Optional[float]:
    return _secdef_price(body, "ceiling", "ceilingPrice", "ceiling_price")


def _run_production(args, rec: RecordingTransport, http: DnseHttp, cfg: DnseConfig, symbol: str, krx: str,
                    settings, out: Path) -> int:
    from core.clock import MarketClock, SystemClock
    if cfg.loan_package_id is None:
        cfg = replace(cfg, loan_package_id=_first_loan_package(rec.records))
    # an toàn: probe này chính là bước kiểm API, nên bỏ qua `api_verified` NHƯNG vẫn chốt TRADING_MODE + --live
    broker = DnseBroker(http, replace(cfg, api_verified=True), clock=SystemClock(), live_flag=args.live, notify=print)
    read_otp = lambda: getpass.getpass("OTP trong email: ")  # noqa: E731
    state = settings.path("paths.data_dir") / "probe" / STOP_STATE_FILE
    if args.stop_check:
        if not state.exists():
            print(f"❌ Không có {state} — chưa chạy --stop-test")
            return 2
        asyncio.run(stop_check(broker, state, read_otp=read_otp))
        return 0
    secdef = next((r.get("body") for r in reversed(rec.records) if r["path"].endswith("/secdef")), None)
    floor, ceiling = _floor_price(secdef), _ceiling_price(secdef)
    if floor is None or ceiling is None or not floor < ceiling or cfg.loan_package_id is None:
        print(f"❌ Thiếu giá sàn/trần (secdef) hoặc gói vay — sàn={floor} trần={ceiling} gói={cfg.loan_package_id}")
        return 2
    mclock = MarketClock.from_settings(settings)
    if args.stop_test:
        if state.exists():
            print(f"❌ Còn lệnh STOP thử chưa kiểm ({state}) — chạy --stop-check trước")
            return 2
        why = _confirm_only(input)
        if why:
            print(why)
            return 2
        nxt = mclock.calendar.next_trading_day(mclock.now().date())
        until = datetime.combine(nxt, time(14, 30))
        asyncio.run(stop_test(broker, stop_payload(krx, cfg.loan_package_id, floor=floor, ceiling=ceiling, until=until),
                              state, read_otp=read_otp))
        return 0
    why = production_guard(os.environ, args.live, mclock, confirm=input)
    if why:
        print(why)
        return 2
    print(f"Giá sàn {floor} · trần {ceiling} · gói vay {cfg.loan_package_id} · 1 HĐ {symbol}")
    asyncio.run(prod_order_test(broker, symbol, floor, with_modify=args.with_modify, read_otp=read_otp))
    return 0


def _confirm_only(confirm: Callable[[str], str]) -> Optional[str]:
    typed = confirm(f"Sắp đặt 1 lệnh STOP (kích hoạt ở GIÁ TRẦN, LO mua GIÁ SÀN) trên tài khoản THẬT, để qua đêm. "
                    f"Gõ '{CONFIRM_PHRASE}' để tiếp: ")
    return None if str(typed).strip() == CONFIRM_PHRASE else "❌ Không đúng câu xác nhận — không đặt lệnh"


def main(argv=None) -> int:
    from core import contracts
    from core.calendar import TradingCalendar
    from core.clock import SystemClock, VN_TZ
    from core.settings import REPO_ROOT, load_settings

    ap = argparse.ArgumentParser(description="Thăm dò API giao dịch DNSE (P4.1)")
    ap.add_argument("--payload-only", action="store_true", help="chỉ in payload, không gọi mạng")
    ap.add_argument("--uat", action="store_true", help=f"dùng {BASE_URL_UAT} (DNSE không cấp cho khách hàng)")
    ap.add_argument("--sandbox", action="store_true",
                    help=f"dùng Sandbox {BASE_URL_SANDBOX} với DNSE_SANDBOX_API_KEY/SECRET (tiền ảo, OTP {SANDBOX_OTP})")
    ap.add_argument("--order-test", action="store_true", help="Sandbox/UAT: đặt/sửa/huỷ thử 1 lệnh LO")
    ap.add_argument("--with-modify", action="store_true")
    ap.add_argument("--live", action="store_true", help="cờ --live (cùng TRADING_MODE=live) cho lệnh UAT")
    ap.add_argument("--price", type=float, help="giá LO thử (mặc định: giá sàn từ secdef)")
    ap.add_argument("--prod-order-test", action="store_true",
                    help="PRODUCTION tiền thật: 1 LO mua giá sàn → [sửa] → huỷ ngay (cần TRADING_MODE=live + --live)")
    ap.add_argument("--stop-test", action="store_true", help="PRODUCTION: đặt lệnh STOP không thể khớp, GTD tới phiên sau")
    ap.add_argument("--stop-check", action="store_true", help="PRODUCTION: đọc lệnh STOP hôm qua rồi huỷ")
    args = ap.parse_args(argv)
    prod_modes = args.prod_order_test or args.stop_test or args.stop_check
    if prod_modes and (args.uat or args.sandbox or args.order_test or args.price is not None or args.payload_only):
        print("❌ --prod-order-test/--stop-test/--stop-check chỉ chạy production, giá luôn lấy từ secdef "
              "(không kèm --uat/--sandbox/--order-test/--price/--payload-only)")
        return 2
    if sum(map(bool, (args.prod_order_test, args.stop_test, args.stop_check))) > 1:
        print("❌ Mỗi lần chỉ chạy MỘT trong --prod-order-test / --stop-test / --stop-check")
        return 2
    if prod_modes:
        try:
            assert_live_trading_allowed(args.live, os.environ)
        except Exception as exc:
            print(f"❌ {exc}. Production đặt lệnh thật ⇒ đặt TRADING_MODE=live CHỈ cho lần chạy này và thêm --live.")
            return 2
    try:
        from dotenv import load_dotenv
        load_dotenv(REPO_ROOT / ".env")
    except ImportError:
        pass
    settings = load_settings()
    cfg = DnseConfig.from_settings(settings, live=False)
    if args.uat and args.sandbox:
        print("❌ Chọn MỘT trong --uat / --sandbox")
        return 2
    if args.uat:
        cfg = replace(cfg, base_url=BASE_URL_UAT)
    if args.sandbox:      # tài khoản Sandbox khác production — không dùng DNSE_ACCOUNT_NO
        cfg = replace(cfg, base_url=BASE_URL_SANDBOX, account_no=os.environ.get("DNSE_SANDBOX_ACCOUNT_NO") or None,
                      loan_package_id=None)
    today = datetime.now(VN_TZ).date()
    symbol = contracts.trading_contract(today, TradingCalendar.default(),
                                        int(settings.get("contract.roll_days_before_expiry", 1)))
    krx = to_krx(symbol)
    if args.payload_only:
        print(json.dumps(sample_payloads(cfg, symbol), ensure_ascii=False, indent=1))
        return 0
    if args.order_test and cfg.base_url not in TEST_BASE_URLS:
        print("❌ --order-test chỉ chạy trên Sandbox (thêm --sandbox). Production không bao giờ đặt lệnh thử.")
        return 2
    kv = ("DNSE_SANDBOX_API_KEY", "DNSE_SANDBOX_API_SECRET") if args.sandbox else ("DNSE_API_KEY", "DNSE_API_SECRET")
    key, secret = os.environ.get(kv[0]), os.environ.get(kv[1])
    if not key or not secret:     # Sandbox KHÔNG BAO GIỜ lấy key production (và ngược lại)
        print(f"❌ Thiếu {kv[0]} / {kv[1]} trong .env")
        return 2
    out = settings.path("paths.data_dir") / "probe" / f"dnse_trading_{datetime.now():%Y%m%d_%H%M%S}"
    rec = RecordingTransport(_requests_transport(cfg.timeout_s), out)
    http = DnseHttp(key, secret, base_url=cfg.base_url, timeout=cfg.timeout_s, transport=rec,
                    api_version=cfg.api_version)
    print(f"Base URL: {cfg.base_url} · hợp đồng {symbol} ({krx})")
    code = 0
    try:
        acc = asyncio.run(read_only(http, cfg.account_no, krx))
        if prod_modes and acc:
            code = _run_production(args, rec, http, replace(cfg, account_no=acc), symbol, krx, settings, out)
        elif args.order_test and acc:
            secdef = next((r.get("body") for r in reversed(rec.records) if r["path"].endswith("/secdef")), None)
            if cfg.loan_package_id is None:
                cfg = replace(cfg, loan_package_id=_first_loan_package(rec.records))
            price = args.price or _floor_price(secdef)
            if price is None:
                print("❌ Không đọc được giá sàn từ secdef — truyền --price")
                code = 2
            else:
                broker = DnseBroker(http, replace(cfg, account_no=acc), clock=SystemClock(),
                                    live_flag=args.live, notify=print)
                read_otp = (lambda: SANDBOX_OTP) if args.sandbox else (lambda: getpass.getpass("OTP trong email: "))
                asyncio.run(order_test(broker, symbol, price, with_modify=args.with_modify,
                                       read_otp=read_otp, flatten=args.sandbox))
    except DnseTransportError as exc:
        host = urllib.parse.urlsplit(cfg.base_url).hostname
        print(f"❌ Không kết nối được {host}: {exc}\n"
              "   Máy chủ không trả lời (timeout / bị chặn) — không phải lỗi khoá. Kiểm: "
              f"Test-NetConnection {host} -Port 443 ; Resolve-DnsName {host}")
        code = 2
    finally:
        summary = summarize(rec.records)
        (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\norderStatus thấy được: {summary['order_status_values']}")
        print(f"Đã ghi response thô + summary.json vào {out} — gửi lại thư mục này (không chứa khoá/token/OTP).")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
