"""End-to-end GHN scenario on disposable SQL Server, with only the carrier HTTP call mocked."""
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from decimal import Decimal
from threading import Barrier, Event
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend import check_ghn as diagnostics, ghn, ghn_orders, ghn_tracking
from backend.online_order_expiry import complete_delivered_online_orders
from tests.test_ghn import FakeGhn, ghn_settings


def _interrupt_before_post(case, provider, manager, base, decision, code):
    # A process can stop just after committing the request. New connections must
    # treat this exactly like a lost reply, even if the carrier still says ready.
    first = decision["shipment_id"]
    with (patch.object(ghn, "switch_status", side_effect=RuntimeError("stop before POST")),
          case.assertRaisesRegex(RuntimeError, "stop before POST")):
        manager.post(base + "/cancel", json=decision)
    case.assertEqual(manager.post(base + f"/ghn/{first}/sync").json(),
                     {"updated": False, "ghn_status": "ready_to_pick"})
    case.assertEqual(manager.post(base + "/cancel", json=decision).status_code, 409)
    case.assertEqual(manager.post(base + f"/ghn/{first}/label").status_code, 409)
    pending = manager.get(base).json()["header"]
    case.assertTrue(pending["cancellation_pending"])
    case.assertEqual(pending["cancellation_reason"], decision["reason"])
    case.assertFalse(any(url.endswith("/cancel") for _, url, *_ in provider.calls))
    # Test fixture only: we know the POST was never sent. A live operator must
    # obtain explicit confirmation from GHN before releasing a stranded request.
    case.database.cursor().execute("EXEC dbo.sp_BoYeuCauHuyDon ?;", code)
    case.assertTrue(manager.get(base).json()["permissions"]["can_cancel"])


def _race_cancellations(case, provider, manager, path, decision):
    # Both managers have checked the same pre-pickup state before either can reserve the POST.
    preflight = Barrier(2, timeout=15)

    def lose_response(method, url, **kwargs):
        if url.endswith("/detail") and provider.status == "cancel":
            raise httpx.ReadTimeout("lost recovery read")
        response = provider(method, url, **kwargs)
        if url.endswith("/detail"):
            preflight.wait()
        if url.endswith("/cancel"):
            raise httpx.RemoteProtocolError("carrier processed POST, connection closed")
        return response

    reasons = [decision["reason"], "Sách bị lỗi in, nhà sách chưa có bản thay thế."]
    with (TestClient(case._staff_app("ci_manager_b", "Quản lý")) as other,
          patch("backend.ghn.httpx.request", lose_response),
          ThreadPoolExecutor(max_workers=2) as pool):
        futures = [pool.submit(client.post, path, json=dict(decision, reason=reason))
                   for client, reason in zip((manager, other), reasons)]
        responses = [future.result(timeout=30) for future in futures]
    case.assertCountEqual([r.status_code for r in responses], [200, 409], [r.text for r in responses])
    winner = next(i for i, r in enumerate(responses) if r.status_code == 200)
    result = responses[winner].json()
    case.assertIsNone(result["accepted"])
    case.assertTrue(result["pending_sync"])
    case.assertEqual(result["status"], "DANG_CHUAN_BI")
    return reasons[winner], ("ci_manager", "ci_manager_b")[winner]


def _race_confirmation(case, provider, shop, manager, sync, shipment):
    # Force three independent connections to read the same late confirmation before any SQL write.
    readers = Barrier(3, timeout=15)

    def confirm(method, url, **kwargs):
        response = provider(method, url, **kwargs)
        case.assertEqual(method, "GET")
        case.assertEqual(response.json()["data"]["client_order_code"], "")
        readers.wait()
        return response

    def refresh():
        with closing(shop.app.state.online_db_factory()) as conn:
            return ghn_tracking.refresh_batch(conn, ghn.require_config(), Event(),
                                              after=shipment["shipment_id"] - 1, limit=1)

    with (case.assertNoLogs("bookstore.ghn", level="WARNING"),
          patch("backend.ghn.httpx.request", confirm), ThreadPoolExecutor(max_workers=3) as pool):
        manual = pool.submit(manager.post, sync)
        callback = pool.submit(shop.post, "/api/v1/storefront/shipping/ghn/webhook",
                               json={"OrderCode": shipment["tracking_code"], "ShopID": 12345},
                               headers={"X-BookHub-GHN": os.environ["BOOKSTORE_GHN_WEBHOOK_SECRET"]})
        worker = pool.submit(refresh)
        for future in (manual, callback):
            response = future.result(timeout=30)
            case.assertEqual(response.status_code, 200, response.text)
            case.assertEqual(response.json()["ghn_status"], "cancel")
        # The only remaining shipment fills the page exactly. After the three
        # confirmations the worker must wrap immediately, without an empty sweep.
        case.assertEqual(worker.result(timeout=30), 0)
    case.assertEqual(manager.post(sync).json(), {"updated": False})


def _work(case, client, group="ongoing"):
    listing = client.get("/api/v1/overview/orders", params={"group": group, "limit": 50})
    case.assertEqual(listing.status_code, 200, listing.text)
    result = listing.json()
    case.assertNotIn("alerts", result)
    work = result["work"]
    case.assertEqual(work["group"], group)
    case.assertEqual(len(work["items"]), min(work[group], 50))
    for item in work["items"]:
        case.assertEqual(set(item), {"order_code", "status", "created_at"})
        case.assertTrue(item["created_at"].endswith("+07:00"))
    return {item["order_code"]: item["status"] for item in work["items"]}


def _queue(case, client, kind, code, *, expected=1, **filters):
    listing = client.get("/api/v1/online-orders", params={"queue": kind, "keyword": code, **filters})
    case.assertEqual(listing.status_code, 200, listing.text)
    result = listing.json()
    case.assertEqual(result["total"], expected)
    case.assertNotIn("alerts", result)
    rows = result["items"]
    if not expected or filters.get("offset"):
        case.assertEqual(rows, [])
        return None
    case.assertEqual([row["order_code"] for row in rows], [code])
    case.assertTrue(rows[0]["waiting_since"].endswith("+07:00"))
    case.assertNotIn("cancellation_reason", rows[0])
    return rows[0]


def _recover_after_sql_failure(case, provider, warehouse, manager, code):
    db = case.database
    base = "/api/v1/online-orders/" + code
    confirmed = warehouse.patch(base + "/status", json={"status": "DA_XAC_NHAN"})
    case.assertEqual(confirmed.status_code, 200, confirmed.text)
    case.assertEqual(warehouse.post(base + "/ghn/recover").status_code, 409)
    # On the disposable DB, reject the second insert after GHN has returned a
    # real-looking tracking number. The first insert must roll back with it.
    db.cursor().execute("""
        ALTER TABLE dbo.GHN_VAN_DON WITH NOCHECK ADD CONSTRAINT CK_CI_BlockShipment CHECK (MAVD < 0);
    """)
    try:
        response = warehouse.patch(base + "/status", json={"status": "DANG_CHUAN_BI"})
    finally:
        db.cursor().execute("ALTER TABLE dbo.GHN_VAN_DON DROP CONSTRAINT CK_CI_BlockShipment;")
    case.assertEqual(response.status_code, 200, response.text)
    case.assertIn("shipment_error", response.json())
    client_code = f"BH-{code}-0"
    tracking = provider.orders[client_code]
    before = len(provider.calls)
    current = manager.get(base).json()
    case.assertTrue(current["ghn"]["dispatched"])
    case.assertFalse(current["permissions"]["can_cancel"])
    case.assertEqual(current["shipments"], [])
    case.assertNotIn(code, _work(case, manager))
    _queue(case, manager, "missing", code)
    case.assertNotIn("work", warehouse.get("/api/v1/overview/orders").json())
    case.assertEqual(manager.post(base + "/cancel", json={"reason": "Chưa có mã"}).status_code, 409)
    case.assertEqual(warehouse.patch(base + "/status", json={"status": "DANG_CHUAN_BI"}).status_code, 409)
    case.assertEqual(len(provider.calls), before)
    with patch("backend.ghn.httpx.request", side_effect=httpx.ReadTimeout("lookup unavailable")) as read:
        case.assertEqual(warehouse.post(base + "/ghn/recover").status_code, 502)
        case.assertEqual([call.args[0] for call in read.call_args_list], ["GET"])
    case.assertFalse(manager.get(base).json()["shipments"])
    recovered = warehouse.post(base + "/ghn/recover")
    case.assertEqual(recovered.status_code, 200, recovered.text)
    case.assertEqual(recovered.json()["tracking_code"], tracking)
    _queue(case, manager, "missing", code, expected=0)
    case.assertEqual(_work(case, manager)[code], "DANG_CHUAN_BI")
    case.assertEqual(warehouse.post(base + "/ghn/recover").status_code, 409)
    case.assertEqual(warehouse.post(base + "/ghn?previous_shipment_id=0").status_code, 409)
    case.assertEqual([(m, url.rsplit("/", 1)[1]) for m, url, *_ in provider.calls[before:]],
                     [("GET", "detail-by-client-code"), ("GET", "soc")])
    case.assertEqual(sum(url.endswith("/create") and body["client_order_code"] == client_code
                         for _, url, _, body in provider.calls), 1)
    movements = db.cursor().execute("""
        SELECT COUNT(*), SUM(SL_XUAT), SUM(SL_NHAP) FROM dbo.vw_BienDongKho WHERE CHUNG_TU = ?;
    """, code).fetchone()
    case.assertEqual(tuple(movements), (1, 3, 0))
    return recovered.json()


