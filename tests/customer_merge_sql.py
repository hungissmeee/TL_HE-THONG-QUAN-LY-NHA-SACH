"""Rehearse the SSMS script on linked accounts and pending registrations inside a disposable transaction."""
from scripts.export_return_pickup_upgrade import object_batches


def install_legacy_membership(db):
    db.execute("""
        DROP TABLE dbo.LICH_SU_GOP_KHACH;
        ALTER TABLE dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN DROP COLUMN HOTEN_CHO, SDT_CHO, MATKHAU_CHO;
        DROP TRIGGER dbo.trg_KhachHang_EmailTaiQuay;
        ALTER TABLE dbo.KHACH_HANG DROP CONSTRAINT CK_KH_QUAY;
        ALTER TABLE dbo.KHACH_HANG ADD MAKH_SHOP VARCHAR(20) NULL
            CONSTRAINT FK_KH_SHOP REFERENCES dbo.KHACH_HANG(MAKH);
        CREATE UNIQUE INDEX UX_KHACH_HANG_ACCOUNT_EMAIL ON dbo.KHACH_HANG(EMAIL)
            WHERE EMAIL IS NOT NULL AND MATKHAU_HASH IS NOT NULL WITH (DROP_EXISTING=ON);
    """)
    db.execute("""ALTER TABLE dbo.KHACH_HANG ADD CONSTRAINT CK_KH_QUAY CHECK (
        (TAO_TAI_QUAY=0 AND MAKH_SHOP IS NULL) OR
        (TAO_TAI_QUAY=1 AND MATKHAU_HASH IS NULL AND (MAKH_SHOP IS NULL OR MAKH_SHOP<>MAKH)));""")
    # Restore the former attribution rule without duplicating the annual tier calculation.
    view = next(object_batches(["vw_HoiVien"])).removesuffix("GO")
    view = view.replace("FROM dbo.vw_DanhSachHoaDon H", "FROM dbo.vw_DanhSachHoaDon H JOIN dbo.KHACH_HANG P ON H.MAKH=P.MAKH")
    view = view.replace("SELECT H.MAKH,COUNT_BIG", "SELECT COALESCE(P.MAKH_SHOP,H.MAKH),COUNT_BIG")
    view = view.replace("GROUP BY H.MAKH", "GROUP BY COALESCE(P.MAKH_SHOP,H.MAKH)")
    db.execute(view.replace("OR K.TAO_TAI_QUAY=1", "OR (K.TAO_TAI_QUAY=1 AND K.MAKH_SHOP IS NULL)"))


