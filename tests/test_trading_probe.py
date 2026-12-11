"""Test cho scripts/dnse_trading_probe.py — công cụ chốt các mục ❓ của adapter DNSE (P4.1)."""
import asyncio
import json
from datetime import datetime

from brokers.dnse import BASE_URL_UAT, DnseBroker, DnseHttp
from core.clock import FakeClock
from scripts.dnse_trading_probe import (RecordingTransport, main, order_test, redact, sample_payloads,
                                        summarize)
from test_broker_dnse import ACC, KEY, OTP, SECRET, SYM, TOKEN, FakeTransport, cfg


def test_redact_nested():
    assert redact({"a": 1, "passcode": "1", "x": [{"tradingToken": "t"}]}) == \
        {"a": 1, "passcode": "***", "x": [{"tradingToken": "***"}]}


def test_recording_strips_secrets_and_headers(tmp_path):
    rec = RecordingTransport(FakeTransport(), tmp_path)
    http = DnseHttp(KEY, SECRET, transport=rec)
    asyncio.run(http.request("POST", "/registration/trading-token",
                             json_body={"otpType": "email_otp", "passcode": OTP}))
    asyncio.run(http.request("GET", f"/accounts/{ACC}/orders", params={"marketType": "DERIVATIVE"}))
    blob = "".join(p.read_text(encoding="utf-8") for p in tmp_path.glob("*.json"))
    for secret in (SECRET, TOKEN, OTP, "X-Signature"):
        assert secret not in blob
    assert len(rec.records) == 2 and rec.records[1]["status"] == 200


def test_summarize_collects_status_values():
    recs = [{"method": "GET", "path": f"/accounts/{ACC}/orders", "status": 200,
             "body": {"orders": [{"id": 1, "orderStatus": "New"}, {"id": 2, "orderStatus": "Filled"}]}},
            {"method": "GET", "path": f"/accounts/{ACC}/orders/2", "status": 200,
             "body": {"id": 2, "orderStatus": "PendingCancel", "leaveQuantity": 0}},
            {"method": "GET", "path": f"/accounts/{ACC}/positions", "status": 200,
             "body": {"deals": [{"id": 9, "openQuantity": 1}]}}]
    s = summarize(recs)
    assert s["order_status_values"] == ["Filled", "New", "PendingCancel"]
    assert "leaveQuantity" in s["order_item_keys"] and "openQuantity" in s["deal_keys"]
    assert s["endpoints"][f"GET /accounts/{ACC}/orders"] == [200]


def test_sample_payloads_offline():
    p = sample_payloads(cfg(), SYM)
    assert p[0]["json"]["side"] == "NB" and p[1]["json"]["orderType"] == "MTL" and p[3]["method"] == "DELETE"


def test_order_test_place_modify_cancel_on_fake_uat(tmp_path):
    tr = FakeTransport()
    rec = RecordingTransport(tr, tmp_path)
    http = DnseHttp(KEY, SECRET, base_url=BASE_URL_UAT, transport=rec)
    b = DnseBroker(http, cfg(base_url=BASE_URL_UAT, api_verified=False), clock=FakeClock(datetime(2026, 11, 9, 10)),
                   live_flag=True, env={"TRADING_MODE": "live"})

    async def no_sleep(_):
        return None
    asyncio.run(order_test(b, SYM, 1250.0, with_modify=True, read_otp=lambda: OTP, sleep=no_sleep, polls=1))
    methods = [(r["method"], r["path"]) for r in rec.records]
    assert ("POST", f"/accounts/{ACC}/orders") in methods
    assert any(m == "PUT" for m, _ in methods) and any(m == "DELETE" for m, _ in methods)
    assert "Cancelled" in summarize(rec.records)["order_status_values"]


def test_order_test_refused_outside_test_env(capsys):
    assert main(["--order-test"]) == 2
    assert "Production không bao giờ đặt lệnh thử" in capsys.readouterr().out