def _race_customer_and_worker(case, shop, manager, code, customer_code):
    db = case.database
    factory = shop.app.state.online_db_factory
    path = f"/api/v1/storefront/orders/{code}/complete"
    headers = {"X-CSRF-Token": case._current_storefront_csrf(shop)}
    case.assertEqual(complete_delivered_online_orders(factory), 0)
    db.cursor().execute("""
        UPDATE dbo.VAN_DON SET NGAY_GIAO_THANH_CONG = DATEADD(hour, -24, DATEADD(HOUR, 7, SYSUTCDATETIME()))
        WHERE MADH = ? AND TRANGTHAI = 'GIAO_THANH_CONG';
    """, code)
    ready = Barrier(2, timeout=15)

    def simultaneous_connection():
        connection = factory()
        ready.wait()
        return connection

    with (case.assertNoLogs("bookstore.web.storefront", level="ERROR"),
          patch.object(shop.app.state, "online_db_factory", simultaneous_connection),
          ThreadPoolExecutor(max_workers=2) as pool):
        worker = pool.submit(complete_delivered_online_orders, simultaneous_connection)
        customer = pool.submit(shop.post, path, headers=headers)
        response = customer.result(timeout=30)
        completed = worker.result(timeout=30)
    case.assertEqual(response.status_code, 200, response.text)
    case.assertEqual(completed, int(response.json()["already_completed"]))
    case.assertTrue(shop.post(path, headers=headers).json()["already_completed"])
    case.assertEqual(complete_delivered_online_orders(factory), 0)
    events = db.cursor().execute("""
        SELECT TRANGTHAI_CU, NGUON_CAP_NHAT, NGUOI_CAP_NHAT FROM dbo.LICH_SU_DON_HANG
        WHERE MADH = ? AND TRANGTHAI_MOI = 'DA_HOAN_TAT';
    """, code).fetchall()
    actor = ("HE_THONG", "BOOKHUB_AUTO_COMPLETE") if completed else ("KHACH_HANG", customer_code)
    case.assertEqual([tuple(row) for row in events], [("DA_GIAO", *actor)])
    base = "/api/v1/online-orders/" + code
    order = manager.get(base).json()
    case.assertEqual(order["header"]["status"], "DA_HOAN_TAT")
    case.assertEqual(order["header"]["payment_status"], "COD_CHO_THU")
    case.assertEqual(order["payments"][0]["status"], "CHO_THANH_TOAN")
    case.assertNotIn(code, _work(case, manager))
    _queue(case, manager, "cod", code)
    db.cursor().execute("UPDATE dbo.GIAO_DICH_THANH_TOAN SET SOTIEN = SOTIEN - 1 WHERE MADH = ?;", code)
    case.assertEqual(manager.post(base + "/cod-collected").status_code, 409)
    case.assertEqual(manager.get(base).json()["header"]["payment_status"], "COD_CHO_THU")
    db.cursor().execute("UPDATE dbo.GIAO_DICH_THANH_TOAN SET SOTIEN = SOTIEN + 1 WHERE MADH = ?;", code)
    case.assertEqual(manager.post(base + "/cod-collected").status_code, 200)
    case.assertEqual(manager.post(base + "/cod-collected").status_code, 409)
    final = manager.get(base).json()
    case.assertEqual(final["header"]["status"], "DA_HOAN_TAT")
    case.assertEqual(final["header"]["payment_status"], "COD_DA_THU")
    _queue(case, manager, "cod", code, expected=0)
    case.assertEqual([p["status"] for p in final["payments"]], ["THANH_CONG"])


def _manual_delivery(case, app, shop, warehouse, manager, code, shipment):
    base = "/api/v1/online-orders/" + code
    prefix = base + "/ghn/" + str(shipment["shipment_id"])
    path = prefix + "/staging-status"
    pickup = {"previous_status": "CHO_LAY_HANG", "status": "DA_LAY_HANG"}
    stock = "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'"
    before = case.database.cursor().execute(stock).fetchone()[0]
    case.assertEqual(warehouse.get(base).json()["shipments"][0]["manual_steps"], [])
    case.assertEqual(warehouse.patch(path, json=pickup).status_code, 403)
    with patch.dict(os.environ, BOOKSTORE_GHN_ENV="production"):
        case.assertEqual(manager.get(base).json()["shipments"][0]["manual_steps"], [])
        case.assertEqual(manager.patch(path, json=pickup).status_code, 403)
    with patch.dict(os.environ, BOOKSTORE_GHN_SHOP_ID="54321"):
        case.assertEqual(manager.get(base).json()["shipments"][0]["manual_steps"], [])
        case.assertEqual(manager.patch(path, json=pickup).status_code, 404)
    case.assertEqual(manager.patch(path, json=dict(pickup, status="GIAO_THANH_CONG")).status_code, 409)
    case.assertEqual(manager.get(base).json()["shipments"][0]["manual_steps"], ["DA_LAY_HANG"])
    config = ghn.require_config()
    with closing(app.state.online_db_factory()) as conn, ghn_orders.transaction(conn) as cursor:
        in_flight = ghn_orders.current_shipment(cursor, config, tracking=shipment["tracking_code"])
        case.assertFalse(in_flight.manual)

    with (patch("backend.ghn.httpx.request") as carrier,
          TestClient(case._staff_app("admin", "Quản trị hệ thống")) as admin):
        with ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(client.patch, path, json=pickup) for client in (admin, manager)]
            case.assertCountEqual([r.result().status_code for r in requests], [200, 409])
        current = manager.get(base).json()
        case.assertTrue(current["shipments"][0]["manual"])
        case.assertEqual(current["header"]["status"], "DANG_GIAO")
        case.assertFalse(current["permissions"]["can_cancel"])
        case.assertEqual(manager.post(prefix + "/sync").status_code, 409)
        case.assertEqual(manager.post(prefix + "/return").status_code, 409)
        with closing(app.state.online_db_factory()) as conn:
            pending = ghn_tracking.pending_shipments(conn, config, 0, 100)
            case.assertNotIn(shipment["tracking_code"], [r[1] for r in pending])
            case.assertFalse(ghn_orders.sync(conn, config, tracking=shipment["tracking_code"])["updated"])
            # The provider read started before the switch and finished afterwards.
            case.assertFalse(ghn_orders._record_carrier_state(
                conn, config, in_flight, "delivered", "2026-12-18T12:00:00Z")["updated"])

        for client, previous, status, target in (
            (manager, "DA_LAY_HANG", "DANG_LUU_KHO", "DANG_GIAO"),
            (admin, "DANG_LUU_KHO", "DANG_GIAO", "DANG_GIAO"),
            (manager, "DANG_GIAO", "GIAO_THANH_CONG", "DA_GIAO"),
        ):
            response = client.patch(path, json={"previous_status": previous, "status": status})
            case.assertEqual(response.status_code, 200, response.text)
            case.assertEqual(response.json()["order_status"], target)
        case.assertEqual(admin.patch(path, json=pickup).status_code, 409)
        carrier.assert_not_called()
    current = manager.get(base).json()
    final = current["shipments"][0]
    case.assertEqual(final["manual_steps"], [])
    case.assertEqual(final["ghn_status"], "ready_to_pick")
    case.assertIsNone(final["ghn_synced_at"])
    case.assertIsNotNone(final["delivered_at"])
    case.assertEqual(len(final["history"]), 5)
    case.assertEqual(current["history"][1]["updated_by"], "admin")
    case.assertEqual(current["header"]["payment_status"], "COD_CHO_THU")
    case.assertEqual(case.database.cursor().execute(stock).fetchone()[0], before)
    public = shop.get("/api/v1/storefront/orders/" + code)
    case.assertEqual(public.json()["tracking"]["status"], "GIAO_THANH_CONG")
    case.assertEqual(public.json()["tracking"]["ghn_status"], "ready_to_pick")
    case.assertNotIn("ci_manager", public.text)


