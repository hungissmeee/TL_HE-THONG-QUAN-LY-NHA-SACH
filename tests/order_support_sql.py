"""Account chat and staff-assisted returns on a delivered three-copy order."""
import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import patch

from fastapi.testclient import TestClient


def _race(left, right):
    gate = Barrier(2, timeout=15)

    def invoke(call):
        gate.wait()
        return call()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(invoke, call) for call in (left, right)]
        return [f.result(timeout=30) for f in futures]


def check_order_support(case, shop, manager, warehouse, code, customer_code):
    from tests.ghn_sql import _queue, _race_customer_and_worker
    db = case.database
    base = "/api/v1/online-orders/" + code
    owner = "/api/v1/storefront/orders/" + code
    chat = "/api/v1/storefront/chat/messages"
    inbox = "/api/v1/chat/conversations"
    thread = inbox + "/" + customer_code + "/messages"
    csrf = {"X-CSRF-Token": case._current_storefront_csrf(shop)}
    message = {"text": "Hai cuốn sách bị rách bìa.", "client_id": "a" * 32}
    line = {"product_code": "CI-GHN", "quantity": 2}
    form = {"channel": "CHAT", "reason": "Rách bìa", "items": [line]}

    def create(key, client=warehouse, **changes):
        return client.post(base + "/returns", json=dict(form, **changes), headers={"Idempotency-Key": key})

    case.assertEqual(create("contact").status_code, 409)
    # A newer shipment missing its code cannot inherit delivery evidence.
    db.cursor().execute("""
        INSERT dbo.VAN_DON (MADH, DON_VI_VAN_CHUYEN, TRANGTHAI, NGAY_GIAO_THANH_CONG)
        VALUES (?, N'CI missing tracking', 'GIAO_THANH_CONG', SYSUTCDATETIME());
    """, code)
    try:
        case.assertEqual(create("missing", channel="TRUC_TIEP").status_code, 409)
        case.assertIn("vận đơn", shop.get(owner).json()["returns"]["blocked"])
    finally:
        db.cursor().execute("DELETE dbo.VAN_DON WHERE MADH=? AND DON_VI_VAN_CHUYEN=N'CI missing tracking'", code)
    with closing(shop.app.state.online_db_factory()) as connection:
        perms = connection.cursor().execute("""
            SELECT HAS_PERMS_BY_NAME('dbo.sp_LapYeuCauTraHangOnline', 'OBJECT', 'EXECUTE'),
                   HAS_PERMS_BY_NAME('dbo.sp_DuyetTraHangOnline', 'OBJECT', 'EXECUTE'),
                   HAS_PERMS_BY_NAME('dbo.YEU_CAU_TRA_HANG_ONLINE', 'OBJECT', 'UPDATE'),
                   HAS_PERMS_BY_NAME('dbo.vw_HopThuHoTro', 'OBJECT', 'SELECT'),
                   HAS_PERMS_BY_NAME('dbo.vw_TinNhanHoTroNoiBo', 'OBJECT', 'SELECT'),
                   HAS_PERMS_BY_NAME('dbo.TIN_NHAN_HO_TRO', 'OBJECT', 'INSERT')
        """).fetchone()
        case.assertFalse(any(perms))
    case.assertEqual(shop.post(owner + "/returns", json=form, headers=csrf).status_code, 404)
    case.assertEqual(shop.post(chat, json=message).status_code, 403)
    case.assertEqual(shop.post(chat, json=dict(message, sender="staff"), headers=csrf).status_code, 422)
    sent = shop.post(chat, json=message, headers=csrf)
    case.assertEqual(sent.status_code, 200, sent.text)
    case.assertEqual(shop.post(chat, json=message, headers=csrf).json(), sent.json())
    case.assertEqual(shop.post(chat, json=dict(message, text="Khác"), headers=csrf).status_code, 409)
    for staff in (warehouse, manager):
        conversations = staff.get(inbox, params={"pending": True}).json()
        case.assertEqual(conversations["pending"], 1)
        case.assertEqual(conversations["items"][0]["customer_code"], customer_code)
        case.assertNotIn("employee_code", conversations["items"][0])
    case.assertEqual(shop.get(owner + "/messages").status_code, 404)
    case.assertEqual(warehouse.get(base + "/messages").status_code, 404)
    case.assertEqual(shop.get(chat, params={"before": 5, "after": 1}).status_code, 422)
    case.assertEqual(warehouse.get(thread).json()["items"][0]["sender"], "customer")
    case.assertEqual(manager.get(base).json()["returns"]["requests"], [])
    answer = {"text": "Nhà sách đã tiếp nhận thông tin.", "client_id": "b" * 32}
    case.assertEqual(warehouse.post(thread, json=dict(answer, employee_code="ci_manager")).status_code, 422)
    replied = warehouse.post(thread, json=answer)
    case.assertEqual(replied.status_code, 200, replied.text)
    case.assertEqual(warehouse.get(inbox + "?pending=true").json()["items"], [])
    preview = manager.get(inbox).json()["items"][0]
    case.assertEqual(preview["preview"], answer["text"])
    case.assertEqual((preview["employee_code"], preview["employee_name"]), ("ci_warehouse", "CI Warehouse"))
    conversation = shop.get(chat)
    case.assertNotIn("ci_warehouse", conversation.text)
    for item in conversation.json()["items"]:
        case.assertEqual(set(item), {"id", "text", "sender", "sent_at"})
    case.assertEqual([r["sender"] for r in conversation.json()["items"]], ["customer", "staff"])
    newer = shop.get(chat, params={"after": sent.json()["id"]}).json()
    case.assertEqual([r["text"] for r in newer["items"]], [answer["text"]])
    older = shop.get(chat, params={"before": replied.json()["id"]}).json()
    case.assertEqual([r["text"] for r in older["items"]], [message["text"]])

    # A second employee in the same thread must not overwrite the first author's identity.
    follow_up = manager.post(thread, json={"text": "Mình sẽ kiểm tra thêm.", "client_id": "c" * 32})
    case.assertEqual(follow_up.status_code, 200, follow_up.text)
    history = warehouse.get(thread).json()["items"]
    case.assertNotIn("employee_code", history[0])
    case.assertEqual([(r["employee_code"], r["employee_name"]) for r in history[1:]],
                     [("ci_warehouse", "CI Warehouse"), ("ci_manager", "CI Manager")])
    case.assertEqual(warehouse.get(inbox).json()["items"][0]["employee_code"], "ci_manager")
    case.assertEqual(manager.get(thread, params={"before": follow_up.json()["id"]}).json()["items"], history[:2])
    case.assertEqual(warehouse.get(thread, params={"after": replied.json()["id"]}).json()["items"], history[2:])
    public = shop.get(chat, params={"staff": True, "after": replied.json()["id"]}).json()["items"]
    case.assertEqual(set(public[0]), {"id", "text", "sender", "sent_at"})

    with TestClient(shop.app) as other:
        token = case._current_storefront_csrf(other)
        case.assertEqual(other.get(chat).status_code, 401)
        other_code = case._register_and_verify_customer(other, {
            "full_name": "Other buyer", "email": "other-returns@example.test",
            "phone": "0912345710", "password": secrets.token_hex(16) + "Aa1!",
        }, token)
        # No order and no access to the first buyer, even if the same client key is reused.
        other_csrf = {"X-CSRF-Token": case._current_storefront_csrf(other)}
        case.assertEqual(other.get(chat, params={"customer": customer_code}).json()["items"], [])
        case.assertEqual(other.post(chat, json=dict(message, customer=customer_code), headers=other_csrf).status_code, 422)
        question = dict(message, text="Nhà sách có sách thiếu nhi không?")
        case.assertEqual(other.post(chat, json=question, headers=other_csrf).status_code, 200)
        found = manager.get(inbox, params={"keyword": "other buyer", "pending": True}).json()
        case.assertEqual(found["total"], 1)
        case.assertEqual(found["items"][0]["customer_code"], other_code)
        no_match = warehouse.get(inbox, params={"keyword": customer_code, "pending": True}).json()
        case.assertEqual((no_match["total"], no_match["pending"]), (0, 1))
        case.assertEqual(manager.get(inbox, params={"keyword": customer_code}).json()["total"], 1)
        case.assertEqual(manager.get(inbox, params={"keyword": "%"}).json()["items"], [])
        other_thread = inbox + "/" + other_code + "/messages"
        case.assertEqual(manager.get(other_thread).json()["items"][0]["text"], question["text"])
        case.assertEqual(manager.post(other_thread, json=answer).status_code, 200)
        case.assertNotIn(message["text"], other.get(chat).text)
        case.assertNotIn(question["text"], shop.get(chat).text)
        for i in range(19):
            data = dict(question, client_id=f"{i:032x}")
            case.assertEqual(other.post(chat, json=data, headers=other_csrf).status_code, 200)
        limited = dict(question, client_id="f" * 32)
        case.assertEqual(other.post(chat, json=limited, headers=other_csrf).status_code, 429)
        case.assertEqual(other.post(chat, json=question, headers=other_csrf).status_code, 200)

    case.assertEqual(create("bad", items=[line, line]).status_code, 422)
    case.assertEqual(create("bad", channel=None).status_code, 422)
    case.assertEqual(create("bad", created_by="ci_manager").status_code, 422)
    case.assertEqual(create("bad", items=[dict(line, quantity=True)]).status_code, 422)
    case.assertEqual(create("bad", items=[dict(line, product_code="CI-PEN")]).status_code, 409)
    case.assertEqual(create("bad", reason="  ").status_code, 422)
    case.assertEqual(create("bad", reason="📚" * 251).status_code, 422)
    responses = _race(lambda: create("one"), lambda: create("two", manager))
    case.assertEqual(sorted(r.status_code for r in responses), [200, 409], [r.text for r in responses])
    key = "one" if responses[0].is_success else "two"
    first = next(r.json()["id"] for r in responses if r.is_success)
    case.assertEqual(create(key).json(), {"id": first, "idempotent_replay": True})
    case.assertEqual(create(key, reason="Khác").status_code, 409)
    case.assertEqual(warehouse.get("/api/v1/online-orders?queue=returns").status_code, 403)
    _queue(case, manager, "returns", code)
    detail = shop.get(owner).json()["returns"]
    case.assertEqual(detail["remaining"], {"CI-GHN": 1})
    case.assertEqual(detail["window_days"], 7)
    case.assertNotIn("created_by", detail["requests"][0])
    lookup = shop.post("/api/v1/storefront/orders/lookup",
                       json={"order_code": code, "receiver_phone": "0900000000"}, headers=csrf)
    case.assertEqual(lookup.status_code, 200, lookup.text)
    case.assertNotIn("returns", lookup.json()["item"])
    case.assertNotIn("chat_enabled", lookup.json()["item"])
    _race_customer_and_worker(case, shop, manager, code, customer_code)

    path = base + f"/returns/{first}/review"
    reject = {"status": "TU_CHOI", "response": "Cần kiểm tra thêm hình ảnh bìa."}
    approve = {"status": "CHO_NHAN_HANG"}
    case.assertEqual(warehouse.post(path, json=approve).status_code, 403)
    case.assertEqual(manager.post(path, json={"status": "TU_CHOI"}).status_code, 422)
    case.assertEqual(manager.post(path, json=reject).status_code, 200)
    case.assertEqual(manager.post(path, json=approve).status_code, 409)
    rejected = shop.get(owner).json()["returns"]
    case.assertEqual(rejected["remaining"], {"CI-GHN": 3})
    case.assertEqual(rejected["requests"][0]["response"], reject["response"])
    _queue(case, manager, "returns", code, expected=0)
    with patch.dict(os.environ, {"BOOKSTORE_RETURN_WINDOW_DAYS": "0"}):
        case.assertEqual(create("disabled").status_code, 409)
    # Exactly seven days are measured from delivery, irrespective of the completion event.
    db.cursor().execute("""
        UPDATE dbo.VAN_DON SET NGAY_GIAO_THANH_CONG = DATEADD(minute, -10075, SYSUTCDATETIME())
        WHERE MADH = ? AND TRANGTHAI = 'GIAO_THANH_CONG';
    """, code)
    second = create("new", items=[dict(line, quantity=1)], channel="DIEN_THOAI").json()["id"]
    self_sent = create("self", items=[dict(line, quantity=1)], channel="DIEN_THOAI").json()["id"]
    third = create("last", items=[dict(line, quantity=1)], channel="TRUC_TIEP").json()["id"]
    _queue(case, manager, "returns", code)
    db.cursor().execute("""
        UPDATE dbo.VAN_DON SET NGAY_GIAO_THANH_CONG = DATEADD(minute,-10081,SYSUTCDATETIME())
        WHERE MADH = ? AND TRANGTHAI = 'GIAO_THANH_CONG';
    """, code)
    path = base + f"/returns/{second}/review"
    with TestClient(case._staff_app("ci_manager_b", "Quản lý")) as other:
        results = _race(lambda: manager.post(path, json=approve), lambda: other.post(path, json=reject))
    case.assertEqual(sorted(r.status_code for r in results), [200, 409])
    _queue(case, manager, "returns", code)
    case.assertEqual(manager.post(base + f"/returns/{third}/ghn/preview").status_code, 409)
    case.assertEqual(manager.post(base + f"/returns/{self_sent}/review", json=approve).status_code, 200)
    case.assertEqual(manager.post(base + f"/returns/{third}/review", json=approve).status_code, 200)
    _queue(case, manager, "returns", code, expected=0)
    current = manager.get(base).json()
    newest, _, middle, oldest = current["returns"]["requests"]
    case.assertEqual((newest["created_by"], newest["reviewed_by"]), ("ci_warehouse", "ci_manager"))
    case.assertEqual(middle["reviewed_by"], "ci_manager" if results[0].is_success else "ci_manager_b")
    case.assertEqual(oldest["status"], "TU_CHOI")
    case.assertEqual(current["returns"]["remaining"]["CI-GHN"], 0 if results[0].is_success else 1)
    case.assertIn("hết hạn", current["returns"]["blocked"])
    case.assertIn("hết hạn", create("expired").json()["detail"])
    case.assertTrue(create(key).json()["idempotent_replay"])
    _queue(case, manager, "pickup", code)
    case.assertEqual(manager.post(base + f"/returns/{first}/ghn/preview").status_code, 409)
    _check_pickup(case, shop, manager, warehouse, base, owner, third, csrf)
    _check_self_shipment(case, shop, manager, warehouse, base, owner, self_sent, csrf)
    if results[0].is_success:
        path = base + f"/returns/{second}/receipt"
        case.assertEqual(warehouse.post(path, json={"method": "TAI_QUAY"}).status_code, 200)
        case.assertEqual(manager.post(path, json={"method": "TAI_QUAY"}).status_code, 409)
    _queue(case, manager, "pickup", code, expected=0)
    after = manager.get(base).json()
    case.assertEqual(after["header"], current["header"])
    case.assertEqual(after["shipments"], current["shipments"])
    case.assertEqual(after["payments"], current["payments"])
    case.assertNotIn("ci_manager", shop.get(owner).text)
    case.assertEqual((current["header"]["status"], current["header"]["payment_status"]),
                     ("DA_HOAN_TAT", "COD_DA_THU"))
    case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 3)
    case.assertEqual(tuple(db.cursor().execute("""
        SELECT COUNT(*), SUM(SL_XUAT), SUM(SL_NHAP) FROM dbo.vw_BienDongKho WHERE CHUNG_TU = ?;
    """, code).fetchone()), (1, 3, 0))