def verify_upgrade(case, db):
    from tests.sqlserver_integration import execute_file

    db.execute("""
        INSERT dbo.KHACH_HANG (MAKH,HOTEN,EMAIL,TAO_TAI_QUAY) VALUES ('P-OLD',N'First','pending@test.vn',1);
        INSERT dbo.KHACH_HANG (MAKH,HOTEN,EMAIL,MATKHAU_HASH,YEU_CAU_XAC_THUC_EMAIL)
            VALUES ('P-SHOP',N'Second','pending@test.vn','pending-hash',1);
        EXEC dbo.sp_TaoTokenKhachHang 'P-SHOP','aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa','EMAIL_VERIFY',900;
        INSERT dbo.GIAO_DICH_THANH_TOAN(MAKH_QUAY,PHUONG_THUC,SOTIEN,THAM_CHIEU,TAI_KHOAN,HAN_GIU,TYLEGIAM)
            VALUES ('CM-SHOP','VNPAY',100000,'POS12345678901234567890','admin',DATEADD(MINUTE,10,GETDATE()),0);
        INSERT dbo.GIO_HANG(MAKH) VALUES ('CM-SHOP');
        INSERT dbo.DIA_CHI_KHACH_HANG (MAKH,TENNGUOINHAN,SDT_NGUOINHAN,MAPX,DIACHI_CHI_TIET,MACDINH)
            VALUES ('CM-SHOP',N'An','0900000056',9462,N'Nhà',1);
        INSERT dbo.TIN_NHAN_HO_TRO (MAKH,KHOA_GUI,NOI_DUNG) VALUES ('CM-SHOP',REPLICATE('b',32),N'Test');
        INSERT dbo.BOOKHUB_STOREFRONT_SESSION (SESSION_HASH,MAKH,CSRF_TOKEN,EXPIRES_AT)
            VALUES (REPLICATE('c',64),'CM-SHOP','test',DATEADD(DAY,1,GETDATE()));
        EXEC dbo.sp_TaoTokenKhachHang 'CM-SHOP','bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb','PASSWORD_RESET',900;
    """)
    def credit(code):
        return tuple(db.execute("SELECT SO_DON,CHI_TIEU,DIEM,HANG FROM dbo.vw_HoiVien WHERE MAKH=?", code).fetchone())

    before = credit("CM-SHOP")
    case.assertEqual(before, (2, 390000, 39, 1))
    for version in ("linked", "merged_with_old_phone", "repeat"):
        if version == "merged_with_old_phone":
            # PR #23 already moved every order and saved the original number separately.
            db.execute("ALTER TABLE dbo.KHACH_HANG ADD SDT_QUAY VARCHAR(15) NULL")
            db.execute("UPDATE dbo.KHACH_HANG SET SDT_QUAY='0925678123' WHERE MAKH='CM-OLD'")
        execute_file(db, "BookHub-GopKhachHang.sql", {"IF @@TRANCOUNT<>0 THROW 51818": "IF 1=0 THROW 51818"})
        case.assertEqual(credit("CM-OLD"), before)
        case.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.KHACH_HANG WHERE EMAIL='cm@example.test'").fetchval(),1)
        case.assertIsNone(db.execute("SELECT COL_LENGTH('dbo.KHACH_HANG','SDT_QUAY')").fetchval())
        case.assertEqual(db.execute("SELECT SDT FROM dbo.KHACH_HANG WHERE MAKH='CM-OLD'").fetchval(), "0900000056")
        case.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.HOA_DON WHERE MAKH='CM-OLD'").fetchval(), 3)
        case.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.DON_HANG_ONLINE WHERE MAKH='CM-OLD' AND SDT_NGUOI_NHAN='0'").fetchval(), 3)
    case.assertIsNone(db.execute("SELECT COL_LENGTH('dbo.KHACH_HANG','MAKH_SHOP')").fetchval())
    case.assertEqual(tuple(db.execute("""
        SELECT HOTEN,MATKHAU_HASH,EMAIL_DA_XAC_THUC FROM dbo.KHACH_HANG WHERE MAKH='CM-OLD'
    """).fetchone()), ("Minh Anh","fixture",True))
    case.assertIsNone(db.execute("EXEC dbo.sp_HoiVienTaiQuay NULL,'0925678123'").fetchone())
    case.assertEqual(db.execute("EXEC dbo.sp_HoiVienTaiQuay NULL,'0909876543'").fetchval(), "CM-POS")
    for table in ("GIO_HANG", "DIA_CHI_KHACH_HANG", "TIN_NHAN_HO_TRO",
                  "BOOKHUB_STOREFRONT_SESSION", "BOOKHUB_CUSTOMER_AUTH_TOKEN"):
        case.assertEqual(db.execute(f"SELECT COUNT(*) FROM dbo.{table} WHERE MAKH='CM-OLD'").fetchval(), 1)
    case.assertEqual(db.execute("SELECT MAKH_QUAY FROM dbo.GIAO_DICH_THANH_TOAN WHERE THAM_CHIEU='POS12345678901234567890'").fetchval(), "CM-OLD")
    case.assertIsNone(db.execute("SELECT MATKHAU_HASH FROM dbo.KHACH_HANG WHERE MAKH='P-OLD'").fetchval())
    db.execute("EXEC dbo.sp_XacThucEmailKhachHang ?", "a"*64)
    case.assertEqual(db.execute("SELECT MATKHAU_HASH FROM dbo.KHACH_HANG WHERE MAKH='P-OLD'").fetchval(), "pending-hash")