def check_ghn(case, app):
    db = case.database
    db.cursor().execute("""
        INSERT INTO dbo.SAN_PHAM (MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE,
                                  KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM)
        VALUES ('CI-GHN', N'GHN test', N'Cuốn', 150000, 4, 0, 1, 231, 212, 152, 14),
               ('CI-PEN', N'Bút', N'Cây', 12000, 6, 0, 1, 10, NULL, NULL, NULL);
        INSERT INTO dbo.SAN_PHAM (MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE, IS_DELETED)
        VALUES ('CI-OUT', N'Hết hàng', N'Cây', 12000, 0, 0, 0, 0),
               ('CI-HIDDEN', N'Ngừng bán', N'Cây', 12000, 0, 0, 0, 1);
    """)
    provider = FakeGhn()
    env = ghn_settings()
    with (patch.dict(os.environ, env), patch("backend.ghn.httpx.request", provider),
          TestClient(app) as shop,
          TestClient(case._staff_app("ci_warehouse", "Nhân viên kho")) as warehouse,
          TestClient(case._staff_app("ci_manager", "Quản lý")) as manager):
        with patch.object(diagnostics, "connect_online_database", app.state.online_db_factory):
            case.assertEqual(diagnostics.problems(), [])
        store = "/api/v1/storefront"
        headers = {"X-CSRF-Token": case._current_storefront_csrf(shop)}
        items = store + "/cart/items"
        product = items + "/CI-GHN"
        item = {"product_code": "CI-GHN", "quantity": 1}
        # Each response replaces the complete Shop cart. Do not mask missing fields with GET /cart.
        for method, path, payload, count in (
            ("POST", items, item, 1),
            ("PATCH", product, dict(item, quantity=2), 2),
            ("DELETE", product, None, 0),
            ("POST", items, item, 1),
        ):
            response = shop.request(method, path, json=payload, headers=headers)
            case.assertEqual(response.status_code, 200, response.text)
            cart = response.json()
            case.assertIs(cart["ghn_available"], True, method)
            case.assertEqual(cart["item_count"], count)
        case.assertEqual(cart, shop.get(store + "/cart").json())
        address = dict(province_id=17, ward_id=10101,
                       address_detail="10 Nguyễn Văn Linh, Phường Hải Châu, Thành phố Đà Nẵng",
                       payment_method="COD", cart_revision=cart["revision"])
        quote_path = store + "/shipping/ghn/quote"
        case.assertEqual(shop.post(quote_path, json=address).status_code, 403)

        mixed = shop.post(items, json={"product_code": "CI-PEN", "quantity": 2}, headers=headers).json()
        offer = shop.post(quote_path, json=dict(address, cart_revision=mixed["revision"]), headers=headers)
        case.assertEqual(offer.status_code, 200, offer.text)
        case.assertEqual(offer.json()["weight"], 351)
        case.assertEqual([provider.calls[-1][-1][k] for k in ("length", "width", "height")], [28, 22, 8])
        removed = shop.delete(items + "/CI-PEN", headers=headers)
        case.assertEqual(removed.json()["revision"], cart["revision"])

        def slow_fee(method, url, **kwargs):
            if url.endswith("/fee"):
                raise httpx.ReadTimeout("slow carrier")
            return provider(method, url, **kwargs)

        with patch("backend.ghn.httpx.request", slow_fee):
            delayed = shop.post(quote_path, json=address, headers=headers)
        case.assertEqual(delayed.status_code, 504, delayed.text)
        case.assertNotIn("quote", delayed.json())
        case.assertEqual(cart, shop.get(store + "/cart").json())

        def shop_info_error(method, url, **kwargs):
            if url.endswith("/fee"):
                return httpx.Response(400, json={"code": 400, "code_message": "SHOP_INFO_ERROR",
                                                 "message": "private warehouse information"})
            return provider(method, url, **kwargs)

        with patch("backend.ghn.httpx.request", shop_info_error):
            rejected = shop.post(quote_path, json=address, headers=headers)
        case.assertEqual(rejected.status_code, 503, rejected.text)
        case.assertNotIn("quote", rejected.json())
        case.assertNotIn("private", rejected.text)
        case.assertNotIn("SHOP_INFO_ERROR", rejected.text)
        case.assertEqual(cart, shop.get(store + "/cart").json())
        def require_pickup(method, url, **kwargs):
            if url.endswith("/shop/all"):
                return httpx.Response(200, json={"code": 200, "data": {"shops": [
                    {"_id": 12345, "status": 1, "district_id": 1452, "ward_code": "00123"},
                ]}})
            if url.endswith("/fee"):
                if "from_district_id" not in kwargs["json"]:
                    return httpx.Response(400, json={"code": 400, "code_message": "SEND_WARD_IS_INVALID"})
                case.assertEqual(kwargs["json"]["from_district_id"], 1452)
                case.assertEqual(kwargs["json"]["from_ward_code"], "00123")
            return provider(method, url, **kwargs)

        with patch("backend.ghn.httpx.request", require_pickup):
            quoted = shop.post(quote_path, json=address, headers=headers)
        case.assertEqual(quoted.status_code, 200, quoted.text)
        quoted_address = provider.calls[-1][-1]["to_address_v2"]
        case.assertEqual(quoted_address, "10 Nguyễn Văn Linh, Phường Hải Châu, Đà Nẵng")
        case.assertEqual(quoted.json()["total"], 171800)
        parcel = dict(weight=331, length=22, width=16, height=4)
        case.assertEqual({k: provider.calls[-1][-1][k] for k in parcel}, parcel)
        order = dict(**address, receiver_name="BookHub CI", receiver_phone="0900000000",
                     shipping_method="GHN", expected_total=171800, ghn_quote=quoted.json()["quote"])
        headers["Idempotency-Key"] = "ghn-ci-1"
        for bad in (dict(order, shipping_method="INTERNAL"), dict(order, shipping_fee=0),
                    {k:v for k,v in order.items() if k != "ghn_quote"}):
            case.assertEqual(shop.post(store + "/orders", json=bad, headers=headers).status_code, 422)
        with patch.dict(os.environ, {"BOOKSTORE_GHN_TOKEN":""}):
            edited = shop.patch(product, json=item, headers=headers)
            case.assertEqual(edited.status_code, 200, edited.text)
            case.assertIs(edited.json()["ghn_available"], False)
            unavailable = shop.get(store + "/cart").json()
            case.assertFalse(unavailable["ghn_available"])
            case.assertIsNone(unavailable["total"])
            case.assertEqual(shop.post(quote_path, json=address, headers=headers).status_code, 503)
            case.assertEqual(shop.post(store + "/orders", json=order, headers=headers).status_code, 503)
        case.assertEqual(shop.get(store + "/cart").json()["revision"], cart["revision"])
        wrong = shop.post(store + "/orders", json=dict(order, address_detail="Changed"), headers=headers)
        case.assertEqual(wrong.status_code, 409, wrong.text)
        db.cursor().execute("UPDATE dbo.SAN_PHAM SET KHOI_LUONG_G=430 WHERE MASP='CI-GHN';")
        stale = shop.post(store + "/orders", json=order, headers=headers)
        case.assertEqual(stale.status_code, 409, stale.text)
        case.assertIn("đóng gói", stale.text)
        case.assertEqual(shop.get(store + "/cart").json()["item_count"], 1)
        db.cursor().execute("UPDATE dbo.SAN_PHAM SET KHOI_LUONG_G=231 WHERE MASP='CI-GHN';")
        placed = shop.post(store + "/orders", json=order, headers=headers)
        case.assertEqual(placed.status_code, 201, placed.text)
        db.cursor().execute("UPDATE dbo.SAN_PHAM SET KHOI_LUONG_G=430 WHERE MASP='CI-GHN';")
        replay = shop.post(store + "/orders", json=order, headers=headers)
        case.assertTrue(replay.json()["idempotent_replay"])
        code = placed.json()["order_code"]
        case.assertNotIn("alerts", manager.get("/api/v1/online-orders").json())
        case.assertNotIn("work", warehouse.get("/api/v1/overview/orders").json())
        case.assertEqual(_work(case, manager, "confirm")[code], "CHO_XAC_NHAN")
        case.assertNotIn(code, _work(case, manager))
        overview = manager.get("/api/v1/overview/orders").json()
        filtered = warehouse.get("/api/v1/online-orders?from_overview=true&status=CHO_XAC_NHAN").json()
        case.assertEqual(overview["counts"]["CHO_XAC_NHAN"], filtered["total"])
        case.assertEqual(manager.get("/api/v1/overview/orders?offset=99999").json()["work"]["items"], [])
        db.cursor().execute("UPDATE dbo.DON_HANG_ONLINE SET HAN_GIU=DATEADD(minute,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MADH=?;", code)
        case.assertNotIn(code, _work(case, manager, "confirm"))
        db.cursor().execute("UPDATE dbo.DON_HANG_ONLINE SET HAN_GIU=DATEADD(hour,48,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MADH=?;", code)
        stock = warehouse.get("/api/v1/overview/stock?group=low&limit=50")
        case.assertEqual(stock.status_code, 200, stock.text)
        book = next(row for row in stock.json()["items"] if row["code"] == "CI-GHN")
        case.assertEqual((book["on_hand"], book["available"]), (4, 3))
        stricter = warehouse.get("/api/v1/overview/stock?group=low&threshold=2&limit=50").json()
        case.assertEqual(stricter["threshold"], 2)
        case.assertNotIn("CI-GHN", {row["code"] for row in stricter["items"]})
        case.assertNotIn("CI-PEN", stock.text)
        empty = manager.get("/api/v1/overview/stock?group=out&limit=50").json()
        codes = [item["code"] for item in empty["items"]]
        case.assertIn("CI-OUT", codes)
        case.assertNotIn("CI-HIDDEN", codes)
        case.assertEqual(manager.get("/api/v1/overview/stock?offset=99999").json()["items"], [])
        base = "/api/v1/online-orders/" + code
        create = base + "/ghn?previous_shipment_id=0"
        preview = base + "/ghn/preview?previous_shipment_id=0"
        case.assertEqual(warehouse.post(create).status_code, 409)
        case.assertEqual(warehouse.post(preview).status_code, 409)
        previews = []
        def check_preview(method, url, **kwargs):
            case.assertTrue(url.endswith("/preview"))
            previews.append(kwargs["json"])
            return httpx.Response(200, json={"code": 200, "data": {"order_code": "", "total_fee": 22500}})

        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI"):
            provider.lose_response = status == "DANG_CHUAN_BI"
            response = warehouse.patch(base + "/status", json={"status": status})
            case.assertEqual(response.status_code, 200, response.text)
            if provider.orders:
                case.assertIn("shipment_error", response.json())
            with patch("backend.ghn.httpx.request", check_preview):
                checked = warehouse.post(preview)
            case.assertEqual(checked.json(), {"carrier_fee": 22500})
            current = manager.get(base).json()
            case.assertEqual(current["shipments"], [])
            case.assertEqual(current["header"]["status"], status)
            case.assertNotIn(code, _work(case, manager, "confirm"))
            case.assertEqual(Decimal(str(current["header"]["total"])), 171800)
            if status == "DA_XAC_NHAN":
                case.assertEqual(_work(case, manager)[code], status)
                case.assertFalse(provider.orders)
                case.assertEqual(warehouse.post(create).status_code, 409)
            else:
                case.assertNotIn(code, _work(case, manager))
        case.assertEqual(len(provider.orders), 1)
        case.assertIn("shipment_error", response.json())
        case.assertTrue(current["ghn"]["dispatched"])
        case.assertFalse(current["permissions"]["can_cancel"])
        case.assertEqual(manager.post(base + "/cancel", json={"reason": "Chưa rõ mã vận đơn"}).status_code, 409)
        for invalid in ("DANG_CHUAN_BI", "DANG_GIAO"):
            case.assertEqual(manager.patch(base + "/status", json={"status": invalid}).status_code, 409)
        manual = warehouse.post(base + "/shipments", json={"carrier_name":"Lạc Việt"})
        case.assertEqual(manual.status_code, 404)
        created = warehouse.post(create)
        case.assertEqual(created.status_code, 201, created.text)
        case.assertEqual(len(provider.orders), 1)
        case.assertEqual(provider.calls[-1][-1]["to_address"], quoted_address)
        case.assertEqual(provider.calls[-1][-1]["cod_amount"], 171800)
        case.assertEqual(previews, [provider.calls[-1][-1]] * 2)
        case.assertEqual({k: previews[0][k] for k in parcel}, parcel)
        case.assertEqual(warehouse.post(preview).status_code, 409)
        case.assertEqual(warehouse.post(create).status_code, 409)
        first = created.json()["shipment_id"]
        case.assertEqual(warehouse.patch(base + f"/shipments/{first}/status",
                                        json={"status":"DA_LAY_HANG"}).status_code, 409)
        label = base + f"/ghn/{first}/label"
        with patch("backend.ghn.httpx.request", return_value=httpx.Response(
            200, json={"code": 200, "data": {"token": "print-only"}})) as send:
            result = warehouse.post(label)
            case.assertEqual(result.status_code, 200, result.text)
            case.assertEqual(result.headers["cache-control"], "no-store")
            case.assertEqual(result.json()["url"], "https://dev-online-gateway.ghn.vn/a5/public-api/printA5?token=print-only")
            case.assertEqual(send.call_args.kwargs["json"], {"order_codes": [created.json()["tracking_code"]]})
        cancel = base + "/cancel"
        reason = "Sách bị hỏng khi đóng gói, nhà sách chưa có bản thay thế."
        decision = {"reason": reason, "shipment_id": first}
        case.assertEqual(manager.post(base + f"/ghn/{first}/cancel").status_code, 422)
        case.assertEqual(manager.post(base + f"/ghn/{first}/redeliver").status_code, 422)
        case.assertEqual(warehouse.post(cancel, json=decision).status_code, 403)
        case.assertEqual(manager.post(cancel, json={"reason": reason}).status_code, 409)
        case.assertEqual(manager.post(cancel, json=dict(decision, reason="   ")).status_code, 422)
        case.assertTrue(manager.get(base).json()["permissions"]["can_cancel"])
        case.assertFalse(warehouse.get(base).json()["permissions"]["can_cancel"])
        case.assertFalse(manager.get(base).json()["shipments"][0]["ghn_actions"])

        def reject_cancel(method, url, **kwargs):
            if url.endswith("/cancel"):
                return httpx.Response(200, json={"code": 200, "data": [
                    {"order_code": created.json()["tracking_code"], "result": False}]})
            return provider(method, url, **kwargs)

        with patch("backend.ghn.httpx.request", reject_cancel):
            case.assertEqual(manager.post(cancel, json=decision).status_code, 409)
        refused = manager.get(base).json()
        case.assertTrue(refused["permissions"]["can_cancel"])
        case.assertTrue(refused["header"]["cancellation_refused_at"].endswith("+07:00"))
        case.assertIsNone(warehouse.get(base).json()["header"]["cancellation_refused_at"])
        case.assertIsNone(refused["header"]["cancellation_reason"])
        _queue(case, manager, "cancel", code, expected=0)
        case.assertIsNone(shop.get(store + "/orders/" + code).json()["cancellation_reason"])
        sync = base + f"/ghn/{first}/sync"
        _interrupt_before_post(case, provider, manager, base, decision, code)
        reason, requester = _race_cancellations(case, provider, manager, cancel, decision)
        with patch.object(provider, "status", "ready_to_pick"):
            case.assertEqual(manager.post(sync).json(), {"updated": False, "ghn_status": "ready_to_pick"})
        pending = manager.get(base).json()
        case.assertTrue(pending["header"]["cancellation_pending"])
        case.assertEqual(pending["shipments"][0]["manual_steps"], [])
        case.assertEqual(manager.patch(base + f"/ghn/{first}/staging-status", json={
            "previous_status": "CHO_LAY_HANG", "status": "DA_LAY_HANG"}).status_code, 409)
        case.assertEqual(pending["header"]["cancellation_reason"], reason)
        case.assertIsNotNone(pending["header"]["cancellation_requested_at"])
        case.assertIsNone(pending["header"]["cancellation_refused_at"])
        synced = pending["shipments"][0]["ghn_synced_at"]
        case.assertTrue(synced.endswith("+07:00"))
        recent = _queue(case, manager, "cancel", code, status="DANG_CHUAN_BI", limit=1)
        case.assertEqual(recent["waiting_since"], pending["header"]["cancellation_requested_at"])
        case.assertEqual(recent["ghn_synced_at"], synced)
        _queue(case, manager, "cancel", code, offset=1, limit=1)
        _queue(case, manager, "cancel", code, expected=0, status="DA_HUY")
        _queue(case, manager, "cancel", code, expected=0, end_date="2001-01-01")
        _queue(case, manager, "restock", code, expected=0)
        case.assertEqual(warehouse.get("/api/v1/online-orders?queue=cancel").status_code, 403)
        case.assertEqual(_work(case, manager)[code], "DANG_CHUAN_BI")
        db.cursor().execute("""
            UPDATE dbo.YEU_CAU_HUY_DON SET NGAY_YEU_CAU=DATEADD(minute,-16,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MADH=?;
        """, code)
        case.assertEqual(_work(case, manager)[code], "DANG_CHUAN_BI")
        case.assertLess(_queue(case, manager, "cancel", code)["waiting_since"], recent["waiting_since"])
        case.assertNotIn("work", warehouse.get("/api/v1/overview/orders").json())
        warehouse_header = warehouse.get(base).json()["header"]
        case.assertTrue(warehouse_header["cancellation_pending"])
        case.assertIsNone(warehouse_header["cancellation_reason"])
        case.assertIsNone(warehouse_header["cancellation_requested_at"])
        case.assertFalse(pending["permissions"]["can_cancel"])
        case.assertEqual(warehouse.post(label).status_code, 409)
        case.assertEqual(manager.post(cancel, json=decision).status_code, 409)
        case.assertIsNone(shop.get(store + "/orders/" + code).json()["cancellation_reason"])
        lookup = {"order_code": code, "receiver_phone": order["receiver_phone"]}
        guest = shop.post(store + "/orders/lookup", json=lookup, headers=headers)
        case.assertIsNone(guest.json()["item"]["cancellation_reason"])
        case.assertNotIn(reason, guest.text)
        case.assertIsNone(db.cursor().execute("SELECT LY_DO FROM dbo.vw_LyDoHuyDon WHERE MADH=?", code).fetchone())
        detail = {"order_code": created.json()["tracking_code"], "shop_id": 12345,
                  "client_order_code": "", "status": "cancel", "updated_date": provider.updated}
        for mismatch in ({"shop_id": 54321}, {"order_code": "OTHER"}, {"client_order_code": "OTHER"}):
            invalid = httpx.Response(200, json={"code": 200, "data": {**detail, **mismatch}})
            with patch("backend.ghn.httpx.request", return_value=invalid):
                case.assertEqual(manager.post(sync).status_code, 502)
            case.assertTrue(manager.get(base).json()["header"]["cancellation_pending"])
        case.assertEqual(manager.get(base).json()["shipments"][0]["ghn_synced_at"], synced)
        _race_confirmation(case, provider, shop, manager, sync, created.json())
        transitions = db.cursor().execute("""
            SELECT TRANGTHAI_MOI, NGUOI_CAP_NHAT FROM dbo.LICH_SU_DON_HANG
            WHERE MADH = ? AND TRANGTHAI_MOI IN ('DA_HUY','YEU_CAU_HOAN_TRA');
        """, code).fetchall()
        case.assertEqual([tuple(row) for row in transitions], [("DA_HUY", requester)])
        guest = shop.post(store + "/orders/lookup", json=lookup, headers=headers)
        case.assertEqual(guest.json()["item"]["cancellation_reason"], reason)
        current = manager.get(base).json()
        case.assertEqual(current["header"]["status"], "DA_HUY")
        returned = {"channel": "TRUC_TIEP", "reason": "Khách đề nghị trả sách", "items": [item]}
        case.assertEqual(warehouse.post(base + "/returns", json=returned,
                         headers={"Idempotency-Key": "cancelled"}).status_code, 409)
        case.assertTrue(current["header"]["awaiting_restock"])
        case.assertNotIn(code, _work(case, manager))
        case.assertNotIn(code, _work(case, manager, "confirm"))
        _queue(case, manager, "cancel", code, expected=0)
        _queue(case, manager, "refund", code, expected=0)
        case.assertGreater(_queue(case, manager, "restock", code)["ghn_synced_at"], synced)
        case.assertEqual(current["header"]["payment_status"], "THAT_BAI")
        case.assertFalse(current["permissions"]["can_cancel"])
        case.assertEqual(current["shipments"][0]["ghn_status"], "cancel")
        case.assertEqual(len(current["shipments"][0]["history"]), 2)
        case.assertEqual(sum(url.endswith("/cancel") for _, url, *_ in provider.calls), 1)
        case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 3)
        case.assertEqual(manager.post(cancel, json=decision).status_code, 409)
        inspection = {"action": "restock", "reference": "CI-INSPECTION-PRIVATE"}
        case.assertEqual(manager.post(base + "/reconcile", json=inspection).status_code, 200)
        case.assertEqual(manager.post(base + "/reconcile", json=inspection).status_code, 409)
        case.assertFalse(manager.get(base).json()["header"]["awaiting_restock"])
        _queue(case, manager, "restock", code, expected=0)
        case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 4)
        public = shop.get(store + "/orders/" + code)
        case.assertEqual(public.json()["cancellation_reason"], reason)
        case.assertEqual(public.json()["tracking"]["ghn_status"], "cancel")
        case.assertNotIn("ci_manager", public.text)
        case.assertNotIn(inspection["reference"], public.text)
        case.assertEqual(warehouse.post(create).status_code, 409)
        case.assertEqual(warehouse.post(base + f"/ghn?previous_shipment_id={first}").status_code, 409)
        case.assertEqual(warehouse.post(base + "/ghn/recover").status_code, 409)
        case.assertEqual(warehouse.post(label).status_code, 409)

        # A new checkout and stock issue are the only way to ship these items again.
        customer_code = case._register_and_verify_customer(shop, {
            "full_name": "GHN Delivery Buyer", "email": "ghn-delivery@example.test",
            "phone": "0912345709", "password": secrets.token_hex(16) + "Aa1!",
        }, case._current_storefront_csrf(shop))
        headers["X-CSRF-Token"] = case._current_storefront_csrf(shop)
        case.assertEqual(shop.get(store + "/orders/" + code).json()["cancellation_reason"], reason)
        provider.status = "ready_to_pick"
        headers["Idempotency-Key"] = "ci-ghn-new-order"
        # Three copies for the return, keeping stock available for later scenarios.
        db.cursor().execute("UPDATE dbo.SAN_PHAM SET SLTON=6 WHERE MASP='CI-GHN';")
        cart = shop.post(items, json=dict(item, quantity=3), headers=headers).json()
        address["cart_revision"] = cart["revision"]
        quoted = shop.post(quote_path, json=address, headers=headers)
        order.update(cart_revision=cart["revision"], ghn_quote=quoted.json()["quote"], expected_total=471800)
        placed = shop.post(store + "/orders", json=order, headers=headers)
        case.assertEqual(placed.status_code, 201, placed.text)
        case.assertNotEqual(code, placed.json()["order_code"])
        base = "/api/v1/online-orders/" + placed.json()["order_code"]
        second = _recover_after_sql_failure(case, provider, warehouse, manager, placed.json()["order_code"])
        case.assertEqual(len(provider.orders), 2)
        webhook = store + "/shipping/ghn/webhook"
        event = {"OrderCode":second["tracking_code"], "ShopID":12345, "Status":"delivered"}
        auth = {"X-BookHub-GHN":env["BOOKSTORE_GHN_WEBHOOK_SECRET"]}
        case.assertTrue(manager.get(base).json()["permissions"]["can_cancel"])
        provider.status = "picked"
        stale = manager.post(base + "/cancel", json=dict(decision, shipment_id=second["shipment_id"]))
        case.assertEqual(stale.status_code, 409, stale.text)
        case.assertEqual(sum(url.endswith("/cancel") for _, url, *_ in provider.calls), 1)
        case.assertFalse(manager.get(base).json()["permissions"]["can_cancel"])
        result = shop.post(webhook, json=event, headers=auth)
        case.assertEqual(result.status_code, 200, result.text)
        case.assertFalse(result.json()["updated"])
        current = warehouse.get(base).json()
        case.assertEqual(current["header"]["status"], "DANG_GIAO")
        case.assertEqual(_work(case, manager)[placed.json()["order_code"]], "DANG_GIAO")
        case.assertEqual(warehouse.post(base + "/returns", json=returned,
                         headers={"Idempotency-Key": "too-early"}).status_code, 409)
        case.assertEqual(current["shipments"][0]["status"], "DA_LAY_HANG")
        case.assertEqual(Decimal(str(current["header"]["shipping_fee"])), 21800)
        case.assertEqual(Decimal(str(current["shipments"][0]["shipping_fee"])), 22500)
        provider.status, provider.updated = "delivered", "2026-12-14T10:00:00Z"
        case.assertFalse(shop.post(webhook, json=event, headers=auth).json()["updated"])
        provider.updated = "2026-12-16T10:00:00Z"
        with closing(app.state.online_db_factory()) as conn:
            ghn_tracking.refresh_batch(conn, ghn.require_config(), Event())
        case.assertEqual(warehouse.get(base).json()["header"]["status"], "DA_GIAO")
        case.assertFalse(shop.post(webhook, json=event, headers=auth).json()["updated"])
        final = warehouse.get(base).json()
        case.assertEqual(final["header"]["status"], "DA_GIAO")
        case.assertEqual(_work(case, manager)[placed.json()["order_code"]], "DA_GIAO")
        case.assertEqual(final["header"]["payment_status"], "COD_CHO_THU")
        case.assertEqual(len(final["shipments"][0]["history"]), 3)
        case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 3)
        # A repeat purchase only updates the cart, subject to the current stock.
        reorder = store + "/orders/" + placed.json()["order_code"] + "/reorder"
        case.assertEqual(shop.post(reorder).status_code, 403)
        repeated = shop.post(reorder, headers=headers)
        case.assertEqual(repeated.status_code, 200, repeated.text)
        case.assertEqual(repeated.json()["item_count"], 3)
        case.assertEqual(shop.post(reorder, headers=headers).status_code, 409)
        case.assertEqual(shop.get(store + "/cart").json()["revision"], repeated.json()["revision"])
        case.assertEqual(shop.delete(product, headers=headers).json()["item_count"], 0)
        case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 3)
        from tests.order_support_sql import check_order_support
        with patch.dict(os.environ, {"BOOKSTORE_RETURN_WINDOW_DAYS": "7"}):
            check_order_support(case, shop, manager, warehouse, placed.json()["order_code"], customer_code)

        # Existing open orders have a contractual total, even if the current GHN fee differs.
        db.cursor().execute("""
            EXEC dbo.sp_LuuDiaGioi 'staging',17,10101,N'Đà Nẵng',N'Phường Hải Châu';
            INSERT INTO dbo.DON_HANG_ONLINE
              (MADH,TRANGTHAI,TRANGTHAI_THANH_TOAN,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,
               MAPX,DIA_CHI_GIAO_HANG,PHI_VAN_CHUYEN,MAKH)
            VALUES ('CI-LEGACY','DANG_CHUAN_BI','COD_CHO_THU',N'CI','0900000000',
                    10101,N'Địa chỉ thử nghiệm',15000,?);
            INSERT INTO dbo.CHI_TIET_DON_HANG_ONLINE
              (MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
            VALUES ('CI-LEGACY','CI-GHN',N'GHN test',150000,0,1);
        """, customer_code)
        manager.app.state.online_db_factory = warehouse.app.state.online_db_factory = app.state.online_db_factory
        legacy = "/api/v1/online-orders/CI-LEGACY"
        case.assertEqual(warehouse.post(legacy + "/ghn/prepare").status_code, 403)
        case.assertEqual(warehouse.patch(legacy + "/status", json={"status":"DANG_GIAO"}).status_code, 409)
        with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
            before = len(provider.calls)
            case.assertEqual(manager.post(legacy + "/ghn/prepare").status_code, 409)
            case.assertEqual(len(provider.calls), before)
        prepared = manager.post(legacy + "/ghn/prepare")
        case.assertEqual(prepared.status_code, 200, prepared.text)
        case.assertEqual(prepared.json()["carrier_fee"], 21800)
        case.assertEqual(provider.calls[-1][-1]["weight"], 530)
        case.assertEqual(provider.calls[-1][-1]["cod_value"], 165000)
        case.assertEqual(manager.post(legacy + "/ghn/prepare").status_code, 409)
        kept = manager.get(legacy).json()
        case.assertTrue(kept["ghn"]["ready"])
        case.assertEqual(Decimal(str(kept["header"]["total"])), 165000)
        case.assertEqual(kept["shipments"], [])
        case.assertNotIn("CI-LEGACY", _work(case, manager))
        case.assertEqual(manager.get("/api/v1/online-orders?keyword=CI-LEGACY").json()["total"], 1)
        overview_filter = "/api/v1/online-orders?keyword=CI-LEGACY&from_overview=true"
        case.assertEqual(manager.get(overview_filter).json()["total"], 0)
        # Old orders remain eligible regardless of checkout origin or age.
        db.cursor().execute("""
            UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI='DANG_GIAO', NGAYDAT='2020-01-01'
            WHERE MADH='CI-LEGACY';
            INSERT INTO dbo.VAN_DON (MADH,DON_VI_VAN_CHUYEN,MA_VAN_DON,TRANGTHAI)
            VALUES ('CI-LEGACY',N'Vận chuyển nội bộ','CI-OLD','DANG_GIAO');
        """)
        case.assertEqual(_work(case, manager)["CI-LEGACY"], "DANG_GIAO")
        case.assertEqual(manager.get(overview_filter).json()["total"], 1)
        db.cursor().execute("""
            INSERT INTO dbo.VAN_DON (MADH,DON_VI_VAN_CHUYEN,MA_VAN_DON,TRANGTHAI)
            VALUES ('CI-LEGACY',N'Vận chuyển nội bộ','   ','DANG_GIAO');
        """)
        case.assertNotIn("CI-LEGACY", _work(case, manager))
        case.assertEqual(manager.get(overview_filter).json()["total"], 0)
        case.assertEqual(manager.get("/api/v1/online-orders?keyword=CI-LEGACY").json()["total"], 1)

        # A v3 selection must survive quote, purchase, retry and dispatch unchanged.
        from tests.test_ghn_hue import HueGhn
        hue = HueGhn()
        hue.extra_wards = [(326, "Phường Vỹ Dạ")]
        with patch.dict(os.environ, ghn_settings()), patch("backend.ghn.httpx.request", hue):
            headers = {"X-CSRF-Token": case._current_storefront_csrf(shop), "Idempotency-Key": "ci-hue"}
            cart = shop.post(items, json=item, headers=headers).json()
            city, = shop.get(store + "/shipping/ghn/provinces").json()["provinces"]
            case.assertEqual(city, {"name": "Huế", "_id": 1234})
            wards = shop.get(store + "/shipping/ghn/wards", params={"province_id": city["_id"]}).json()["wards"]
            case.assertEqual([item["_id"] for item in wards], [321, 322, 323, 326])
            destination = dict(province_id=city["_id"], ward_id=wards[0]["_id"], payment_method="COD",
                               address_detail="16 Lê Lợi, Phường Thuận Hóa, Thành phố Huế", cart_revision=cart["revision"])
            invalid = shop.post(quote_path, json=dict(destination, ward_id=325), headers=headers)
            case.assertEqual(invalid.status_code, 422)
            case.assertFalse(hue.fees)
            for ward in wards[1:3]:
                supported = dict(destination, ward_id=ward["_id"], address_detail="Địa chỉ kiểm thử")
                direct = shop.post(quote_path, json=supported, headers=headers)
                case.assertEqual(direct.status_code, 200, direct.text)
                case.assertEqual(hue.fees[-1]["to_ward_id_v2"], ward["_id"])
                case.assertTrue(hue.fees[-1]["to_address_v2"].endswith(ward["name"] + ", Huế"))
            rejected = shop.post(quote_path, json=destination, headers=headers)
            case.assertEqual(rejected.status_code, 422, rejected.text)
            case.assertNotIn("quote", rejected.json())
            case.assertNotIn("ghn_areas", rejected.json())
            case.assertEqual(shop.get(store + "/cart").json()["revision"], cart["revision"])
            hue.reject = False
            offer = shop.post(quote_path, json=destination, headers=headers)
            case.assertEqual(offer.status_code, 200, offer.text)
            case.assertEqual(offer.json()["total"], 176000)
            order = dict(destination, receiver_name="BookHub CI", receiver_phone="0900000000",
                         expected_total=176000, ghn_quote=offer.json()["quote"])
            changed = shop.post(store + "/orders", json=dict(order, ward_id=322), headers=headers)
            case.assertEqual(changed.status_code, 409)
            placed = shop.post(store + "/orders", json=order, headers=headers)
            case.assertEqual(placed.status_code, 201, placed.text)
            code = placed.json()["order_code"]
            replay = shop.post(store + "/orders", json=order, headers=headers)
            case.assertTrue(replay.json()["idempotent_replay"])
            case.assertEqual(replay.json()["order_code"], code)
            row = db.cursor().execute("""
                SELECT DG.MATT, DG.MAPX, DG.TENTT, DG.TENPX, dbo.fn_MoiTruongGHN(),
                       D.DIA_CHI_GIAO_HANG
                FROM dbo.GHN_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX = D.MAPX WHERE G.MADH = ?;
            """, code).fetchone()
            case.assertEqual(tuple(row), (1234, 321, "Huế", "Phường Thuận Hóa", "staging", "16 Lê Lợi"))
            base = "/api/v1/online-orders/" + code
            receiver = shop.get(store + "/orders/" + code).json()["receiver"]
            header = warehouse.get(base).json()["header"]
            for field in ("province_id", "ward_id", "province", "ward", "address"):
                case.assertEqual(header[field], receiver[field])
            case.assertEqual(header["address"], "16 Lê Lợi")
            case.assertNotIn("district", header)
            for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI"):
                response = warehouse.patch(base + "/status", json={"status": status})
                case.assertEqual(response.status_code, 200, response.text)
            case.assertIn("shipment", response.json(), response.text)
            shipment, = hue.shipments
            case.assertIs(shipment["is_new_to_address"], True)
            case.assertNotIn("to_district_name", shipment)
            case.assertEqual(shipment["to_ward_name"], "Phường Thuận Hóa")
            case.assertEqual(shipment["to_province_name"], "Huế")
            case.assertEqual(shipment["to_address"], "16 Lê Lợi, Phường Thuận Hóa, Huế")
            case.assertEqual(shipment["to_address"], hue.fees[-1]["to_address_v2"])
            case.assertEqual(shipment["cod_amount"], 176000)
            _manual_delivery(case, app, shop, warehouse, manager, code, response.json()["shipment"])

            # The second quote must use the same two-level address as the eventual carrier request.
            headers["Idempotency-Key"] = "ci-hue-preview"
            hue.reject = True
            hue.rejected_wards = {326}
            hue.reject_preview = True
            hue.accept_preview_text = "Số 20 Lâm Hoằng, Phường Vỹ Dạ, Thành phố Huế"
            cart = shop.post(items, json=item, headers=headers).json()
            destination = dict(province_id=1234, ward_id=326, address_detail="20 Lâm Hoằng", payment_method="COD",
                               cart_revision=cart["revision"])
            rejected = shop.post(quote_path, json=destination, headers=headers)
            case.assertEqual(rejected.status_code, 422, rejected.text)
            case.assertFalse(hue.previews)
            buyer = dict(receiver_name="BookHub CI", receiver_phone="0900000000")
            preview = dict(buyer, ticket=rejected.json()["detail"]["preview_ticket"])
            offer = shop.post(quote_path, json=dict(destination, preview=preview), headers=headers)
            case.assertEqual(offer.status_code, 200, offer.text)
            order = dict(destination, **buyer, expected_total=176000, ghn_quote=offer.json()["quote"])
            placed = shop.post(store + "/orders", json=order, headers=headers)
            case.assertEqual(placed.status_code, 201, placed.text)
            base = "/api/v1/online-orders/" + placed.json()["order_code"]
            case.assertEqual(warehouse.get(base).json()["header"]["ward_id"], 326)
            for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI"):
                response = warehouse.patch(base + "/status", json={"status": status})
                case.assertEqual(response.status_code, 200, response.text)
            case.assertEqual(len(hue.shipments), 2)
            case.assertIn("shipment", response.json(), response.text)
            shipment = hue.shipments[-1].copy()
            case.assertTrue(shipment.pop("client_order_code"))
            case.assertEqual(shipment, hue.previews[-1])
            case.assertEqual(shipment["to_address"], hue.accept_preview_text)
            case.assertEqual(shipment["to_province_name"], "Huế")
            case.assertEqual(shipment["to_ward_name"], "Phường Vỹ Dạ")

            # A previous staging exercise left a local status ahead of the actual shipment.
            active = response.json()["shipment"]
            prefix = base + "/ghn/" + str(active["shipment_id"])
            case.assertEqual(manager.post(prefix + "/simulate", json={"status":"DA_LAY_HANG"}).status_code, 422)
            case.assertNotIn("simulation_steps", manager.get(base).json()["shipments"][0])
            db.cursor().execute("""
                UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI='DANG_GIAO' WHERE MADH=?;
                UPDATE dbo.VAN_DON SET TRANGTHAI='DA_LAY_HANG' WHERE MAVD=?;
                INSERT dbo.LICH_SU_VAN_DON(MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT)
                VALUES (?, 'DA_LAY_HANG', N'Thử nghiệm cũ', N'BookHub · mô phỏng staging');
            """, placed.json()["order_code"], active["shipment_id"], active["shipment_id"])
            with closing(app.state.online_db_factory()) as conn:
                pending = ghn_tracking.pending_shipments(conn, ghn.require_config(), 0, 100)
                case.assertIn(active["tracking_code"], [r[1] for r in pending])
            provider = FakeGhn()
            provider.orders[hue.shipments[-1]["client_order_code"]] = active["tracking_code"]
            commands = []

            def carrier(method, url, **kwargs):
                if "/switch-status/" in url:
                    case.assertEqual(method, "POST")
                    case.assertEqual(kwargs["json"], {"order_codes":[active["tracking_code"]]})
                    commands.append(url.rsplit("/", 1)[1])
                    return httpx.Response(200, json={"code":200, "data":[
                        {"order_code":active["tracking_code"], "result":True}]})
                return provider(method, url, **kwargs)

            with patch("backend.ghn.httpx.request", carrier):
                response = manager.post(prefix + "/sync")
                case.assertEqual(response.status_code, 200, response.text)
                current = manager.get(base).json()
                case.assertEqual(current["header"]["status"], "DANG_CHUAN_BI")
                case.assertEqual(current["shipments"][0]["status"], "CHO_LAY_HANG")
                case.assertEqual(current["shipments"][0]["ghn_actions"], [])
                case.assertTrue(current["permissions"]["can_cancel"])
                case.assertEqual(manager.post(prefix + "/return").status_code, 409)
                provider.status, provider.updated = "waiting_to_return", "2026-12-16T12:00:00Z"
                auth = {"X-BookHub-GHN": os.environ["BOOKSTORE_GHN_WEBHOOK_SECRET"]}
                event["OrderCode"] = active["tracking_code"]
                case.assertTrue(shop.post(webhook, json=event, headers=auth).json()["updated"])
                current = manager.get(base).json()
                case.assertEqual(current["shipments"][0]["ghn_actions"], ["return"])
                _queue(case, manager, "failed", placed.json()["order_code"])
                case.assertFalse(current["permissions"]["can_cancel"])
                case.assertEqual(warehouse.get(base).json()["shipments"][0]["ghn_actions"], [])
                case.assertEqual(manager.post(prefix + "/redeliver").status_code, 422)
                case.assertEqual(warehouse.post(prefix + "/return").status_code, 403)
                result = manager.post(prefix + "/return")
                case.assertEqual(result.status_code, 200, result.text)
                case.assertTrue(result.json()["accepted"])
                case.assertFalse(result.json()["updated"])
                case.assertEqual(commands, ["return"])
                case.assertEqual(manager.get(base).json()["shipments"][0]["ghn_status"], "waiting_to_return")
                provider.status, provider.updated = "returned", "2026-12-17T12:00:00Z"
                case.assertTrue(manager.post(prefix + "/sync").json()["updated"])
                current = manager.get(base).json()
                case.assertEqual(current["header"]["status"], "YEU_CAU_HOAN_TRA")
                _queue(case, manager, "failed", placed.json()["order_code"], expected=0)
                case.assertEqual(current["header"]["payment_status"], "COD_CHO_THU")
                case.assertEqual(current["shipments"][0]["ghn_actions"], [])
                case.assertEqual(len(hue.shipments), 2)

            # A failed staging delivery goes through inspection, without automatic restock.
            hue.reject_preview = False
            headers["Idempotency-Key"] = "ci-hue-return"
            cart = shop.post(items, json=item, headers=headers).json()
            destination = dict(destination, ward_id=321, address_detail="16 Lê Lợi", cart_revision=cart["revision"])
            offer = shop.post(quote_path, json=destination, headers=headers)
            order = dict(destination, **buyer, expected_total=176000, ghn_quote=offer.json()["quote"])
            placed = shop.post(store + "/orders", json=order, headers=headers)
            case.assertEqual(placed.status_code, 201, placed.text)
            base = "/api/v1/online-orders/" + placed.json()["order_code"]
            for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI"):
                response = warehouse.patch(base + "/status", json={"status": status})
                case.assertEqual(response.status_code, 200, response.text)
            path = base + "/ghn/" + str(response.json()["shipment"]["shipment_id"]) + "/staging-status"
            stock = "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'"
            before = db.cursor().execute(stock).fetchone()[0]
            previous = "CHO_LAY_HANG"
            for status in ("DA_LAY_HANG", "DANG_GIAO", "GIAO_THAT_BAI", "DA_HOAN_VE"):
                response = manager.patch(path, json={"previous_status": previous, "status": status})
                case.assertEqual(response.status_code, 200, response.text)
                previous = status
            returned = manager.get(base).json()
            case.assertEqual(returned["header"]["status"], "YEU_CAU_HOAN_TRA")
            case.assertTrue(returned["permissions"]["can_cancel"])
            case.assertEqual(returned["shipments"][0]["manual_steps"], [])
            case.assertEqual(db.cursor().execute(stock).fetchone()[0], before)