def test_unreachable_host_exits_2_with_clear_message(monkeypatch, tmp_path, capsys):
    """12/11/2026: openapi-uat.dnse.com.vn timeout từ laptop ⇒ trước đây văng traceback dài; nay báo gọn, thoát 2,
    vẫn ghi summary.json."""
    import scripts.dnse_trading_probe as P
    from core.settings import Settings, load_settings
    base = load_settings()
    data = {**base._data, "paths": {**base._data["paths"], "data_dir": str(tmp_path)}}
    monkeypatch.setattr("core.settings.load_settings", lambda *a, **k: Settings(data))
    monkeypatch.setenv("DNSE_API_KEY", "k")
    monkeypatch.setenv("DNSE_API_SECRET", "s")

    def dead(timeout_default):
        async def transport(*a, **k):
            raise TimeoutError("Connection to openapi-uat.dnse.com.vn timed out")
        return transport
    monkeypatch.setattr(P, "_requests_transport", dead)
    assert P.main(["--uat"]) == 2
    out = capsys.readouterr().out
    assert "Không kết nối được" in out and "openapi-uat.dnse.com.vn" in out and "Traceback" not in out
    assert list(tmp_path.glob("probe/dnse_trading_*/summary.json"))


def _probe_env(monkeypatch, tmp_path, **env):
    import scripts.dnse_trading_probe as P
    from core.settings import Settings, load_settings
    base = load_settings()
    data = {**base._data, "paths": {**base._data["paths"], "data_dir": str(tmp_path)}}
    monkeypatch.setattr("core.settings.load_settings", lambda *a, **k: Settings(data))
    for k in ("DNSE_API_KEY", "DNSE_API_SECRET", "DNSE_SANDBOX_API_KEY", "DNSE_SANDBOX_API_SECRET",
              "DNSE_ACCOUNT_NO", "DNSE_SANDBOX_ACCOUNT_NO"):
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return P


def test_sandbox_needs_sandbox_keys_never_production_keys(monkeypatch, tmp_path, capsys):
    """Sandbox dùng bộ key RIÊNG; thiếu ⇒ thoát 2, không lấy key production."""
    P = _probe_env(monkeypatch, tmp_path, DNSE_API_KEY="prod-k", DNSE_API_SECRET="prod-s")
    monkeypatch.setattr(P, "_requests_transport", lambda t: (_ for _ in ()).throw(AssertionError("gọi mạng")))
    assert P.main(["--sandbox"]) == 2
    assert "DNSE_SANDBOX_API_KEY" in capsys.readouterr().out


def test_sandbox_uses_sandbox_url_keys_and_account(monkeypatch, tmp_path):
    from brokers.dnse import BASE_URL_SANDBOX
    P = _probe_env(monkeypatch, tmp_path, DNSE_API_KEY="prod-k", DNSE_API_SECRET="prod-s",
                   DNSE_ACCOUNT_NO="PROD-ACC", DNSE_SANDBOX_API_KEY="sb-k", DNSE_SANDBOX_API_SECRET="sb-s")
    seen = {}

    class Spy(P.DnseHttp):
        def __init__(self, key, secret, **kw):
            seen.update(key=key, base=kw.get("base_url"), version=kw.get("api_version"))
            super().__init__(key, secret, **kw)
    monkeypatch.setattr(P, "DnseHttp", Spy)

    def dead(timeout_default):
        async def transport(*a, **k):
            raise TimeoutError("x")
        return transport
    monkeypatch.setattr(P, "_requests_transport", dead)
    assert P.main(["--sandbox"]) == 2
    assert seen == {"key": "sb-k", "base": BASE_URL_SANDBOX, "version": "2026-07-23"}


def test_order_test_allowed_on_sandbox_refused_on_production(capsys):
    from scripts.dnse_trading_probe import main as m
    assert m(["--order-test"]) == 2 and "Sandbox" in capsys.readouterr().out


def test_sandbox_otp_is_fixed_and_position_flattened(tmp_path):
    """Sandbox: OTP mô phỏng 666666 (không hỏi), lệnh tự khớp ⇒ sau test còn vị thế thì đặt lệnh đối ứng."""
    from brokers.dnse import BASE_URL_SANDBOX
    from brokers.dnse import to_krx
    from scripts.dnse_trading_probe import SANDBOX_OTP
    assert SANDBOX_OTP == "666666"
    tr = FakeTransport()
    tr.otp_ok = False                                   # OTP thường bị từ chối …
    real_route = tr._route

    def route(method, path, params, b):
        if path == "/registration/trading-token" and b.get("passcode") == SANDBOX_OTP:
            return 200, {}, json.dumps({"trading-token": TOKEN})
        return real_route(method, path, params, b)
    tr._route = route
    rec = RecordingTransport(tr, tmp_path)
    http = DnseHttp(KEY, SECRET, base_url=BASE_URL_SANDBOX, transport=rec)
    b = DnseBroker(http, cfg(base_url=BASE_URL_SANDBOX, api_verified=False),
                   clock=FakeClock(datetime(2026, 11, 9, 10)), live_flag=True, env={"TRADING_MODE": "live"})
    state = {"n": 0}

    async def sleep_and_fill(_):                         # mô phỏng Sandbox: lệnh đầu tiên khớp hết
        state["n"] += 1
        if state["n"] == 1:
            first = min(tr.orders, key=int)
            tr.fill(first, 1, 1250.0)
            tr.deals = [{"id": 1, "symbol": to_krx(SYM), "side": "NB", "openQuantity": 1,
                         "costPrice": 1250.0, "status": "OPEN"}]

    asyncio.run(order_test(b, SYM, 1250.0, with_modify=False, read_otp=lambda: SANDBOX_OTP,
                           sleep=sleep_and_fill, polls=1, flatten=True))
    sides = [c["json"]["side"] for c in tr.calls if c["method"] == "POST" and c["path"] == f"/accounts/{ACC}/orders"]
    assert sides == ["NB", "NS"]                         # mua thử rồi bán đối ứng