def _check_pickup(case, shop, manager, warehouse, base, owner, request_id, csrf):
    from backend import ghn, ghn_tracking
    from threading import Event
    from fastapi import HTTPException

    path = base + f"/returns/{request_id}/ghn"
    client = f"BHR-{base.split('/')[-1]}-{request_id}"
    code = "REVERSE-CI-1"
    shop_data = dict(_id=12345, status=1, district_id=1452, ward_code="21007", name="Kho sách",
                     phone="0901234567", address="7 Thành Thái, Phường 10, Quận 10, TP. Hồ Chí Minh")
    detail = dict(shop_id=12345, order_code=code, client_order_code=client, cod_amount=0,
                  status="picked", updated_date="2026-12-18T10:00:00Z")
    sent, previews = [], []

    def carrier(config, operation, *, body=None, query=None, **kwargs):
        if operation == ghn.SHOP_LIST:
            return {"shops": [shop_data]}
        if operation == ghn.PREVIEW_PATH:
            previews.append(body)
            return {"order_code": "", "total_fee": 21000}
        if operation == ghn.CREATE_PATH:
            sent.append(body)
            raise HTTPException(502, "Mất kết nối")
        if operation == ghn.CLIENT_DETAIL_PATH:
            case.assertEqual(query, {"client_order_code": client})
            return detail
        case.assertEqual(query, {"order_code": code})
        if operation == ghn.ORDER_FEE_PATH:
            return {"order_code": code, "detail": {"total": 21500}}
        case.assertEqual(operation, "/v2/shipping-order/detail")
        return detail

    with patch.object(ghn, "request", carrier):
        with patch.dict(os.environ, BOOKSTORE_GHN_SHOP_ID="54321"):
            case.assertEqual(manager.post(path + "/preview").status_code, 409)
        quote = warehouse.post(path + "/preview")
        case.assertEqual(quote.status_code, 200, quote.text)
        body = previews[0]
        case.assertEqual(body["client_order_code"], client)
        case.assertEqual(body["from_phone"], "0900000000")
        case.assertIn("Phường Hải Châu", body["from_address"])
        case.assertTrue(body["is_new_from_address"])
        case.assertEqual(body["to_address"], shop_data["address"])
        case.assertEqual(body["to_ward_code"], "21007")
        case.assertEqual(body["to_ward_name"], "Phường 10")
        case.assertEqual(body["items"], [{"code": "CI-GHN", "quantity": 1, "name": "GHN test"}])
        case.assertEqual((body["weight"], body["insurance_value"]), (530, 150000))
        case.assertEqual((body["cod_amount"], body["payment_type_id"]), (0, 2))
        confirmation = {k: quote.json()[k] for k in ("signature", "expires", "carrier_fee")}
        confirmation["confirm_ghn"] = True
        case.assertEqual(manager.post(path, json=dict(confirmation, carrier_fee=1)).status_code, 409)
        case.assertEqual(manager.post(path, json=dict(confirmation, confirm_ghn=False)).status_code, 409)
        case.assertEqual(manager.post(path, json=dict(confirmation, from_name="Fake")).status_code, 422)
        case.assertFalse(sent)
        rejection = ghn.RejectedRequest(ghn.CREATE_PATH, 400, {"code": 400, "code_message": "PHONE_INVALID"})
        with patch.object(ghn, "create_body", side_effect=rejection):
            case.assertEqual(manager.post(path, json=confirmation).status_code, 422)
        case.assertNotIn("pickup_pending", manager.get(base).json()["returns"]["requests"][0])
        results = _race(lambda: manager.post(path, json=confirmation), lambda: warehouse.post(path, json=confirmation))
        case.assertEqual([r.status_code for r in results], [409, 409])
        case.assertEqual(sent, [body])
        case.assertTrue(manager.get(base).json()["returns"]["requests"][0]["pickup_pending"])
        case.assertEqual(shop.post(owner + f"/returns/{request_id}/self-shipment", headers=csrf,
                                   json={"carrier": "Bưu điện", "tracking_code": "ABC"}).status_code, 409)
        detail["cod_amount"] = 1
        case.assertEqual(manager.post(path + "/recover").status_code, 409)
        detail["cod_amount"] = 0
        recovered = warehouse.post(path + "/recover")
        case.assertEqual(recovered.status_code, 200, recovered.text)
        case.assertEqual(recovered.json()["shipping_fee"], 21500)
        case.assertEqual(manager.post(base + f"/returns/{request_id}/internal/status",
                                      json={"status": "picked"}).status_code, 409)
        case.assertEqual(manager.post(path, json=confirmation).status_code, 409)
        case.assertEqual(manager.post(path + "/recover").status_code, 409)
        case.assertEqual(len(sent), 1)
        detail.update(status="transporting", updated_date="2026-12-18T11:00:00Z")
        with closing(shop.app.state.online_db_factory()) as conn:
            ghn_tracking.refresh_batch(conn, ghn.require_config(), Event(), pickups=True)
        public = shop.get(owner).json()["returns"]["requests"][0]["pickup"]
        case.assertEqual((public["tracking_code"], public["ghn_status"]), (code, "transporting"))
        case.assertNotIn("shipping_fee", public)
        case.assertNotIn("created_by", public)
        detail.update(status="picking", updated_date="2026-12-18T09:00:00Z")
        case.assertFalse(manager.post(path + "/sync").json()["updated"])
        detail.update(status="delivered", updated_date="2026-12-18T12:00:00Z")
        result = shop.post("/api/v1/storefront/shipping/ghn/webhook",
                           headers={"X-BookHub-GHN": os.environ["BOOKSTORE_GHN_WEBHOOK_SECRET"]},
                           json={"OrderCode": code, "ShopID": 12345, "Status": "lost"})
        case.assertTrue(result.json()["updated"])
        detail.update(status="picked", updated_date="2026-12-18T13:00:00Z")
        case.assertFalse(warehouse.post(path + "/sync").json()["updated"])
        case.assertEqual(shop.get(owner).json()["returns"]["requests"][0]["pickup"]["ghn_status"], "delivered")