def check_internal_shipping(case, app):
    """Only the address catalog is available. Exercise the Shop and real staff SQL roles."""
    store = "/api/v1/storefront"
    orders = "/api/v1/online-orders"
    settings = orders + "/settings/internal-shipping"
    case.database.cursor().execute("""
        INSERT INTO dbo.SAN_PHAM (MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE)
        VALUES ('CI-FLAT', N'Giao nội bộ', N'Cuốn', 150000, 5, 0, 1);
    """)
    provider = FakeGhn()

    def catalog_only(method, url, **kwargs):
        case.assertTrue(url.endswith(("/province/all", "/ward/all-by-province-id")), url)
        return provider(method, url, **kwargs)

    with (patch.dict(os.environ, ghn_settings()), patch("backend.ghn.httpx.request", catalog_only),
          TestClient(app) as shop, TestClient(case._staff_app("admin", "Admin")) as admin,
          TestClient(case._staff_app("ci_warehouse", "Nhân viên kho")) as warehouse,
          TestClient(case._staff_app("ci_manager", "Quản lý")) as manager):
        manager.app.state.online_db_factory = app.state.online_db_factory
        case.assertEqual(admin.get(settings).json(), {"available": True, "enabled": False, "fee": 30000})
        on = {"enabled": True, "fee": 24000}
        for client in (warehouse, manager):
            case.assertEqual(client.put(settings, json=on).status_code, 403)
        with patch.dict(os.environ, {"BOOKSTORE_GHN_ENV": "production"}):
            case.assertFalse(admin.get(settings).json()["available"])
            case.assertEqual(admin.put(settings, json=on).status_code, 403)
        case.assertEqual(admin.put(settings, json=dict(on, fee=-1)).status_code, 422)
        case.assertEqual(admin.put(settings, json=on).status_code, 200)
        case.assertTrue(admin.get(settings).json()["enabled"])
        headers = {"X-CSRF-Token": case._current_storefront_csrf(shop)}
        cart = shop.post(store + "/cart/items", json={"product_code": "CI-FLAT", "quantity": 3},
                         headers=headers).json()
        case.assertEqual(cart["internal_shipping_fee"], on["fee"])
        address = dict(province_id=17, ward_id=10101, address_detail="10 Nguyễn Văn Linh",
                       payment_method="COD", cart_revision=cart["revision"])
        quote = shop.post(store + "/shipping/ghn/quote", json=address, headers=headers).json()
        case.assertEqual((quote["shipping_fee"], quote["total"]), (24000, 474000))
        order = dict(address, receiver_name="BookHub CI", receiver_phone="0900000000",
                     shipping_method=quote["shipping_method"], expected_total=474000, ghn_quote=quote["quote"])
        headers["Idempotency-Key"] = "ci-flat"
        case.assertEqual(admin.put(settings, json=dict(on, fee=31000)).status_code, 200)
        case.assertEqual(shop.post(store + "/orders", json=order, headers=headers).status_code, 409)
        case.assertEqual(admin.put(settings, json=on).status_code, 200)
        placed = shop.post(store + "/orders", json=order, headers=headers)
        case.assertEqual(placed.status_code, 201, placed.text)
        code = placed.json()["order_code"]
        case.assertEqual(admin.put(settings, json=dict(on, enabled=False)).status_code, 200)
        case.assertNotIn("internal_shipping_fee", shop.get(store + "/cart").json())
        case.assertTrue(shop.post(store + "/orders", json=order, headers=headers).json()["idempotent_replay"])
        base = orders + "/" + code
        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO"):
            if status == "DANG_GIAO":
                case.assertEqual(manager.post(base + "/ghn/prepare").status_code, 409)
            response = warehouse.patch(base + "/status", json={"status": status})
            case.assertEqual(response.status_code, 200, response.text)
        case.assertEqual(warehouse.patch(base + "/status", json={"status": "DANG_GIAO"}).status_code, 409)
        detail = warehouse.get(base).json()
        case.assertIsNone(detail["ghn"])
        case.assertTrue(detail["internal_shipping"])
        shipment, = detail["shipments"]
        case.assertEqual(shipment["tracking_code"], "NB-" + code)
        case.assertEqual(case.database.cursor().execute(
            "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-FLAT'").fetchval(), 2)
        for status in ("DANG_GIAO", "GIAO_THANH_CONG"):
            response = warehouse.patch(base + f"/shipments/{shipment['id']}/status", json={"status": status})
            case.assertEqual(response.status_code, 200, response.text)
        with patch.object(ghn, "request", side_effect=AssertionError("Unexpected carrier call")) as network:
            _internal_returns(case, shop, warehouse, manager, base, code)
            network.assert_not_called()


