"""End-to-end GHN scenario on disposable SQL Server, with only the carrier HTTP call mocked."""
import os
from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient

from tests.test_ghn import FakeGhn, ghn_settings


def check_ghn(case, app, execute_file):
    db = case.database
    execute_file(db, "database/upgrade_ghn.sql")
    db.cursor().execute("""
        INSERT INTO dbo.SAN_PHAM (MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE)
        VALUES ('CI-GHN', N'GHN test', N'Cuốn', 150000, 4, 0, 1);
    """)
    provider = FakeGhn()
    env = ghn_settings()
    with (patch.dict(os.environ, env), patch("backend.ghn.httpx.request", provider),
          TestClient(app) as shop,
          TestClient(case._staff_app("ci_warehouse", "Nhân viên kho")) as warehouse,
          TestClient(case._staff_app("ci_manager", "Quản lý")) as manager):
        store = "/api/v1/storefront"
        headers = {"X-CSRF-Token": case._current_storefront_csrf(shop)}
        added = shop.post(store + "/cart/items", json={"product_code":"CI-GHN", "quantity":1}, headers=headers)
        case.assertEqual(added.status_code, 200, added.text)
        cart = shop.get(store + "/cart").json()
        case.assertTrue(cart["ghn_available"])
        address = dict(province_code="48", commune_code="20242", address_detail="10 Nguyễn Văn Linh",
                       payment_method="COD", cart_revision=cart["revision"])
        quote_path = store + "/shipping/ghn/quote"
        case.assertEqual(shop.post(quote_path, json=address).status_code, 403)
        quoted = shop.post(quote_path, json=address, headers=headers)
        case.assertEqual(quoted.status_code, 200, quoted.text)
        case.assertEqual(quoted.json()["total"], 171800)
        order = dict(**address, receiver_name="BookHub CI", receiver_phone="0900000000",
                     shipping_method="GHN", expected_total=171800, ghn_quote=quoted.json()["quote"])
        headers["Idempotency-Key"] = "ghn-ci-1"
        wrong = shop.post(store + "/orders", json=dict(order, address_detail="Changed"), headers=headers)
        case.assertEqual(wrong.status_code, 409, wrong.text)
        placed = shop.post(store + "/orders", json=order, headers=headers)
        case.assertEqual(placed.status_code, 201, placed.text)
        replay = shop.post(store + "/orders", json=order, headers=headers)
        case.assertTrue(replay.json()["idempotent_replay"])
        code = placed.json()["order_code"]
        base = "/api/v1/online-orders/" + code
        create = base + "/ghn?previous_shipment_id=0"
        case.assertEqual(warehouse.post(create).status_code, 409)
        for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI", "DANG_GIAO"):
            response = warehouse.patch(base + "/status", json={"status":status})
            case.assertEqual(response.status_code, 200, response.text)
        manual = warehouse.post(base + "/shipments", json={"carrier_name":"Lạc Việt"})
        case.assertEqual(manual.status_code, 409)
        provider.lose_response = True
        case.assertEqual(warehouse.post(create).status_code, 502)
        created = warehouse.post(create)
        case.assertEqual(created.status_code, 201, created.text)
        case.assertEqual(len(provider.orders), 1)
        case.assertEqual(provider.calls[-1][-1]["cod_amount"], 171800)
        case.assertEqual(warehouse.post(create).status_code, 409)
        first = created.json()["shipment_id"]
        case.assertEqual(warehouse.patch(base + f"/shipments/{first}/status",
                                        json={"status":"DA_LAY_HANG"}).status_code, 409)
        cancel = base + f"/ghn/{first}/cancel"
        case.assertEqual(warehouse.post(cancel).status_code, 403)
        cancelled = manager.post(cancel)
        case.assertEqual(cancelled.status_code, 200, cancelled.text)
        case.assertEqual(manager.get(base).json()["header"]["status"], "YEU_CAU_HOAN_TRA")
        checked = manager.post(base + "/reconcile", json={"action":"redeliver", "reference":"CI-GHN-1"})
        case.assertEqual(checked.status_code, 200, checked.text)
        case.assertEqual(warehouse.post(create).status_code, 409)
        second = warehouse.post(base + f"/ghn?previous_shipment_id={first}")
        case.assertEqual(second.status_code, 201, second.text)
        case.assertEqual(len(provider.orders), 2)
        execute_file(db, "database/upgrade_ghn.sql")
        webhook = store + "/shipping/ghn/webhook"
        event = {"OrderCode":second.json()["tracking_code"], "ShopID":12345, "Status":"delivered"}
        auth = {"X-BookHub-GHN":env["BOOKSTORE_GHN_WEBHOOK_SECRET"]}
        provider.status = "picked"
        for expected in (True, False):
            result = shop.post(webhook, json=event, headers=auth)
            case.assertEqual(result.status_code, 200, result.text)
            case.assertEqual(result.json()["updated"], expected)
        current = warehouse.get(base).json()
        case.assertEqual(current["header"]["status"], "DANG_GIAO")
        case.assertEqual(current["shipments"][0]["status"], "DA_LAY_HANG")
        case.assertEqual(Decimal(str(current["header"]["shipping_fee"])), 21800)
        case.assertEqual(Decimal(str(current["shipments"][0]["shipping_fee"])), 22500)
        provider.status, provider.updated = "delivered", "2026-12-14T10:00:00Z"
        case.assertFalse(shop.post(webhook, json=event, headers=auth).json()["updated"])
        provider.updated = "2026-12-16T10:00:00Z"
        sync = warehouse.post(base + "/ghn/" + str(second.json()["shipment_id"]) + "/sync")
        case.assertEqual(sync.status_code, 200, sync.text)
        case.assertTrue(sync.json()["updated"])
        case.assertFalse(shop.post(webhook, json=event, headers=auth).json()["updated"])
        final = warehouse.get(base).json()
        case.assertEqual(final["header"]["status"], "DA_GIAO")
        case.assertEqual(final["header"]["payment_status"], "COD_CHO_THU")
        case.assertEqual(len(final["shipments"][0]["history"]), 3)
        case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 3)
