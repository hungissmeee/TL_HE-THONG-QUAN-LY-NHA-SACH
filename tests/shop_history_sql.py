"""Check the public history using the same purchases as the Admin merge scenario."""

from datetime import timedelta

from fastapi import Response

from backend.routes.storefront import list_customer_orders


def verify_shop_history(case, db):
    # Force a collision in both identifier and UTC time with the online purchase.
    db.execute("""
        INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,GIANHAP)
            VALUES ('CM-SP2',N'Bút chì',N'Cây',20000,0,100,10000);
        INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MAKH,PHUONG_THUC)
            SELECT MADH,DATEADD(HOUR,7,NGAYDAT),140000,1,MAKH,'CHUYEN_KHOAN'
            FROM dbo.DON_HANG_ONLINE WHERE MADH='CM-A';
        INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
            VALUES ('CM-A','CM-SP',100000,1,0,10000),('CM-A','CM-SP2',20000,2,0,10000);
    """)
    db.execute("EXECUTE AS USER=N'bookhub_online_api'")
    try:
        for name in ("HOA_DON", "CHI_TIET_HOA_DON", "vw_HoaDonHoiVien", "PHIEU_DOI_TRA"):
            case.assertFalse(db.execute("SELECT HAS_PERMS_BY_NAME(?, 'OBJECT', 'SELECT')", "dbo."+name).fetchval())

        def purchases(owner="CM-OLD", channel="all", status=None, keyword="", offset=0, limit=20):
            return list_customer_orders(Response(), channel=channel, status=status, keyword=keyword,
                                        limit=limit, offset=offset, session={"customer_code": owner}, connection=db)

        history = purchases()
        case.assertEqual(history["total"], 7)
        rows = history["items"]
        case.assertEqual([(r["channel"], r["order_code"]) for r in rows], [
            ("pos","CM-H2"), ("pos","CM-H1"), ("online","CM-C"), ("online","CM-B"),
            ("online","CM-A"), ("pos","CM-A"), ("pos","CM-H3")])
        case.assertEqual([r for i in range(0, 7, 2) for r in purchases(offset=i, limit=2)["items"]], rows)
        case.assertEqual(purchases(offset=7), {"total": 7, "offset": 7, "limit": 20, "items": []})
        case.assertEqual(purchases(channel="online")["total"], 3)
        case.assertEqual(purchases(channel="pos")["total"], 4)
        case.assertEqual(purchases(keyword="CM-A")["items"], rows[4:6])
        case.assertEqual(purchases(channel="pos", keyword="CM-A")["items"], [rows[5]])
        case.assertEqual(purchases(status="DA_HUY")["items"], [rows[0]])
        case.assertEqual(purchases(status="HOAN_MOT_PHAN")["items"], [rows[1]])
        case.assertEqual(purchases(channel="pos", status="DA_GIAO")["total"], 0)
        case.assertEqual(purchases(owner="CM-OTHER")["items"][0]["order_code"], "CM-H5")
        case.assertEqual(purchases(owner="CM-POS")["total"], 0)
        case.assertEqual(rows[1]["refund"], 100000)
        case.assertEqual(rows[1]["total"], 300000)
        case.assertEqual(rows[1]["created_at"] - rows[2]["created_at"], timedelta(hours=17))
        online, receipt = rows[4:6]
        case.assertEqual(online["created_at"], receipt["created_at"])
        case.assertEqual(online["items"][0]["name"], "Bút ban đầu")
        case.assertEqual(online["carrier"], "Test")
        case.assertIsNone(receipt["carrier"])
        case.assertEqual(receipt["payment_method"], "CHUYEN_KHOAN")
        case.assertEqual(receipt["status"], "DA_THANH_TOAN")
        case.assertEqual(receipt["total"], 140000)
        case.assertEqual(receipt["line_count"], 2)
        case.assertEqual([p["line_total"] for p in receipt["items"]], [100000, 40000])
    finally:
        db.execute("REVERT")