def _internal_returns(case, shop, warehouse, manager, base, code):
    from tests.order_support_sql import _race

    def approved(key):
        created = warehouse.post(base + "/returns", headers={"Idempotency-Key": key}, json={
            "reason": "Rách bìa", "channel": "DIEN_THOAI", "items": [{"product_code": "CI-FLAT", "quantity": 3}],
        })
        case.assertEqual(created.status_code, 200, created.text)
        path = base + "/returns/" + str(created.json()["id"])
        review = manager.post(path + "/review", json={"status": "CHO_NHAN_HANG"})
        case.assertEqual(review.status_code, 200, review.text)
        case.assertTrue(warehouse.get(base).json()["returns"]["requests"][0]["internal_shipping"])
        return path

    def create(path):
        result = warehouse.post(path + "/ghn/preview")
        case.assertEqual(result.status_code, 200, result.text)
        quote = result.json()
        case.assertTrue(quote["internal_shipping"])
        case.assertEqual((quote["carrier_fee"], quote["insurance_value"]), (24000, 450000))
        body = {k: quote[k] for k in ("signature", "expires", "carrier_fee")}
        case.assertEqual(manager.post(path + "/ghn", json=dict(body, confirm_ghn=True)).status_code, 409)
        body["confirm_internal"] = True
        case.assertEqual(manager.post(path + "/ghn", json=dict(body, carrier_fee=0)).status_code, 409)
        created = warehouse.post(path + "/ghn", json=body)
        case.assertEqual(created.status_code, 201, created.text)
        case.assertEqual(manager.post(path + "/ghn", json=body).status_code, 409)
        return created.json()["tracking_code"]

    path = approved("local-pickup")
    with patch.dict(os.environ, BOOKSTORE_GHN_ENV="production"):
        case.assertEqual(manager.post(path + "/ghn/preview").status_code, 409)
    tracking = create(path)
    case.assertEqual(tracking, f"NB-TRA-{code}-{path.split('/')[-1]}")
    case.assertEqual(manager.post(path + "/ghn/sync").status_code, 409)
    case.assertEqual(manager.post(path + "/ghn/recover").status_code, 409)
    case.assertEqual(warehouse.post(path + "/receipt", json={"method": "TAI_QUAY"}).status_code, 409)
    with closing(shop.app.state.online_db_factory()) as conn:
        case.assertNotIn(tracking, [row[1] for row in ghn_tracking.pending_pickups(conn, ghn.require_config(), 0, 100)])
    callback = shop.post("/api/v1/storefront/shipping/ghn/webhook",
                         headers={"X-BookHub-GHN": os.environ["BOOKSTORE_GHN_WEBHOOK_SECRET"]},
                         json={"OrderCode": tracking, "ShopID": 12345})
    case.assertEqual(callback.json(), {"updated": False})
    step = path + "/internal/status"
    with patch.dict(os.environ, BOOKSTORE_GHN_ENV="production"):
        case.assertEqual(manager.post(step, json={"status": "picked"}).status_code, 409)
    case.assertEqual(warehouse.post(step, json={"status": "delivered"}).status_code, 409)
    results = _race(lambda: warehouse.post(step, json={"status": "picked"}),
                    lambda: manager.post(step, json={"status": "picked"}))
    case.assertCountEqual([r.status_code for r in results], [200, 409])
    case.assertEqual(manager.post(step, json={"status": "cancel"}).status_code, 409)
    for status in ("delivering", "delivered"):
        result = warehouse.post(step, json={"status": status})
        case.assertEqual(result.status_code, 200, result.text)
    pickup = manager.get(base).json()["returns"]["requests"][0]["pickup"]
    case.assertEqual((pickup["ghn_status"], pickup["shipping_fee"]), ("delivered", 24000))

    check = base + "/returns/inspect"
    pay = base + "/returns/refund"
    item = dict(product_code="CI-FLAT", quantity=3, damaged=1)
    form = dict(items=[item], confirmed=True, note="Kho thử nghiệm")
    refund = dict(amount=474000, method="NOI_BO", reference="NB-HOAN-CI", confirmed=True)
    case.assertEqual(manager.post(pay, json=refund).status_code, 409)
    case.assertEqual(warehouse.post(check, json=dict(form, items=[dict(item, quantity=2)])).status_code, 409)
    case.assertEqual(warehouse.post(check, json=dict(form, items=[dict(item, damaged=4)])).status_code, 422)
    case.assertEqual(manager.get(base).json()["header"]["status"], "CHO_KIEM_NHAN")
    _queue(case, manager, "restock", code)
    results = _race(lambda: warehouse.post(check, json=form), lambda: manager.post(check, json=form))
    case.assertCountEqual([r.status_code for r in results], [200, 409])
    case.assertEqual(manager.get(base).json()["header"]["status"], "CHO_DOI_SOAT_COD")
    case.assertEqual(manager.post(pay, json=refund).status_code, 409)
    case.assertEqual(manager.post(base + "/cod-collected").status_code, 200)
    _queue(case, manager, "refund", code)
    case.assertEqual(warehouse.post(pay, json=refund).status_code, 403)
    case.assertEqual(manager.post(pay, json=dict(refund, amount=450000)).status_code, 409)
    case.assertEqual(manager.post(pay, json=dict(refund, method="TIEN_MAT")).status_code, 409)
    case.assertEqual(manager.post(pay, json=refund).status_code, 200)
    case.assertEqual(manager.post(pay, json=refund).status_code, 409)
    _queue(case, manager, "refund", code, expected=0)
    final = manager.get(base).json()
    case.assertEqual(final["shipments"][0]["tracking_code"], "NB-" + code)
    case.assertEqual(final["header"]["status"], "DA_HOAN_TIEN")
    case.assertEqual(final["header"]["payment_status"], "DA_HOAN_TIEN")
    case.assertEqual(final["returns"]["refund"]["amount"], 474000)
    case.assertEqual(case.database.cursor().execute(
        "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-FLAT'").fetchval(), 4)
    case.assertEqual(case.database.cursor().execute(
        "SELECT SUM(SL_NHAP) FROM dbo.vw_BienDongKho WHERE CHUNG_TU=?", code).fetchval(), 2)