def test_sandbox_never_uses_production_account(monkeypatch, tmp_path):
    P = _probe_env(monkeypatch, tmp_path, DNSE_ACCOUNT_NO="PRODACC", DNSE_SANDBOX_API_KEY="sb-k",
                   DNSE_SANDBOX_API_SECRET="sb-s")
    urls = []

    def fake(timeout_default):
        async def transport(method, url, params, json_body, headers, timeout):
            urls.append(url)
            return 200, {}, json.dumps({"accounts": [{"id": "SBACC", "derivativeAccount": True}]})
        return transport
    monkeypatch.setattr(P, "_requests_transport", fake)
    P.main(["--sandbox"])
    assert urls and not any("PRODACC" in u for u in urls) and any("/accounts/SBACC/" in u for u in urls)


# ---------------------------------------------------------------- 03/12/2026: thăm dò production ----
# Production: đặt 1 LO MUA ở GIÁ SÀN (chỉ khớp nếu giá rơi sàn −7 %), [sửa giá +0,1], huỷ ngay; lệnh STOP mua kích
# hoạt ở GIÁ TRẦN với LO ở GIÁ SÀN (kích hoạt cũng không khớp được) để xem lệnh điều kiện có sống qua đêm không.

import pytest  # noqa: E402

from brokers.base import BrokerError, LiveTradingNotAllowed  # noqa: E402
from brokers.dnse import BASE_URL_PROD, DnseApiError  # noqa: E402
import scripts.dnse_trading_probe as P  # noqa: E402
from core.clock import FakeClock as _FC  # noqa: E402

CONFIRM = P.CONFIRM_PHRASE


def _mclock(ts):
    from core.clock import MarketClock
    from core.settings import load_settings
    return MarketClock.from_settings(load_settings(), clock=_FC(ts))


def test_read_only_reads_instruments_session_and_conditional_books():
    tr = FakeTransport()
    http = DnseHttp(KEY, SECRET, transport=tr)
    asyncio.run(P.read_only(http, ACC, "41I1GC000"))
    calls = [(c["path"], c["params"]) for c in tr.calls]
    paths = [p for p, _ in calls]
    assert "/market/instruments" in paths and "/market/trading-session" in paths
    cats = {p.get("orderCategory") for path, p in calls if path == f"/accounts/{ACC}/orders"}
    assert cats == {"NORMAL", "STOP", "OCO"}
    inst = next(p for path, p in calls if path == "/market/instruments")
    assert inst["marketId"] == "DVX" and inst["securityGroupId"] == "FU"
    sess = next(p for path, p in calls if path == "/market/trading-session")
    assert sess == {"boardId": "G1", "tscProdGrpId": "FIO"}
    assert all("pageSize" in p for path, p in calls if path == f"/accounts/{ACC}/orders")


@pytest.mark.parametrize("env,live,ts,typed,frag", [
    ({}, True, datetime(2026, 12, 3, 10), CONFIRM, "TRADING_MODE"),
    ({"TRADING_MODE": "live"}, False, datetime(2026, 12, 3, 10), CONFIRM, "--live"),
    ({"TRADING_MODE": "live"}, True, datetime(2026, 12, 3, 11, 45), CONFIRM, "phiên liên tục"),   # nghỉ trưa
    ({"TRADING_MODE": "live"}, True, datetime(2026, 12, 3, 11, 25), CONFIRM, "phiên liên tục"),   # sát nghỉ trưa
    ({"TRADING_MODE": "live"}, True, datetime(2026, 12, 3, 14, 22), CONFIRM, "phiên liên tục"),   # sát ATC
    ({"TRADING_MODE": "live"}, True, datetime(2026, 12, 6, 10), CONFIRM, "phiên liên tục"),       # thứ Bảy
    ({"TRADING_MODE": "live"}, True, datetime(2026, 12, 3, 10), "co", "xác nhận"),
])
def test_production_guard_refuses(env, live, ts, typed, frag):
    msg = P.production_guard(env, live, _mclock(ts), confirm=lambda prompt: typed)
    assert msg and frag in msg