def _check_self_shipment(case, shop, manager, warehouse, base, owner, request_id, csrf):
    from tests.ghn_sql import _queue
    path = f"/returns/{request_id}"
    shipment = {"carrier": "Bưu điện", "tracking_code": "VN-123"}
    url = owner + path + "/self-shipment"
    case.assertEqual(shop.post(url, json=shipment).status_code, 403)
    case.assertEqual(shop.post(url, json=dict(shipment, tracking_code=" "), headers=csrf).status_code, 422)
    case.assertEqual(shop.post(url, json=shipment, headers=csrf).status_code, 200)
    case.assertEqual(manager.post(base + path + "/ghn/preview").status_code, 409)
    case.assertEqual(manager.post(base + path + "/self-shipment", json=shipment).status_code, 409)
    _queue(case, manager, "self_sent", base.split("/")[-1])
    receipt = base + path + "/receipt"
    case.assertEqual(warehouse.post(receipt, json={"method": "TAI_QUAY"}).status_code, 409)
    case.assertEqual(warehouse.post(receipt, json={"method": "NHAN_KIEN"}).status_code, 200)
    case.assertEqual(manager.post(receipt, json={"method": "NHAN_KIEN"}).status_code, 409)
    _queue(case, manager, "self_sent", base.split("/")[-1], expected=0)
    record = shop.get(owner).json()["returns"]["requests"][1]["handoff"]
    case.assertEqual(record["tracking_code"], "VN-123")
    case.assertTrue(record["received_at"])
    case.assertNotIn("received_by", record)
