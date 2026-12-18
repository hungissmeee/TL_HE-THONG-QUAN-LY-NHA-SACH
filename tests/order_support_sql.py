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
    second = create("new", channel="DIEN_THOAI").json()["id"]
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
    case.assertEqual(manager.post(base + f"/returns/{third}/review", json=approve).status_code, 200)
    _queue(case, manager, "returns", code, expected=0)
    current = manager.get(base).json()
    newest, middle, oldest = current["returns"]["requests"]
    case.assertEqual((newest["created_by"], newest["reviewed_by"]), ("ci_warehouse", "ci_manager"))
    case.assertEqual(middle["reviewed_by"], "ci_manager" if results[0].is_success else "ci_manager_b")
    case.assertEqual(oldest["status"], "TU_CHOI")
    case.assertEqual(current["returns"]["remaining"]["CI-GHN"], 0 if results[0].is_success else 2)
    case.assertIn("hết hạn", current["returns"]["blocked"])
    case.assertIn("hết hạn", create("expired").json()["detail"])
    case.assertTrue(create(key).json()["idempotent_replay"])
    case.assertNotIn("ci_manager", shop.get(owner).text)
    case.assertEqual((current["header"]["status"], current["header"]["payment_status"]),
                     ("DA_HOAN_TAT", "COD_DA_THU"))
    case.assertEqual(db.cursor().execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-GHN'").fetchone()[0], 3)
    case.assertEqual(tuple(db.cursor().execute("""
        SELECT COUNT(*), SUM(SL_XUAT), SUM(SL_NHAP) FROM dbo.vw_BienDongKho WHERE CHUNG_TU = ?;
    """, code).fetchone()), (1, 3, 0))