def test_production_guard_passes_in_continuous_session():
    asked = []
    assert P.production_guard({"TRADING_MODE": "live"}, True, _mclock(datetime(2026, 12, 3, 10, 5)),
                              confirm=lambda prompt: asked.append(prompt) or CONFIRM) is None
    assert asked and "GIÁ SÀN" in asked[0]


def test_production_guard_checks_env_before_asking():
    def never(prompt):
        raise AssertionError("không được hỏi xác nhận khi thiếu TRADING_MODE")
    assert P.production_guard({}, True, _mclock(datetime(2026, 12, 3, 10)), confirm=never)


def _prod_broker(tr):
    http = DnseHttp(KEY, SECRET, base_url=BASE_URL_PROD, transport=tr)
    return DnseBroker(http, cfg(base_url=BASE_URL_PROD, api_verified=True), clock=FakeClock(datetime(2026, 12, 3, 10)),
                      live_flag=True, env={"TRADING_MODE": "live"}), http


async def _no_sleep(_):
    return None


def test_prod_order_test_places_at_floor_then_cancels_and_reads_executions():
    tr = FakeTransport()
    b, http = _prod_broker(tr)
    asyncio.run(P.prod_order_test(b, SYM, 1240.3, with_modify=True, read_otp=lambda: OTP, sleep=_no_sleep, polls=1))
    posts = [c for c in tr.calls if c["method"] == "POST" and c["path"] == f"/accounts/{ACC}/orders"]
    assert len(posts) == 1 and posts[0]["json"]["side"] == "NB" and posts[0]["json"]["price"] == 1240.3
    assert posts[0]["json"]["quantity"] == 1
    puts = [c for c in tr.calls if c["method"] == "PUT"]
    assert puts and puts[0]["json"] == {"price": 1240.4}
    assert any(c["method"] == "DELETE" for c in tr.calls)
    assert any("/executions/" in c["path"] for c in tr.calls)
    assert all(it["leaveQuantity"] == 0 for it in tr.orders.values())          # không còn lệnh sống


def test_prod_order_test_cancels_even_if_modify_fails():
    tr = FakeTransport()
    b, http = _prod_broker(tr)
    real = tr._route

    def route(method, path, params, body):
        if method == "PUT":
            return 400, {}, json.dumps({"code": "OA-003", "message": "Thông tin nhập không hợp lệ"})
        return real(method, path, params, body)
    tr._route = route
    with pytest.raises(DnseApiError):
        asyncio.run(P.prod_order_test(b, SYM, 1240.3, with_modify=True, read_otp=lambda: OTP, sleep=_no_sleep,
                                      polls=1))
    assert any(c["method"] == "DELETE" for c in tr.calls)
    assert all(it["leaveQuantity"] == 0 for it in tr.orders.values())


def test_stop_payload_cannot_fill_even_if_triggered():
    until = datetime(2026, 12, 4, 14, 30)
    p = P.stop_payload("41I1GC000", 1306, floor=1240.3, ceiling=1426.9, until=until)
    assert p == {"symbol": "41I1GC000", "side": "NB", "orderType": "LO", "price": 1240.3, "quantity": 1,
                 "loanPackageId": 1306, "stopPrice": 1426.9, "conditionOperator": ">=", "durationType": "GTD",
                 "durationDateTime": "2026-12-04T14:30:00.000+07:00"}


class StopServer(FakeTransport):
    def __init__(self):
        super().__init__()
        self.stops: dict[str, dict] = {}

    def _route(self, method, path, params, b):
        if params.get("orderCategory") in ("STOP", "OCO"):
            if method == "POST":
                item = {**b, "id": "d9stop001", "orderCategory": "STOP", "orderStatus": "New", "marketType": "DERIVATIVE"}
                self.stops[item["id"]] = item
                return 201, {}, json.dumps(item)
            oid = path.rsplit("/", 1)[1]
            if oid in self.stops:
                if method == "DELETE":
                    self.stops[oid]["orderStatus"] = "Canceled"
                return 200, {}, json.dumps(self.stops[oid])
            if method == "GET":
                return 200, {}, json.dumps({"orders": list(self.stops.values()), "pageIndex": 0, "totalPages": 1})
        return super()._route(method, path, params, b)


def test_stop_test_places_stop_category_with_token_and_saves_state(tmp_path):
    tr = StopServer()
    b, http = _prod_broker(tr)
    state = tmp_path / "dnse_stop_pending.json"
    payload = P.stop_payload("41I1GC000", 1036, floor=1240.3, ceiling=1426.9, until=datetime(2026, 12, 4, 14, 30))
    asyncio.run(P.stop_test(b, payload, state, read_otp=lambda: OTP))
    post = [c for c in tr.calls if c["method"] == "POST" and c["path"] == f"/accounts/{ACC}/orders"][0]
    assert post["params"] == {"marketType": "DERIVATIVE", "orderCategory": "STOP"}
    assert post["headers"]["trading-token"] == TOKEN and post["json"] == payload
    saved = json.loads(state.read_text(encoding="utf-8"))
    assert saved["id"] == "d9stop001" and saved["account"] == ACC and TOKEN not in state.read_text(encoding="utf-8")


def test_stop_test_refuses_without_trading_mode(tmp_path):
    tr = StopServer()
    http = DnseHttp(KEY, SECRET, base_url=BASE_URL_PROD, transport=tr)
    b = DnseBroker(http, cfg(base_url=BASE_URL_PROD), clock=FakeClock(datetime(2026, 12, 3, 10)),
                   live_flag=True, env={})
    payload = P.stop_payload("41I1GC000", 1036, floor=1.0, ceiling=2.0, until=datetime(2026, 12, 4, 14, 30))
    with pytest.raises(LiveTradingNotAllowed):
        asyncio.run(P.stop_test(b, payload, tmp_path / "s.json", read_otp=lambda: OTP))
    assert not [c for c in tr.calls if c["method"] == "POST" and c["path"].endswith("/orders")]


def test_stop_check_reports_overnight_status_then_cancels(tmp_path, capsys):
    tr = StopServer()
    b, http = _prod_broker(tr)
    state = tmp_path / "dnse_stop_pending.json"
    payload = P.stop_payload("41I1GC000", 1036, floor=1240.3, ceiling=1426.9, until=datetime(2026, 12, 4, 14, 30))
    asyncio.run(P.stop_test(b, payload, state, read_otp=lambda: OTP))
    b2, _ = _prod_broker(tr)
    asyncio.run(P.stop_check(b2, state, read_otp=lambda: OTP))
    out = capsys.readouterr().out
    assert "New" in out and "qua đêm" in out
    dele = [c for c in tr.calls if c["method"] == "DELETE"][0]
    assert dele["params"] == {"marketType": "DERIVATIVE", "orderCategory": "STOP"}
    assert tr.stops["d9stop001"]["orderStatus"] == "Canceled" and not state.exists()


def test_main_prod_order_test_refuses_before_network_without_trading_mode(monkeypatch, tmp_path, capsys):
    Pm = _probe_env(monkeypatch, tmp_path, DNSE_API_KEY="k", DNSE_API_SECRET="s")
    monkeypatch.delenv("TRADING_MODE", raising=False)
    monkeypatch.setattr(Pm, "_requests_transport", lambda t: (_ for _ in ()).throw(AssertionError("gọi mạng")))
    assert Pm.main(["--prod-order-test", "--live"]) == 2
    assert "TRADING_MODE" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["--prod-order-test", "--sandbox"], ["--prod-order-test", "--price", "1200"],
                                  ["--stop-test", "--uat"], ["--prod-order-test", "--order-test"]])
def test_main_prod_modes_reject_conflicting_flags(argv, capsys):
    assert P.main(argv) == 2


def test_stop_check_warns_when_already_activated(tmp_path, capsys):
    tr = StopServer()
    b, http = _prod_broker(tr)
    state = tmp_path / "dnse_stop_pending.json"
    payload = P.stop_payload("41I1GC000", 1036, floor=1240.3, ceiling=1426.9, until=datetime(2026, 12, 4, 14, 30))
    asyncio.run(P.stop_test(b, payload, state, read_otp=lambda: OTP))
    tr.stops["d9stop001"]["orderStatus"] = "Activated"
    tr.calls.clear()
    asyncio.run(P.stop_check(_prod_broker(tr)[0], state, read_otp=lambda: OTP))
    assert "KÍCH HOẠT" in capsys.readouterr().out
    assert not [c for c in tr.calls if c["method"] == "DELETE"] and not state.exists()
