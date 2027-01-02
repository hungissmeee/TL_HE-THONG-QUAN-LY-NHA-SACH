"""BookHub Online integration checks against a disposable SQL Server instance."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pyodbc

# Load the app before individual routers so dependency overrides use the same auth callable.
from backend.app import AuthenticatedContext, get_authenticated_context, install_chat

ROOT = Path(__file__).resolve().parents[1]
SQL_SERVER = os.getenv("BOOKHUB_SQLSERVER_SERVER", "127.0.0.1,1433")
SQL_PASSWORD = os.getenv("BOOKHUB_SQLSERVER_PASSWORD", "")


def temporary_password() -> str:
    """Use a fresh password with characters from all four SQL policy groups."""
    return secrets.token_hex(20) + "Aa9!"


def payment_environment() -> dict[str, str]:
    return {
        "BOOKSTORE_VNPAY_TMN_CODE": "CI" + secrets.token_hex(4).upper(),
        "BOOKSTORE_VNPAY_HASH_SECRET": secrets.token_hex(32),
        "BOOKSTORE_VNPAY_PAYMENT_URL": "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
        "BOOKSTORE_VNPAY_RETURN_URL": "https://bookhub.example.test/api/v1/storefront/payments/vnpay/return",
        "BOOKSTORE_VNPAY_IPN_URL": "https://bookhub.example.test/api/v1/storefront/payments/vnpay/ipn",
        "BOOKSTORE_STOREFRONT_URL": "https://bookhub.example.test",
    }


def connect(
    database: str = "master",
    timeout: int = 5,
    *,
    autocommit: bool = True,
    user: str = "sa",
    password: str = SQL_PASSWORD,
):
    if not password:
        raise RuntimeError("BOOKHUB_SQLSERVER_PASSWORD is required.")
    connection_string = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={{{SQL_SERVER}}};"
        f"DATABASE={{{database}}};"
        f"UID={{{user}}};"
        f"PWD={{{password}}};"
        "Encrypt=no;TrustServerCertificate=yes;"
        f"Connection Timeout={timeout};"
    )
    return pyodbc.connect(connection_string, autocommit=autocommit, timeout=timeout)


def execute_batches(connection, sql: str, label: str) -> list:
    last_result = []
    batches = [
        part.strip()
        for part in re.split(r"(?im)^\s*GO(?:\s+\d+)?\s*(?:--.*)?$", sql)
        if part.strip()
    ]
    for index, batch in enumerate(batches, 1):
        cursor = connection.cursor()
        try:
            cursor.execute(batch)
            while True:
                if cursor.description:
                    last_result = cursor.fetchall()
                if not cursor.nextset():
                    break
        except Exception as exc:
            raise RuntimeError(f"{label}: batch {index}/{len(batches)} failed: {exc}") from exc
        finally:
            cursor.close()
    return last_result


def execute_file(connection, relative_path: str, replacements: dict[str, str] | None = None):
    source = (ROOT / relative_path).read_text(encoding="utf-8-sig")
    for old, new in (replacements or {}).items():
        if old not in source:
            raise AssertionError(f"Token {old!r} was not found in {relative_path}.")
        source = source.replace(old, new)
    return execute_batches(connection, source, relative_path)


class BookHubSqlServerIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The fixtures use EXECUTE AS and SET NOEXEC. Some unixODBC versions
        # retain those settings across pooled connections, including role switches.
        cls.addClassCleanup(setattr, pyodbc, "pooling", pyodbc.pooling)
        pyodbc.pooling = False
        deadline = time.monotonic() + 180
        last_error = None
        while time.monotonic() < deadline:
            try:
                cls.master = connect()
                break
            except Exception as exc:
                last_error = exc
                time.sleep(3)
        else:
            raise RuntimeError(f"SQL Server did not become ready: {last_error}")

        # Only the disposable SQL Server instance receives the generated credentials.
        cls.admin_password = temporary_password()
        cls.service_password = temporary_password()
        execute_file(
            cls.master,
            "database/script.sql",
            {
                "@AdminPassword NVARCHAR(4000) = NULL": f"@AdminPassword NVARCHAR(4000) = N'{cls.admin_password}'",
                "@ServicePassword NVARCHAR(4000) = NULL": f"@ServicePassword NVARCHAR(4000) = N'{cls.service_password}'",
            },
        )
        cls.database = connect("CSDLQLNHASACH")

    @classmethod
    def tearDownClass(cls):
        for attr in ("database", "master"):
            connection = getattr(cls, attr, None)
            if connection is not None:
                connection.close()

    def execute_as(self, principal: str, sql: str):
        if not re.fullmatch(r"ci_[a-z_]+", principal):
            raise ValueError("Invalid test principal.")
        execute_batches(
            self.database,
            f"EXECUTE AS USER=N'{principal}';\n{sql}\nREVERT;",
            f"EXECUTE AS {principal}",
        )

    def test_counter_transfer_and_verified_vnpay_settlement(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from unittest.mock import patch
        from fastapi import HTTPException
        from backend import pos_qr
        from backend import pos_payments, vnpay
        from core.bao_cao.repository import BaoCaoRepository
        from backend.routes.invoices import InvoiceCreate, create_invoice, get_invoice_detail
        from backend.routes.storefront import _process_vnpay_ipn
        from core.hoa_don.repository import HoaDonRepository

        name = "CSDLQLNHASACH_CI_PAY"
        with closing(connect()) as db:
            execute_file(db, "database/script.sql", {"CSDLQLNHASACH": name})

        login, password = "ci_payment_cashier", temporary_password()
        self.master.execute(f"CREATE LOGIN ci_payment_cashier WITH PASSWORD=N'{password}';")
        admin = self.enterContext(closing(connect(name)))
        execute_batches(admin, """
            CREATE USER ci_payment_cashier FOR LOGIN ci_payment_cashier;
            ALTER ROLE rl_ThuNgan ADD MEMBER ci_payment_cashier;
            INSERT dbo.NHAN_VIEN(MANV,TENNV,VAITRO) VALUES ('ci_payment_cashier',N'An',N'Thu ngân');
            DECLARE @Start DATETIME2=DATEADD(HOUR,-1,DATEADD(HOUR, 7, SYSUTCDATETIME()));
            INSERT dbo.CA_LAM_VIEC (SOCA,TGMO,TGDONG,NGAYLAM,TMDAUCA)
            VALUES (1,CONVERT(TIME,@Start),CONVERT(TIME,DATEADD(HOUR,2,@Start)),CONVERT(DATE,@Start),0);
            INSERT dbo.LAMCA(MANV,MACA) SELECT 'ci_payment_cashier', MACA FROM dbo.CA_LAM_VIEC;
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
            VALUES ('CI-PAY',N'Sách',N'Cuốn',50000,30000,3,8);
        """, "POS cashier")
        db = self.enterContext(closing(connect(name, user=login, password=password, autocommit=False)))
        staff = AuthenticatedContext("test", {}, db, {
            "user": {"username": login, "role": "Thu ngân"}, "permissions": ["invoices"]})
        env = {**payment_environment(), "BOOKSTORE_POS_VNPAY_ENABLED": "1",
               "BOOKSTORE_ONLINE_SQL_USER": "bookhub_online_api", "BOOKSTORE_ONLINE_SQL_PASSWORD": self.service_password}
        env.update(BOOKSTORE_POS_VNPAY_GENQR="1", BOOKSTORE_POS_VNPAY_SIMULATE="0")
        self.enterContext(patch.dict(os.environ, env))
        repo = HoaDonRepository(db)

        def service_db():
            return connect(name, user="bookhub_online_api", password=self.service_password, autocommit=False)

        self.enterContext(patch.object(pos_qr, "connect_online_database", service_db))
        self.enterContext(patch.object(pos_payments, "connect_online_database", service_db))

        def inventory():
            return tuple(admin.execute("""
                SELECT SLTON, SL_KHA_DUNG, (SELECT COUNT(*) FROM dbo.HOA_DON)
                FROM dbo.vw_ThongTinSanPham WHERE MASP='CI-PAY';
            """).fetchone())

        def checkout(**options):
            sale = InvoiceCreate(items=[{"product_code": "CI-PAY", "quantity": 1}],
                                 payment_method="CHUYEN_KHOAN", **options)
            return create_invoice(sale, staff)

        def notify(ref, **changes):
            fields = dict(vnp_TmnCode=env["BOOKSTORE_VNPAY_TMN_CODE"], vnp_TxnRef=ref,
                          vnp_OrderInfo=f"Thanh toan tai quay {ref}", vnp_Amount="5000000", vnp_BankCode="NCB",
                          vnp_ResponseCode="00", vnp_TransactionStatus="00", vnp_TransactionNo="987654")
            fields.update(changes)
            fields.setdefault("vnp_SecureHash", vnpay.sign(fields, env["BOOKSTORE_VNPAY_HASH_SECRET"]))
            with closing(connect(name, user="bookhub_online_api", password=self.service_password,
                                 autocommit=False)) as connection:
                return _process_vnpay_ipn(connection, fields)[0]

        with patch.dict(os.environ, {"BOOKSTORE_POS_VNPAY_ENABLED": "0"}):
            with self.assertRaises(HTTPException):
                checkout(transfer_confirmed=True)
        # An existing legacy manual transfer still counts in historical reports.
        code = db.execute("""EXEC dbo.sp_TaoHoaDon @MANV='ci_payment_cashier',@MACA=1,
            @TIENKHACHDUA=50000,@PhuongThuc='CHUYEN_KHOAN',
            @ChiTietJson=N'[{"product_code":"CI-PAY","quantity":1,"price":50000,"vat":8}]'""").fetchval()
        db.commit()
        self.assertEqual(repo.get_invoice_detail(code)["header"]["payment_method"], "CHUYEN_KHOAN")
        self.assertEqual(inventory(), (2, 2, 1))
        ref = checkout()["payment_ref"]
        self.assertEqual(inventory(), (2, 1, 1))
        payment = repo.payments(ref)[0]
        self.assertNotIn("payment_url", pos_payments.display(payment))
        with patch.object(pos_qr, "HTTPSConnection") as gateway:
            reply = gateway.return_value.getresponse.return_value
            reply.status = 200
            reply.headers.get_content_type.return_value = "application/json"
            reply.read.return_value = ('{"code":"00","qrcontent":"' + "Q"*180 + '"}').encode()
            with ThreadPoolExecutor(2) as pool:
                results = list(pool.map(lambda _: pos_qr.generate(payment, "127.0.0.1"), range(2)))
            self.assertIn("ready", [r["state"] for r in results])
            self.assertEqual(pos_qr.generate(payment, "127.0.0.1")["content"], "Q"*180)
            gateway.return_value.request.assert_called_once()
        with self.assertRaises(pyodbc.Error):
            db.execute("EXEC dbo.sp_QrVnpayQuay ?, 'claim'", ref)
        db.rollback()
        with self.assertRaises(pyodbc.Error):
            db.execute("EXEC dbo.sp_IpnVnpayQuay ?,50000,1,'987654'", ref)
        db.rollback()
        self.assertEqual(notify(ref, vnp_Amount="10"), "04")
        self.assertEqual(notify(ref, vnp_TransactionStatus="01"), "99")
        self.assertEqual(notify(ref, vnp_ResponseCode="07", vnp_TransactionStatus="07"), "99")
        self.assertEqual(notify(ref, vnp_SecureHash="invalid"), "97")
        self.assertEqual(notify(ref, vnp_OrderInfo="Other"), "01")
        self.assertEqual(notify(ref, vnp_TmnCode="Other"), "97")
        self.assertEqual(inventory(), (2, 1, 1))
        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(notify, [ref, ref]), ["00", "02"])
        self.assertEqual(inventory(), (1, 1, 2))
        row = repo.payments(ref)[0]
        self.assertEqual(row["status"], "THANH_CONG")
        header = get_invoice_detail(row["mahd"], staff)["header"]
        self.assertIs(type(header["status"]), int)
        self.assertEqual(header["status"], 1)
        self.assertEqual((header["transaction_no"],header["manv"],header["cash"]), ("987654", login, 50000))
        self.assertEqual(header["payment_method"], "CHUYEN_KHOAN")
        self.assertEqual(header["payment_ref"], ref)
        pos_id = admin.execute("""
            SELECT MATT FROM dbo.GIAO_DICH_THANH_TOAN
            WHERE THAM_CHIEU=? AND MAHD=? AND MADH IS NULL AND PHUONG_THUC='VNPAY'
              AND MA_GIAO_DICH_NCC='987654'
        """, ref, row["mahd"]).fetchval()
        self.assertIsNotNone(pos_id)
        self.assertEqual(admin.execute(
            "SELECT MASP FROM dbo.CHI_TIET_VNPAY_QUAY WHERE MATT=?", pos_id).fetchval(), "CI-PAY")
        with closing(connect(name, user="bookhub_online_api", password=self.service_password)) as api:
            self.assertFalse(api.execute("SELECT MATT FROM dbo.vw_GiaoDichShop WHERE MATT=?", pos_id).fetchall())
            with self.assertRaises(pyodbc.Error):
                api.execute("UPDATE dbo.GIAO_DICH_THANH_TOAN SET SOTIEN=1 WHERE MATT=?", pos_id)
            self.assertEqual(api.execute(
                "UPDATE dbo.vw_GiaoDichShop SET SOTIEN=1 WHERE MATT=?", pos_id).rowcount, 0)
        with self.assertRaises(pyodbc.Error):
            admin.execute("INSERT dbo.GIAO_DICH_THANH_TOAN(PHUONG_THUC,SOTIEN) VALUES ('VNPAY',50000)")
        with self.assertRaises(pyodbc.Error):
            admin.execute("UPDATE dbo.GIAO_DICH_THANH_TOAN SET MAHD=NULL WHERE MATT=?", pos_id)
        for i, failure in enumerate(("cancel", "failed", "expired")):
            ref = checkout()["payment_ref"]
            self.assertEqual(inventory(), (1, 0, 2))
            if failure == "cancel":
                self.assertEqual(repo.payments(ref, cancel=True)[0]["status"], "DA_HUY")
            elif failure == "failed":
                self.assertEqual(notify(ref, vnp_ResponseCode="24", vnp_TransactionStatus="02"), "00")
                self.assertEqual(repo.payments(ref)[0]["status"], "THAT_BAI")
            else:
                # DATETIME2(3) can round the current timestamp up. Use an unambiguously expired hold.
                admin.execute("UPDATE dbo.GIAO_DICH_THANH_TOAN SET HAN_GIU=DATEADD(SECOND,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE THAM_CHIEU=?", ref)
                self.assertEqual(repo.payments(ref)[0]["status"], "HET_HAN")
            self.assertEqual(inventory(), (1, 1, 2))
            self.assertEqual(notify(ref, vnp_TransactionNo=str(i+100)), "00")
            self.assertEqual(repo.payments(ref)[0]["status"], "CAN_DOI_SOAT")
            self.assertEqual(inventory(), (1, 1, 2))

        # Count each sale once, excluding change and late bank notifications.
        cash = create_invoice(InvoiceCreate(items=[{"product_code": "CI-PAY", "quantity": 1}],
                                            cash=100000), staff)["mahd"]
        reports = BaoCaoRepository(admin)
        day = admin.execute("SELECT CAST(DATEADD(HOUR, 7, SYSUTCDATETIME()) AS DATE)").fetchone()[0]
        self.assertEqual(reports.daily_sales_report(day, day, keyword="987654")[0][12:],
                         ("Chuyển khoản · VNPAY", "987654", 0, 50000))
        self.assertEqual(reports.daily_sales_report(day, day, keyword="Tiền mặt")[0][0], cash)
        self.assertEqual(len(reports.daily_sales_report(day, day, keyword="Chuyển khoản")), 2)
        for report in (reports.sales_by_period_report, reports.cash_flow_report, reports.sales_by_employee_report,
                       reports.revenue_report, reports.revenue_by_shift_report, reports.shift_report):
            with self.subTest(report=report.__name__):
                # The shift started an hour ago, possibly yesterday. Its history
                # uses the opening date, while sales reports use the invoice date.
                report_day = header["ngaylam"] if report == reports.shift_report else day
                rows = report(report_day, report_day)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0][-2:], (50000, 100000))

        day_vn = admin.execute("SELECT CAST(DATEADD(HOUR, 7, SYSUTCDATETIME()) AS DATE)").fetchone()[0]
        with self.assertRaises(pyodbc.Error):
            BaoCaoRepository(db).counter_vnpay_report(day_vn, day_vn)
        db.rollback()
        cases = reports.counter_vnpay_report(day_vn, day_vn)
        self.assertEqual(len(cases), 4)
        self.assertEqual([sum(row[i] for row in cases) for i in range(9, 13)], [0, 200000, 50000, 150000])
        self.assertEqual(len(reports.counter_vnpay_report(day_vn, day_vn, "Cần đối soát")), 3)
        self.assertEqual(reports.counter_vnpay_report(day_vn, day_vn, "987654")[0][2], row["mahd"])
        admin.execute("UPDATE dbo.HOA_DON SET TRANGTHAI=0 WHERE MAHD=?", row["mahd"])
        cancelled = reports.counter_vnpay_report(day_vn, day_vn, "987654")[0]
        self.assertEqual(cancelled[3], "Hóa đơn đã hủy")
        self.assertEqual(cancelled[10:], (50000, 0, 50000))
        self.assertEqual(reports.sales_by_period_report(day, day)[0][-2:], (50000, 50000))

        links = admin.execute((ROOT / "scripts/check_vnpay_links.sql").read_text(encoding="utf-8"))
        self.assertCountEqual([tuple(r) for r in links.fetchall()], [
            ("GIAO_DICH_THANH_TOAN", "MAHD", "HOA_DON", "MAHD", 1, 1),
            ("GIAO_DICH_THANH_TOAN", "MADH", "DON_HANG_ONLINE", "MADH", 1, 1),
        ])
        self.assertTrue(links.nextset())
        self.assertIn((row["mahd"], header["payment_ref"], "987654"), [r[1:4] for r in links.fetchall()])

        with patch.dict(os.environ, {"BOOKSTORE_POS_VNPAY_GENQR": "0", "BOOKSTORE_POS_VNPAY_SIMULATE": "1",
                                     "BOOKSTORE_GHN_ENV": "staging"}):
            admin.execute("UPDATE dbo.SAN_PHAM SET SLTON=2 WHERE MASP='CI-PAY'")
            before = inventory()
            test_ref = checkout()["payment_ref"]
            self.assertTrue(test_ref.startswith("POST"))
            with self.assertRaises(HTTPException):
                pos_payments.simulate(db, ref)
            with self.assertRaises(HTTPException):
                pos_payments.simulate(db, "POS" + "A"*20)
            admin.execute("EXEC sys.sp_updateextendedproperty @name=N'BookHub.GHN_ENV', @value='production'")
            with self.assertRaises(HTTPException):
                pos_payments.simulate(db, test_ref)
            self.assertEqual(repo.payments(test_ref)[0]["status"], "CHO_THANH_TOAN")
            admin.execute("EXEC sys.sp_updateextendedproperty @name=N'BookHub.GHN_ENV', @value='staging'")
            result = pos_payments.simulate(db, test_ref)
            self.assertEqual(result["transaction_no"], "TEST-" + test_ref)
            self.assertEqual(result["status"], "THANH_CONG")
            self.assertEqual(pos_payments.simulate(db, test_ref)["mahd"], result["mahd"])
            self.assertEqual(inventory(), (before[0]-1, before[1]-1, before[2]+1))

    def test_counter_ipn_reconciles_incomplete_cart_without_billing_or_removing_stock(self):
        from contextlib import closing

        # Simulate a migrated payment with missing or inconsistent basket lines.
        # The outer transaction also rolls back the procedure's nested commit.
        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            db.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
                VALUES ('CI-CART',N'Sách thử',N'Cuốn',12000,10000,5,0)
            """)
            before = db.execute("SELECT COUNT(*) FROM dbo.HOA_DON").fetchval()
            for index, price in enumerate((None, 12000)):
                with self.subTest(price=price):
                    ref = "POS" + secrets.token_hex(10).upper()
                    payment_id = db.execute("""
                        INSERT dbo.vw_VnpayQuay(THAM_CHIEU,PHUONG_THUC,TAI_KHOAN,TYLEGIAM,SOTIEN,HAN_GIU)
                        OUTPUT INSERTED.MATT
                        VALUES (?,'VNPAY','admin',0,12345,DATEADD(MINUTE,15,DATEADD(HOUR, 7, SYSUTCDATETIME())))
                    """, ref).fetchval()
                    if price is not None:
                        db.execute("""
                            INSERT dbo.CHI_TIET_VNPAY_QUAY(MATT,MASP,SOLUONG,DONGIA,VAT)
                            VALUES (?,'CI-CART',1,?,0)
                        """, payment_id, price)
                    number = str(900800 + index)
                    for expected in ("00", "02"):
                        self.assertEqual(db.execute(
                            "EXEC dbo.sp_IpnVnpayQuay ?,12345,1,?", ref, number).fetchval(), expected)
                    payment = db.execute("""
                        SELECT TRANGTHAI,MAHD,MA_GIAO_DICH FROM dbo.vw_VnpayQuay WHERE MATT=?
                    """, payment_id).fetchone()
                    self.assertEqual(tuple(payment), ("CAN_DOI_SOAT", None, number))
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.HOA_DON").fetchval(), before)
                    self.assertEqual(db.execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-CART'").fetchval(), 5)
            db.rollback()

    def test_shift_numbers_are_serialized_per_day(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from core.ca_lam_viec.repository import CaLamViecRepository
        from core.ca_lam_viec.service import CaLamViecService

        def create(day, start, end):
            with closing(connect("CSDLQLNHASACH", user="admin", password=self.admin_password,
                                 autocommit=False)) as db:
                service = CaLamViecService(CaLamViecRepository(db))
                return service.create_shift(dict(ngaylam=day, tgmo=start, tgdong=end, tmdauca="0"),
                                            is_manager=True)["soca"]

        def try_create(*args):
            try:
                return create(*args)
            except pyodbc.Error as exc:
                self.assertIn("(52205)", str(exc))
                return None

        day, tomorrow = "2099-11-20", "2099-11-21"
        with ThreadPoolExecutor(4) as pool:
            adjacent = [pool.submit(create, day, f"{h:02}:00", f"{h+1:02}:00") for h in range(7, 13)]
            self.assertCountEqual([j.result() for j in adjacent], range(1, 7))
            same = [pool.submit(try_create, day, "21:30", "05:30") for _ in range(4)]
            self.assertCountEqual([j.result() for j in same], [7, None, None, None])
            night = pool.submit(try_create, "2099-11-23", "22:00", "06:00")
            morning = pool.submit(try_create, "2099-11-24", "05:00", "07:00")
            self.assertCountEqual([night.result(), morning.result()], [1, None])

        for start, end in [("06:00", "07:01"), ("07:15", "07:30"), ("06:00", "16:00"),
                           ("12:59", "14:00"), ("23:59", "00:01")]:
            with self.subTest(start=start, end=end):
                self.assertIsNone(try_create(day, start, end))
        self.assertIsNone(try_create(tomorrow, "05:29:59.999999", "08:00"))
        self.assertEqual(create(tomorrow, "05:30", "08:00"), 1)
        self.assertEqual(create("2099-11-19", "22:00", "07:00"), 1)
        self.assertIsNone(try_create("2099-11-18", "23:00", "22:01"))
        self.assertEqual(CaLamViecRepository(self.database).next_shift_number(day), 8)

    def test_employee_profile_changes_are_separate_from_sql_accounts(self):
        from contextlib import closing
        from core.nhan_vien.repository import NhanVienRepository
        from core.nhan_vien.service import NhanVienService

        self.assertIsNotNone(self.database.execute(
            "SELECT OBJECT_ID('dbo.sp_SuaThongTinNhanVien','P')").fetchval())
        password = temporary_password()
        self.master.execute(f"CREATE LOGIN ci_profile_manager WITH PASSWORD=N'{password}';")
        execute_batches(self.database, """
            CREATE USER ci_profile_manager FOR LOGIN ci_profile_manager;
            ALTER ROLE rl_QuanLy ADD MEMBER ci_profile_manager;
            INSERT dbo.NHAN_VIEN (MANV,TENNV,VAITRO,SDT)
            VALUES ('ci_profile_manager',N'Quản lý ca',N'Quản lý',NULL),
                   ('ci_profile_staff',N'An',N'Thu ngân','0900000001');
        """, "Employee profiles")
        with closing(connect("CSDLQLNHASACH", user="ci_profile_manager", password=password,
                             autocommit=False)) as db:
            service = NhanVienService(NhanVienRepository(db))
            code = "ci_profile_staff"
            self.assertEqual(service.update_employee_profile(code, {"name": "  Trần Ánh  "}),
                             (code, "Trần Ánh", "Thu ngân", "0900000001"))
            self.assertEqual(service.update_employee_profile(code, {"phone": "0987654321"}),
                             (code, "Trần Ánh", "Thu ngân", "0987654321"))
            self.assertEqual(service.update_employee_profile(code, {"phone": None})[3], None)
            with self.assertRaises(LookupError):
                service.update_employee_profile("ci_missing", {"name": "An"})
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM dbo.NHAN_VIEN WHERE MANV='ci_missing'").fetchval(), 0)
            self.assertEqual(db.execute(
                "SELECT HAS_PERMS_BY_NAME('dbo.NHAN_VIEN','OBJECT','UPDATE')").fetchval(), 0)
            with self.assertRaisesRegex(pyodbc.Error, "53404"):
                db.execute("EXEC dbo.sp_SuaThongTinNhanVien 'admin',N'Đổi tên'")
            db.rollback()
        with closing(connect("CSDLQLNHASACH", user="admin", password=self.admin_password)) as db:
            row = NhanVienService(NhanVienRepository(db)).update_employee_profile(
                code, {"name": "Mai Anh", "phone": "0901234567"})
            self.assertEqual(row, (code, "Mai Anh", "Thu ngân", "0901234567"))

    def test_closing_cash_roles_boundaries_and_concurrent_writers(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from threading import Barrier
        from core.ca_lam_viec.repository import CaLamViecRepository
        from core.ca_lam_viec.service import CaLamViecService

        password = temporary_password()
        users = (
            ("ci_close_mgr", "rl_QuanLy", "Quản lý"),
            ("ci_close_acc", "rl_KeToan", "Kế toán"),
            ("ci_close_cash", "rl_ThuNgan", "Thu ngân"),
            ("ci_close_stock", "rl_NhanVienKho", "Nhân viên kho"),
            ("ci_close_wrong", "rl_QuanLy", "Kế toán"),
        )
        for login, role, label in users:
            self.master.execute(f"CREATE LOGIN [{login}] WITH PASSWORD=N'{password}'")
            execute_batches(self.database, f"""
                CREATE USER [{login}] FOR LOGIN [{login}];
                ALTER ROLE [{role}] ADD MEMBER [{login}];
                INSERT dbo.NHAN_VIEN (MANV,TENNV,VAITRO) VALUES ('{login}',N'Ca thử',N'{label}');
            """, "Closing cash roles")

        def shift(number, end_minutes):
            key = self.database.execute("""
                DECLARE @End DATETIME2 = DATEADD(MINUTE, ?, DATEADD(HOUR, 7, SYSUTCDATETIME()));
                DECLARE @Start DATETIME2 = DATEADD(HOUR,-2,@End);
                INSERT dbo.CA_LAM_VIEC (SOCA,TGMO,TGDONG,NGAYLAM,TMDAUCA)
                OUTPUT INSERTED.MACA
                VALUES (?,CAST(@Start AS TIME),CAST(@End AS TIME),CAST(@Start AS DATE),0);
            """, end_minutes, number).fetchval()
            self.addCleanup(self.database.execute, "DELETE dbo.CA_LAM_VIEC WHERE MACA=?", key)
            return key

        ended, active, race = shift(901, 0), shift(902, 60), shift(903, -10)

        def open_db(login):
            return connect("CSDLQLNHASACH", user=login, autocommit=False,
                           password=self.admin_password if login == "admin" else password)

        for login, code, actor, key, amount in (
            ("ci_close_mgr", 52104, "ci_close_mgr", active, 1),
            ("ci_close_mgr", 52101, "ci_close_mgr", ended, -1),
            ("ci_close_mgr", 52102, "ci_close_acc", ended, 1),
            ("ci_close_wrong", 52102, "ci_close_wrong", ended, 1),
            ("ci_close_acc", 52103, "ci_close_acc", -1, 1),
            ("ci_close_cash", 229, "ci_close_cash", ended, 1),
            ("ci_close_stock", 229, "ci_close_stock", ended, 1),
        ):
            with self.subTest(login=login, code=code), closing(open_db(login)) as db:
                with self.assertRaisesRegex(pyodbc.Error, str(code)):
                    db.execute("EXEC dbo.sp_ChotCa ?,?,?", key, actor, amount)
                db.rollback()

        for login, key in (("ci_close_mgr", ended), ("ci_close_acc", shift(904, -15)),
                           ("admin", shift(905, -20))):
            with closing(open_db(login)) as db:
                service = CaLamViecService(CaLamViecRepository(db))
                self.assertTrue(service.record_closing_cash(key, login, 0))
                with self.assertRaisesRegex(pyodbc.Error, "52105"):
                    service.record_closing_cash(key, login, 99)
                self.assertEqual(self.database.execute(
                    "SELECT TMCUOICA FROM dbo.CA_LAM_VIEC WHERE MACA=?", key).fetchval(), 0)

        start = Barrier(2, timeout=10)

        def attempt(login, amount):
            with closing(open_db(login)) as db:
                start.wait()
                try:
                    CaLamViecRepository(db).record_closing_cash(race, login, amount)
                    return amount
                except pyodbc.Error as exc:
                    self.assertRegex(str(exc), "52105|52106")
                    return None

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, ("ci_close_mgr", "ci_close_acc"), (15, 25)))
        self.assertEqual(results.count(None), 1)
        self.assertEqual(self.database.execute(
            "SELECT TMCUOICA FROM dbo.CA_LAM_VIEC WHERE MACA=?", race).fetchval(),
            next(value for value in results if value is not None))

    def test_shift_manager_can_register_once_and_use_the_shift_for_sales(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from core.ca_lam_viec.repository import CaLamViecRepository
        from core.hoa_don.repository import HoaDonRepository

        login, password = "ci_shift_manager", temporary_password()
        self.master.cursor().execute(f"CREATE LOGIN ci_shift_manager WITH PASSWORD=N'{password}';")
        execute_batches(self.database, """
            CREATE USER ci_shift_manager FOR LOGIN ci_shift_manager;
            ALTER ROLE rl_QuanLy ADD MEMBER ci_shift_manager;
            INSERT dbo.NHAN_VIEN (MANV,TENNV,VAITRO)
            VALUES ('ci_shift_manager',N'Quản lý ca',N'Quản lý');
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
            VALUES ('CI-SHIFT',N'Sách',N'Cuốn',100,60,10,0);
            -- Simulate two overlapping shifts left by an older version.
            DECLARE @Start DATETIME2 = DATEADD(HOUR,-1,DATEADD(HOUR, 7, SYSUTCDATETIME()));
            INSERT dbo.CA_LAM_VIEC (SOCA,TGMO,TGDONG,NGAYLAM,TMDAUCA)
            VALUES (81,CONVERT(TIME,@Start),CONVERT(TIME,DATEADD(HOUR,2,@Start)),CONVERT(DATE,@Start),0),
                   (82,CONVERT(TIME,@Start),CONVERT(TIME,DATEADD(HOUR,3,@Start)),CONVERT(DATE,@Start),0);
        """, "Manager and legacy shifts")
        ids = [row[0] for row in self.database.cursor().execute(
            "SELECT MACA FROM dbo.CA_LAM_VIEC WHERE SOCA IN (81,82) ORDER BY SOCA")]
        self.assertEqual(len(ids), 2)

        def manager_connection():
            return closing(connect("CSDLQLNHASACH", user=login, password=password))

        def register(shift_id):
            with manager_connection() as db:
                try:
                    CaLamViecRepository(db).register_current_shift(shift_id, login)
                    return shift_id
                except pyodbc.Error as exc:
                    self.assertIn("(52007)", str(exc))
                    return None

        with ThreadPoolExecutor(2) as pool:
            winners = [key for key in pool.map(register, ids) if key is not None]
        self.assertEqual(len(winners), 1)
        shift_id = winners[0]
        with manager_connection() as db:
            repo = CaLamViecRepository(db)
            self.assertEqual([row[0] for row in repo.list_current_shifts() if row[7]], [shift_id])
            self.assertTrue(repo.get_shift_detail(shift_id)["is_registered"])
            self.assertEqual([row[0] for row in repo.get_shift_roster(shift_id)], [login])
            with self.assertRaisesRegex(pyodbc.Error, "52006"):
                repo.register_current_shift(shift_id, login)
            with self.assertRaisesRegex(pyodbc.Error, "52001"):
                repo.register_current_shift(shift_id, "admin")
            invoices = HoaDonRepository(db)
            sale = invoices.get_employee_and_active_shift(login)
            self.assertEqual(sale["active_shift"]["maca"], shift_id)
            code = invoices.create_invoice({
                **sale, "cash": 100, "cart": {"CI-SHIFT": {"quantity": 1, "price": 100, "vat": 0}},
            })
            row = self.database.cursor().execute("SELECT MANV,MACA FROM dbo.HOA_DON WHERE MAHD=?", code).fetchone()
            self.assertEqual(tuple(row), (login, shift_id))

    def test_vietnam_time_upgrade_shifts_only_utc_fields_once(self):
        from backend.online_database import require_vietnam_clock
        from scripts.export_timezone_update import build_update

        # Keep this fixture isolated from all live checkout/session tests.
        db = connect()
        self.addCleanup(db.close)
        source = (ROOT / "database/script.sql").read_text(encoding="utf-8-sig")
        source = source.replace("CSDLQLNHASACH", "BookHub_Time_CI")
        source = source.replace("NGAYXUAT DATETIME NOT NULL DEFAULT (DATEADD(HOUR, 7, SYSUTCDATETIME()))",
                                "NGAYXUAT DATETIME NOT NULL DEFAULT GETDATE()")
        source = source.replace("DEFAULT (DATEADD(HOUR, 7, SYSUTCDATETIME()))", "DEFAULT (SYSUTCDATETIME())")
        execute_batches(db, source, "isolated legacy clocks")
        execute_batches(db, """
            EXEC sys.sp_dropextendedproperty @name=N'BookHub.TimeZone';
            INSERT dbo.BOOKHUB_WEB_SESSION(SESSION_HASH,USERNAME,SQL_PASSWORD_CIPHER,PRINCIPAL_JSON,
                                          CSRF_TOKEN,CREATED_AT,LAST_SEEN_AT,EXPIRES_AT)
            VALUES (REPLICATE('A',64),'admin','test',N'{}','test',
                    '2026-12-31T16:59:59.999','2026-12-31T17:00:00','2026-12-31T17:15:00');
            INSERT dbo.PHIEU_XUAT(MAPXK,KHOA_GUI,NGAYXUAT,MANV,LOAI)
                VALUES ('TZ-1',NEWID(),'2027-01-01T00:00:00','admin','HUY');
        """, "legacy rows")
        with self.assertRaisesRegex(RuntimeError, "GMT"):
            require_vietnam_clock(db)
        upgrade = build_update()
        for _ in range(2):
            execute_batches(db, upgrade, "upgrade to GMT+7")
            require_vietnam_clock(db)
            times = db.execute("SELECT CREATED_AT,LAST_SEEN_AT,EXPIRES_AT FROM dbo.BOOKHUB_WEB_SESSION").fetchone()
            self.assertEqual(tuple(times), (datetime(2026, 12, 31, 23, 59, 59, 999000),
                                            datetime(2027, 1, 1), datetime(2027, 1, 1, 0, 15)))
            self.assertEqual(db.execute("SELECT NGAYXUAT FROM dbo.PHIEU_XUAT").fetchval(), datetime(2027, 1, 1))
        db.execute("INSERT dbo.PHIEU_XUAT(MAPXK,KHOA_GUI,MANV,LOAI) VALUES ('TZ-2',NEWID(),'admin','HUY');")
        delta = db.execute("""
            SELECT DATEDIFF(second, SYSUTCDATETIME(), NGAYXUAT) FROM dbo.PHIEU_XUAT WHERE MAPXK='TZ-2'
        """).fetchval()
        self.assertAlmostEqual(delta, 7 * 3600, delta=10)

    def test_verified_backup_restores_data_and_service_role_in_isolation(self):
        """Run the PowerShell scripts' SQL batches in the disposable SQL Server container."""
        from contextlib import closing

        def script_sql(name, **values):
            source = (ROOT / "scripts" / name).read_text(encoding="utf-8-sig")
            sql = source.split('$query = @"', 1)[1].split('"@', 1)[0]
            for key, value in values.items():
                sql = sql.replace("$" + key, value.replace("'", "''"))
            self.assertNotIn("$", sql)
            return sql

        directory = self.master.cursor().execute(
            "SELECT CONVERT(nvarchar(4000), SERVERPROPERTY('InstanceDefaultDataPath'));"
        ).fetchval()
        self.assertTrue(directory)
        sep = "/" if directory.startswith("/") else "\\"
        target = "BookHub_RestoreVerify_" + uuid.uuid4().hex
        directory = directory.rstrip("/\\")
        backup = directory + sep + target + ".bak"
        source = "CSDLQLNHASACH"
        snapshot = """
            SELECT COUNT_BIG(*), CHECKSUM_AGG(BINARY_CHECKSUM(MADH, TRANGTHAI, TRANGTHAI_THANH_TOAN))
            FROM dbo.DON_HANG_ONLINE;
        """
        expected = tuple(self.database.cursor().execute(snapshot).fetchone())
        execute_batches(self.master, script_sql("backup_database.ps1", sqlDatabase=source,
                                                sqlPath=backup), "backup and verify")
        restore = script_sql("restore_database_test.ps1", sqlBackupFile=backup,
                             sqlRestoreDirectory=directory, sqlTargetDatabase=target, keepDatabase="1")
        restore = restore.replace("@RestoreDirectory + N'\\'", f"@RestoreDirectory + N'{sep}'")
        execute_batches(self.master, restore, "restore and CHECKDB")
        try:
            self.assertNotEqual(self.master.cursor().execute(
                "SELECT DB_ID(?)", target).fetchval(), self.master.cursor().execute("SELECT DB_ID(?)", source).fetchval())
            with closing(connect(target, user="bookhub_online_api", password=self.service_password)) as db:
                self.assertEqual(tuple(db.cursor().execute(snapshot).fetchone()), expected)
                rights = db.cursor().execute("""
                    SELECT IS_ROLEMEMBER('rl_OnlineStoreApi'), IS_ROLEMEMBER('db_owner'),
                           IS_SRVROLEMEMBER('sysadmin'), HAS_PERMS_BY_NAME(DB_NAME(), 'DATABASE','ALTER'),
                           HAS_PERMS_BY_NAME('dbo.VAN_DON','OBJECT','UPDATE'),
                           HAS_PERMS_BY_NAME('dbo.SAN_PHAM','OBJECT','UPDATE'),
                           HAS_PERMS_BY_NAME('dbo.sp_DongBoGHN','OBJECT','EXECUTE');
                """).fetchone()
                self.assertEqual(tuple(rights), (1, 0, 0, 0, 0, 0, 1))
                # An unused test shop keeps both real worker scans local to the restored copy.
                self.assertEqual(db.cursor().execute(
                    "SELECT COUNT(*) FROM dbo.GHN_DON_HANG WHERE SHOP_ID=2147483646;"
                ).fetchval(), 0)
            self._check_backend_restart(target)
            # The refusal path must leave the existing database intact, even in CATCH.
            with self.assertRaisesRegex(RuntimeError, "51000"):
                execute_batches(self.master, restore, "duplicate restore")
            self.assertIsNotNone(self.master.cursor().execute("SELECT DB_ID(?)", target).fetchval())
        finally:
            execute_batches(self.master, f"""
                IF DB_ID(N'{target}') IS NOT NULL BEGIN
                    ALTER DATABASE [{target}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
                    DROP DATABASE [{target}];
                END;
            """, "drop isolated copy")
        self.assertEqual(tuple(self.database.cursor().execute(snapshot).fetchone()), expected)

    def _check_backend_restart(self, target):
        import socket
        import subprocess
        import sys
        import tempfile
        import httpx
        from cryptography.fernet import Fernet

        self.assertRegex(target, r"^BookHub_RestoreVerify_[a-f0-9]{32}$")
        settings = {key: value for key, value in os.environ.items() if not key.startswith(("BOOKSTORE_", "BOOKHUB_"))}
        settings.update(
            BOOKSTORE_ONLINE_SQL_USER="bookhub_online_api", BOOKSTORE_ONLINE_SQL_PASSWORD=self.service_password,
            BOOKSTORE_SQL_DATABASE=target, BOOKSTORE_SQL_SERVER=SQL_SERVER, BOOKSTORE_SQL_ENCRYPT="no",
            BOOKSTORE_API_HOST="127.0.0.1", BOOKSTORE_API_WORKERS="1",
            BOOKSTORE_SESSION_ENCRYPTION_KEY=Fernet.generate_key().decode(),
            BOOKSTORE_GHN_ENV="staging", BOOKSTORE_GHN_TOKEN=secrets.token_hex(16),
            BOOKSTORE_GHN_SHOP_ID="2147483646",
        )
        with httpx.Client(trust_env=False, timeout=3) as client:
            csrf = None
            for _ in range(2):
                with socket.socket() as listener:
                    listener.bind(("127.0.0.1", 0))
                    port = listener.getsockname()[1]
                base = f"http://127.0.0.1:{port}/api/v1"
                with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryFile() as console:
                    env = dict(settings, BOOKSTORE_LOG_DIR=folder, BOOKSTORE_API_PORT=str(port))
                    process = subprocess.Popen([sys.executable, "-m", "backend"], cwd=ROOT, env=env,
                                               stdout=console, stderr=subprocess.STDOUT)
                    try:
                        deadline = time.monotonic() + 25
                        while time.monotonic() < deadline:
                            self.assertIsNone(process.poll(), "Backend exited before startup")
                            logs = "".join(path.read_text(encoding="utf-8") for path in Path(folder).glob("*.log"))
                            if ("GHN tracking first scan completed" in logs and
                                    "Order expiry and completion first scan completed" in logs):
                                try:
                                    if client.get(base + "/health/ready").status_code == 200:
                                        break
                                except httpx.ConnectError:
                                    pass
                            time.sleep(0.2)
                        else:
                            self.fail("Backend or background scans failed: " + logs[-800:])
                        response = client.get(base + "/storefront/session")
                        self.assertEqual(response.status_code, 200)
                        current = response.json()["csrf_token"]
                        if csrf is not None:
                            self.assertTrue(secrets.compare_digest(csrf, current), "Session lost on restart")
                        csrf = current
                        probe = client.get(base + "/health/live?vnp_SecureHash=private-query",
                                           headers={"Cookie": "probe=private-cookie"})
                        self.assertEqual(probe.status_code, 200)
                    finally:
                        process.terminate()
                        try:
                            process.wait(timeout=12)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()
                    console.seek(0)
                    logs = "".join(path.read_text(encoding="utf-8") for path in Path(folder).glob("*.log"))
                    for output in (console.read().decode("utf-8", errors="replace"), logs):
                        self.assertEqual(output.count(probe.headers["x-request-id"]), 1)
                        self.assertIn("method=GET path=/api/v1/health/live status=200 duration_ms=", output)
                        self.assertNotIn("private-query", output)
                        self.assertNotIn("private-cookie", output)

    def test_catalog_and_optional_transactions_are_independent_and_repeatable(self):
        from backend.online_security import verify_password
        from scripts.bookhub_seed import catalog_sql, demo_sql

        password = temporary_password()
        catalog, demo = catalog_sql(), demo_sql(password)
        self.assertNotIn(password, demo)
        for with_admin in (True, False):
            with self.subTest(with_admin=with_admin):
                db = connect()
                self.addCleanup(db.close)
                rename = {"CSDLQLNHASACH": "CSDLQLNHASACH_CI_SEED_" + str(int(with_admin))}
                install = dict(rename)
                if not with_admin:
                    install["VALUES ('admin', N'Quản trị viên', N'Quản trị hệ thống', NULL);"] = (
                        "SELECT 'admin', N'Admin', N'Admin', NULL WHERE 1=0;"
                    )
                schema, objects = (ROOT / "database/script.sql").read_text(encoding="utf-8-sig").split("-- BEGIN SQL_OBJECTS")
                for old, new in install.items():
                    self.assertIn(old, schema)
                    schema = schema.replace(old, new)
                execute_batches(db, schema, "schema before SQL objects")
                with self.assertRaisesRegex(RuntimeError, "52118"):
                    execute_batches(db, catalog, "catalog before SQL objects")
                execute_batches(db, objects.replace("CSDLQLNHASACH", rename["CSDLQLNHASACH"]), "SQL objects")
                cursor = db.cursor()

                def employees():
                    return [tuple(row) for row in cursor.execute("SELECT * FROM dbo.NHAN_VIEN ORDER BY MANV")]

                def count(table):
                    return cursor.execute(f"SELECT COUNT(*) FROM dbo.{table}").fetchone()[0]

                before = employees()
                self.assertEqual(len(before), int(with_admin))
                with self.assertRaisesRegex(RuntimeError, "52111"):
                    execute_batches(db, demo, "demo without catalog")
                cursor.execute("INSERT dbo.TAC_GIA(MATG,TENTG) VALUES ('CI-AUTHOR',N'Gosho Aoyama');")
                if not with_admin:
                    # Deleted codes still count and crossing 999 must not wrap to 000.
                    cursor.execute("INSERT dbo.THE_LOAI(MATL,TENTL,IS_DELETED) VALUES ('TL999',N'Archived',1);")
                execute_batches(db, catalog, "catalog")
                self.assertEqual(employees(), before)
                self.assertEqual(count("KHACH_HANG"), 0)
                self.assertEqual(count("SACH"), 470)
                self.assertEqual(count("SAN_PHAM_KHAC"), 30)
                self.assertEqual(cursor.execute("""
                    SELECT COUNT(*) FROM dbo.SAN_PHAM
                    WHERE SLTON=0 AND GIANHAP=0 AND HIEN_THI_ONLINE=1;
                """).fetchone()[0], 500)
                self.assertEqual(cursor.execute(
                    "SELECT COUNT(*) FROM dbo.THUOC_TG WHERE MATG='CI-AUTHOR';"
                ).fetchone()[0], 55)
                # Preserve edits to pre-existing stock and abort the whole second file.
                cursor.execute("UPDATE dbo.SAN_PHAM SET SLTON=1 WHERE MASP='SP500';")
                with self.assertRaisesRegex(RuntimeError, "52111"):
                    execute_batches(db, demo, "edited stock")
                self.assertEqual(count("KHACH_HANG"), 0)
                cursor.execute("UPDATE dbo.SAN_PHAM SET SLTON=0 WHERE MASP='SP500';")
                execute_batches(db, demo, "demo")
                stock = cursor.execute("SELECT SUM(SLTON) FROM dbo.SAN_PHAM").fetchone()[0]
                self.assertGreater(stock, 0)
                cursor.execute("UPDATE dbo.KHACH_HANG SET HOTEN=N'Changed' WHERE EMAIL='kh001@bookhub.test';")
                execute_batches(db, catalog, "repeat catalog")
                execute_batches(db, demo, "repeat demo")
                self.assertEqual(employees(), before)
                self.assertEqual(cursor.execute("SELECT SUM(SLTON) FROM dbo.SAN_PHAM").fetchone()[0], stock)
                for table, expected in {
                    "SAN_PHAM": 500, "KHACH_HANG": 150, "DIA_CHI_KHACH_HANG": 150,
                    "TINH_THANH": 1, "PHUONG_XA": 1,
                    "GIO_HANG": 75, "PHIEU_NHAP": 25, "HOA_DON": 600,
                    "PHIEU_DOI_TRA": 30 if with_admin else 0, "LAMCA": 120 if with_admin else 0,
                    "DON_HANG_ONLINE": 300, "GIAO_DICH_THANH_TOAN": 300, "VAN_DON": 240,
                }.items():
                    self.assertEqual(count(table), expected, table)
                if with_admin:
                    self.check_report_reconciliation(db, stock)
                name, encoded = cursor.execute("""
                    SELECT HOTEN,MATKHAU_HASH FROM dbo.KHACH_HANG WHERE EMAIL='kh001@bookhub.test';
                """).fetchone()
                self.assertEqual(name, "Changed")
                self.assertTrue(verify_password(password, encoded))
                self.assertEqual(cursor.execute(
                    "SELECT COUNT(DISTINCT MATKHAU_HASH) FROM dbo.KHACH_HANG"
                ).fetchone()[0], 150)
                for code, in cursor.execute("SELECT MAKH FROM dbo.KHACH_HANG"):
                    self.assertRegex(code, r"^KH[0-9A-F]{12}4[0-9A-F]{3}[89AB][0-9A-F]$")
                for code, in cursor.execute("SELECT MADH FROM dbo.DON_HANG_ONLINE"):
                    self.assertRegex(code, r"^DH[0-9A-F]{12}4[0-9A-F]{3}[89AB][0-9A-F]{3}$")
                self.assertEqual(cursor.execute("""
                    SELECT COUNT(*) FROM dbo.DON_HANG_ONLINE d
                    JOIN dbo.vw_DiaGioiDonHang dg ON dg.MAPX=d.MAPX
                    JOIN dbo.vw_DiaChiKhachHang a ON a.MAKH=d.MAKH AND a.MACDINH=1
                    WHERE dbo.fn_MoiTruongGHN()='staging' AND a.MATT=dg.MATT
                      AND a.MAPX=dg.MAPX AND a.TENTT=dg.TENTT
                      AND a.TENPX=dg.TENPX AND a.DIACHI_CHI_TIET=d.DIA_CHI_GIAO_HANG
                """).fetchone()[0], 300)
                # The same mapping is reusable, but conflicts must leave both codes unchanged.
                cursor.execute("EXEC dbo.sp_LuuDiaGioi 'staging',1000001,1003646,N'Hồ Chí Minh',N'Phường Vũng Tàu';")
                for args, error in (
                    ("'production',1000001,1003646,N'Hồ Chí Minh',N'Phường Vũng Tàu'", "54107"),
                    ("'staging',1000001,1003646,N'New city',N'Phường Vũng Tàu'", "54106"),
                    ("'staging',1000001,1003646,N'Hồ Chí Minh',N'New ward'", "54106"),
                    ("'staging',1000002,1003646,N'Other city',N'Phường Vũng Tàu'", "54106"),
                ):
                    with self.assertRaisesRegex(pyodbc.Error, error):
                        cursor.execute("EXEC dbo.sp_LuuDiaGioi " + args)
                self.assertEqual(count("TINH_THANH"), 1)
                self.assertEqual(count("PHUONG_XA"), 1)
                self.assertEqual(cursor.execute("""
                    SELECT COUNT(*) FROM dbo.DON_HANG_ONLINE d
                    JOIN dbo.vw_DiaGioiDonHang dg ON dg.MAPX=d.MAPX
                    WHERE dg.TENTT=N'Hồ Chí Minh' AND dg.TENPX=N'Phường Vũng Tàu';
                """).fetchval(), 300)
                self.assertEqual(cursor.execute("""
                    SELECT COUNT(*) FROM dbo.SAN_PHAM WHERE MO_TA IS NOT NULL;
                """).fetchone()[0], 0)
                self.assertEqual(cursor.execute("""
                    SELECT COUNT(*) FROM dbo.DON_HANG_ONLINE WHERE MAKH IS NOT NULL AND SESSION_KEY IS NULL;
                """).fetchval(), 300)
                self.assertEqual(execute_batches(db, "DBCC CHECKCONSTRAINTS WITH ALL_CONSTRAINTS, NO_INFOMSGS;",
                                                 "seed constraints"), [])
                self.check_seed_codes(cursor, rename["CSDLQLNHASACH"], with_admin)
                self.check_seed_integrity(cursor, with_admin)
                self.check_seed_measurements(cursor)
                cursor.close()

    def check_seed_measurements(self, cursor):
        from backend.ghn_orders import measured_items
        from scripts.bookhub_seed import measurements, read_catalog

        actual = {code: tuple(values) for code, *values in cursor.execute("""
            SELECT MASP, KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM FROM dbo.SAN_PHAM;
        """)}
        self.assertEqual(actual, {r["id"]: measurements(r) for r in read_catalog()})
        self.assertEqual(measured_items(cursor, {"SP068": 2}), [
            (2, dict(weight_g=135, length_mm=176, width_mm=113, height_mm=11)),
        ])

    def check_seed_integrity(self, cursor, with_admin):
        violations = {
            "CK_GIU_HANG_DH_XUAT": """
                UPDATE dbo.GIU_HANG_DON_HANG SET GIAVON_XUAT=NULL WHERE TRANGTHAI='DA_XUAT';
            """,
            "CK_CT_DH_ONLINE_TIEN_GIAM": """
                UPDATE dbo.CHI_TIET_DON_HANG_ONLINE SET TIEN_GIAM=DONGIA*SOLUONG+1;
            """,
            "CK_DH_ONLINE_CHU_SO_HUU": """
                UPDATE dbo.DON_HANG_ONLINE SET SESSION_KEY=REPLICATE('a',64) WHERE MAKH IS NOT NULL;
            """,
            "CK_GIO_HANG_CHU_SO_HUU": """
                INSERT dbo.GIO_HANG(MAKH, SESSION_KEY, TRANGTHAI)
                SELECT TOP (1) MAKH, 'two-owners', 'DA_HUY' FROM dbo.KHACH_HANG;
            """,
            "CK_KHACH_HANG_TAI_KHOAN": """
                UPDATE dbo.KHACH_HANG SET YEU_CAU_XAC_THUC_EMAIL=1 WHERE EMAIL='kh001@bookhub.test';
            """,
            "UX_PHIEU_NHAP_NCC_HOA_DON": """
                INSERT dbo.PHIEU_NHAP(MAPN, NGAYNHAP, LOAIPHIEUNHAP, MANCC, SHDNCC)
                SELECT 'PN-DUP', NGAYNHAP, LOAIPHIEUNHAP, MANCC, SHDNCC
                FROM dbo.PHIEU_NHAP WHERE MAPN='PN000001';
            """,
            "UQ_CA_NGAY_SOCA": """
                INSERT dbo.CA_LAM_VIEC(SOCA, TGMO, TGDONG, NGAYLAM, TMDAUCA)
                SELECT TOP (1) SOCA, TGMO, TGDONG, DATEADD(hour, 6, CAST(NGAYLAM AS datetime)), 0
                FROM dbo.CA_LAM_VIEC;
            """,
            "51023": """
                INSERT dbo.SACH(MASP,MANXB) SELECT TOP (1) 'SP500',MANXB FROM dbo.NHA_XUAT_BAN;
            """,
            "51024": """
                INSERT dbo.SAN_PHAM_KHAC(MASP,MATH) SELECT TOP (1) 'SP001',MATH FROM dbo.THUONG_HIEU;
            """,
        }
        if with_admin:
            violations.update({
                "CK_CTDT_DOI_HANG_LOI": """
                    UPDATE dbo.CHI_TIET_DOI_TRA SET TINHTRANGHANG=1, HINH_THUC_XU_LY=1;
                """,
                "51022": """
                    INSERT dbo.CHI_TIET_DOI_TRA(MASP, MAPDT, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY)
                    SELECT TOP (1) S.MASP, P.MAPDT, 1, 1, 0 FROM dbo.SAN_PHAM S CROSS JOIN dbo.PHIEU_DOI_TRA P
                    WHERE NOT EXISTS (SELECT 1 FROM dbo.CHI_TIET_HOA_DON C WHERE C.MASP=S.MASP AND C.MAHD=P.MAHD);
                """,
                "FK_HD_LAMCA": """
                    DELETE FROM dbo.LAMCA WHERE MACA=(SELECT TOP (1) MACA FROM dbo.HOA_DON WHERE MACA IS NOT NULL);
                """,
            })
        for constraint, sql in violations.items():
            with self.subTest(constraint=constraint, with_admin=with_admin):
                with self.assertRaisesRegex(pyodbc.Error, constraint):
                    cursor.execute(sql)

        cursor.execute("""
            INSERT dbo.CA_LAM_VIEC(SOCA, TGMO, TGDONG, NGAYLAM, TMDAUCA)
            VALUES (3, '22:00:00.125', '06:00:00.250', '20991231', 0);
        """)
        duration = cursor.execute("""
            SELECT DATEDIFF(millisecond, StartAt, EndAt) FROM dbo.vw_ThongTinCaLamViec
            WHERE NGAYLAM='20991231' AND SOCA=3;
        """).fetchone()[0]
        self.assertEqual(duration, 8 * 3600 * 1000 + 125)

        # Isolate the stock effects of online dispatch and return in a disposable seed DB.
        order, product, receipt = cursor.execute("""
            SELECT TOP (1) G.MADH, G.MASP, CT.MAPN
            FROM dbo.GIU_HANG_DON_HANG G
            JOIN dbo.DON_HANG_ONLINE D ON D.MADH=G.MADH
            JOIN dbo.CHI_TIET_PHIEU_NHAP CT ON CT.MASP=G.MASP
            WHERE G.TRANGTHAI='DA_XUAT' AND D.NGAY_NHAP_LAI IS NULL;
        """).fetchone()
        cursor.execute("UPDATE dbo.PHIEU_NHAP SET NGAYNHAP='20990101' WHERE MAPN=?", receipt)

        def later_movement():
            rows = cursor.execute("EXEC dbo.sp_KiemTraLichSuKhoSauPhieuNhap ?", receipt).fetchall()
            return dict((row[0], bool(row[1])) for row in rows)[product]

        self.assertFalse(later_movement())
        cursor.execute("""
            UPDATE dbo.GIU_HANG_DON_HANG SET NGAYCAPNHAT='20990102' WHERE MADH=? AND MASP=?;
        """, order, product)
        self.assertTrue(later_movement())
        cursor.execute("UPDATE dbo.PHIEU_NHAP SET NGAYNHAP='20990103' WHERE MAPN=?", receipt)
        self.assertFalse(later_movement())
        cursor.execute("UPDATE dbo.DON_HANG_ONLINE SET NGAY_NHAP_LAI='20990104' WHERE MADH=?", order)
        self.assertTrue(later_movement())
        cursor.execute("UPDATE dbo.SAN_PHAM SET GIANHAP=GIANHAP+1234 WHERE MASP=?", product)
        issued, returned, cost = cursor.execute("""
            SELECT SUM(V.GT_XUAT), SUM(V.GT_NHAP), MAX(G.GIAVON_XUAT * CT.SOLUONG)
            FROM dbo.vw_BienDongKho V
            JOIN dbo.GIU_HANG_DON_HANG G ON G.MADH=V.CHUNG_TU AND G.MASP=V.MASP
            JOIN dbo.CHI_TIET_DON_HANG_ONLINE CT ON CT.MADH=G.MADH AND CT.MASP=G.MASP
            WHERE V.CHUNG_TU=? AND V.MASP=?;
        """, order, product).fetchone()
        self.assertGreater(cost, 0)
        self.assertEqual((issued, returned), (cost, cost))

    def check_seed_codes(self, cursor, database, with_admin):
        from core.catalog_config import CATALOGS
        from core.danh_muc.repository import CatalogRepository
        from core.nha_cung_cap.repository import NhaCungCapRepository
        from core.san_pham.repository import SanPhamRepository

        def sequence(table, column, prefix, width, first=1):
            codes = {r[0] for r in cursor.execute(f"SELECT {column} FROM dbo.{table}")} - {"CI-AUTHOR"}
            numbers = range(first, first + len(codes))
            self.assertEqual(codes, {f"{prefix}{n:0{width}d}" for n in numbers}, table)
            return f"{prefix}{numbers.stop:0{width}d}"

        self.assertEqual(sequence("SAN_PHAM", "MASP", "SP", 3), "SP501")
        self.assertEqual(sequence("NHA_CUNG_CAP", "MANCC", "NCC", 3), "NCC006")
        self.assertEqual(sequence("PHIEU_NHAP", "MAPN", "PN", 6), "PN000026")
        self.assertEqual(sequence("HOA_DON", "MAHD", "HD", 6), "HD000601")
        self.assertEqual(sequence("PHIEU_DOI_TRA", "MAPDT", "PDT", 6),
                         "PDT000031" if with_admin else "PDT000001")
        admin = connect(database, user="admin", password=self.admin_password)
        self.addCleanup(admin.close)
        self.assertEqual(SanPhamRepository(admin).preview_next_product_code(), "SP501")
        self.assertEqual(NhaCungCapRepository(admin).preview_next_code(), "NCC006")
        self.assertEqual({r[0] for r in admin.cursor().execute("SELECT MAKM FROM dbo.CHUONG_TRINH_KM")},
                         {"QUAY5", "QUAY10", "QUAY15"})
        for key, info in CATALOGS.items():
            first = 999 if key == "genres" and not with_admin else 1
            expected = sequence(info["table"], info["id_column"], info["code_prefix"], 3, first)
            self.assertEqual(CatalogRepository(admin, key).preview_next_code(), expected)

        if not with_admin:
            return
        # Issue the next documents in the disposable CI database using the actual procedures.
        c = admin.cursor()
        self.addCleanup(c.close)

        def issue_documents(receipt, invoice, voucher):
            self.assertEqual(c.execute("""
                EXEC dbo.sp_TaoPhieuNhap @MANCC='NCC001', @LOAIPHIEUNHAP=N'Nhập hàng', @MANV='admin',
                    @ChiTietJson=N'[{"product_code":"SP001","quantity":1,"price":10000,"vat":0}]';
            """).fetchone()[0], receipt)
            self.assertEqual(c.execute("""
                DECLARE @items nvarchar(max) = (SELECT MASP AS product_code, 1 AS quantity,
                    GIABAN AS price, VAT AS vat FROM dbo.SAN_PHAM WHERE MASP='SP001' FOR JSON PATH);
                EXEC dbo.sp_TaoHoaDon @MANV='admin', @TIENKHACHDUA=1000000, @ChiTietJson=@items;
            """).fetchone()[0], invoice)
            self.assertEqual(c.execute("""
                EXEC dbo.sp_TaoPhieuDoiTra @MAHD=?, @LY_DO=N'Hoàn sách', @MANV='admin',
                    @ChiTietJson=N'[{"product_code":"SP001","quantity":1,"condition":1,"action":0}]';
            """, invoice).fetchone()[0], voucher)

        issue_documents("PN000026", "HD000601", "PDT000031")
        # Six digits are minimum padding, not a limit. Do not wrap to 000000.
        cursor.execute("""
            INSERT dbo.PHIEU_NHAP(MAPN, NGAYNHAP, LOAIPHIEUNHAP, MANCC)
                VALUES ('PN999999', DATEADD(HOUR, 7, SYSUTCDATETIME()), N'Nhập hàng', 'NCC001');
            INSERT dbo.HOA_DON(MAHD, NGAYLAP, TIENKHACHDUA, TRANGTHAI)
                VALUES ('HD999999', DATEADD(HOUR, 7, SYSUTCDATETIME()), 0, 1);
            INSERT dbo.PHIEU_DOI_TRA(MAPDT, NGAY_DOI_TRA, LY_DO, TONG_TIEN_HOAN, MAHD, MANV)
                VALUES ('PDT999999', DATEADD(HOUR, 7, SYSUTCDATETIME()), N'Kiểm tra mã', 0, 'HD999999', 'admin');
        """)
        issue_documents("PN1000000", "HD1000000", "PDT1000000")
        issue_documents("PN1000001", "HD1000001", "PDT1000001")

    def test_install_rejects_existing_database_and_incomplete_schema(self):
        # Use fresh connections because SSMS-style scripts set NOEXEC on failure.
        db = connect()
        self.addCleanup(db.close)
        with self.assertRaisesRegex(RuntimeError, "đã tồn tại"):
            execute_file(db, "database/script.sql")

        incomplete = connect()
        self.addCleanup(incomplete.close)
        execute_batches(incomplete, "CREATE DATABASE CSDLQLNHASACH_CI_EMPTY;", "empty database")
        with self.assertRaisesRegex(RuntimeError, "Chưa cài đủ cấu trúc BookHub"):
            objects = (ROOT / "database/script.sql").read_text(encoding="utf-8-sig").split("-- BEGIN SQL_OBJECTS")[1]
            execute_batches(incomplete, objects.replace("CSDLQLNHASACH", "CSDLQLNHASACH_CI_EMPTY"), "incomplete schema")

    def test_install_rejects_padded_ghn_environment_before_creating_database(self):
        name = "CSDLQLNHASACH_CI_BAD_ENV"
        for env in ("staging ", "production "):
            with self.subTest(environment=env):
                db = connect()
                self.addCleanup(db.close)
                with self.assertRaisesRegex(RuntimeError, "@GhnEnv"):
                    execute_file(db, "database/script.sql", {
                        "CSDLQLNHASACH": name,
                        "@GhnEnv VARCHAR(20) = 'staging'": f"@GhnEnv VARCHAR(20) = '{env}'",
                    })
                self.assertIsNone(self.master.cursor().execute("SELECT DB_ID(?)", name).fetchval())

    def test_ghn_rejects_padded_names_on_first_write_and_reuse(self):
        c = self.database.cursor()
        save = "EXEC dbo.sp_LuuDiaGioi ?, 9001, 9002, ?, ?;"
        for existing in (False, True):
            if existing:
                c.execute(save, "staging", "Tỉnh A", "Xã B")
            for env, province, ward, error in (
                ("staging ", "Tỉnh A", "Xã B", "54107"),
                ("staging", "Tỉnh A ", "Xã B", "54106"),
                ("staging", "Tỉnh A", "Xã B ", "54106"),
                ("staging", "A" * 100 + " ", "Xã B", "54106"),
                ("staging", "Tỉnh A", "B" * 120 + " ", "54106"),
            ):
                with self.subTest(existing=existing, env=env, province=province, ward=ward):
                    with self.assertRaisesRegex(pyodbc.Error, error):
                        c.execute(save, env, province, ward)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM dbo.TINH_THANH WHERE MATT=9001").fetchval(),
                             int(existing))
        with self.assertRaisesRegex(pyodbc.Error, "547"):
            c.execute("INSERT dbo.TINH_THANH (MATT,TENTT) VALUES (9003,N'Tỉnh C ');")
        with self.assertRaisesRegex(pyodbc.Error, "547"):
            c.execute("INSERT dbo.PHUONG_XA (MAPX,TENPX,MATT) VALUES (9004,N'Xã D ',9001);")

    def test_ghn_known_locations_do_not_block_checkout_during_address_save(self):
        from backend.reservations import lock_stock

        save = "EXEC dbo.sp_LuuDiaGioi 'staging', 9100, ?, N'Tỉnh A', ?;"
        wards = [(9101, "Xã B"), (9102, "Xã C")]
        for ward in wards:
            self.database.cursor().execute(save, *ward)

        def shop():
            db = connect("CSDLQLNHASACH", user="bookhub_online_api",
                         password=self.service_password, autocommit=False)
            self.addCleanup(db.close)
            self.addCleanup(db.rollback)
            return db.cursor()

        # Leave the address transaction open while checkout holds the stock lock.
        address, checkout = shop(), shop()
        address.execute("SELECT MAPX FROM dbo.vw_DiaGioiDonHang WHERE MAPX=9101").fetchone()
        address.execute(save, *wards[0])
        self.assertGreater(address.execute("SELECT @@TRANCOUNT").fetchval(), 0)
        checkout.execute("SET LOCK_TIMEOUT 1500;")
        self.assertTrue(lock_stock(checkout))
        for ward in reversed(wards):
            checkout.execute(save, *ward)

    def test_ghn_concurrent_first_write_preserves_one_mapping(self):
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from threading import Barrier

        ready = Barrier(4, timeout=15)

        def save(name):
            with closing(connect("CSDLQLNHASACH", user="bookhub_online_api",
                                 password=self.service_password)) as db:
                c = db.cursor()
                c.execute("SET LOCK_TIMEOUT 5000;")
                ready.wait()
                try:
                    c.execute("EXEC dbo.sp_LuuDiaGioi 'staging',9200,9201,N'Tỉnh A',?;", name)
                    return name
                except pyodbc.Error as exc:
                    self.assertIn("(54106)", str(exc))
                    return None

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(save, ["Xã B", "Xã C"] * 2))
        rows = self.database.cursor().execute(
            "SELECT TENPX FROM dbo.vw_DiaGioiDonHang WHERE MATT=9200 AND MAPX=9201"
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertCountEqual(results, [rows[0][0], rows[0][0], None, None])

    def test_label_overrides_and_shop_permissions(self):
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            db.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE)
                    VALUES ('LBL',N'Sách',N'Cuốn',5000,0,100,1);
                INSERT dbo.NHAN_SAN_PHAM_SHOP(MASP,XU_HUONG) VALUES ('LBL',1);
            """)
            c = db.cursor()
            c.execute("EXECUTE AS USER=N'bookhub_online_api'")
            row = c.execute("SELECT XU_HUONG,THU_TU_NHAP,THU_TU_BAN FROM dbo.vw_NhanShop WHERE MASP='LBL'").fetchone()
            self.assertTrue(row[0])
            self.assertGreater(row[1], 0)
            self.assertIsNone(row[2])
            for table, column in (("vw_NhanShop", "DA_BAN"), ("vw_NhanShop", "NHAP_CUOI"),
                                  ("NHAN_SAN_PHAM_SHOP", "XU_HUONG")):
                self.assertEqual(c.execute(
                    "SELECT HAS_PERMS_BY_NAME(?, 'OBJECT','SELECT',?,'COLUMN')", "dbo."+table, column
                ).fetchval(), 0)
            c.execute("REVERT;")
            db.rollback()

    def test_shop_highlights_follow_receipts_net_sales_and_overrides(self):
        from backend import shop_highlights as labels
        from backend.storefront_catalog import get_product, list_products

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            execute_batches(db, """
                DECLARE @Now datetime2=DATEADD(HOUR, 7, SYSUTCDATETIME()), @VN datetime=DATEADD(HOUR, 7, SYSUTCDATETIME());
                INSERT dbo.CHUONG_TRINH_KM(MAKM,TENKM,TYLEGIAM,NGAYBD,NGAYKT,PHAM_VI)
                    VALUES ('TAG-F','Tag',20,DATEADD(HOUR,-1,@VN),DATEADD(HOUR,1,@VN),'flash');
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE,NGAY_CAP_NHAT_WEB,MAKM)
                VALUES ('TAG-A',N'Bút A',N'Cây',5000,0,100,1,@Now,NULL),
                       ('TAG-B',N'Bút B',N'Cây',10000,0,100,1,DATEADD(DAY,-45,@Now),'TAG-F'),
                       ('TAG-C',N'Bút C',N'Cây',12000,0,100,0,NULL,NULL),
                       ('TAG-D',N'Bút D',N'Cây',9000,0,100,1,DATEADD(DAY,-50,@Now),NULL);
                UPDATE dbo.SAN_PHAM SET HIEN_THI_ONLINE=1,NGAY_CAP_NHAT_WEB=@Now WHERE MASP='TAG-C';
                INSERT dbo.NHA_XUAT_BAN(MANXB,TENNXB) VALUES ('TAG-NXB',N'Nhà xuất bản thử nhãn');
                INSERT dbo.SACH(MASP,MANXB,NAMXB) VALUES ('TAG-A','TAG-NXB',2025);
                INSERT dbo.THUONG_HIEU(MATH,TENTH) VALUES ('TAG-TH',N'Bút thử nhãn');
                INSERT dbo.SAN_PHAM_KHAC(MASP,MATH,NGAYSX)
                    VALUES ('TAG-B','TAG-TH','20240101'),('TAG-C','TAG-TH','20260101'),('TAG-D','TAG-TH',NULL);
                CREATE USER ci_label_manager WITHOUT LOGIN;
                ALTER ROLE rl_QuanLy ADD MEMBER ci_label_manager;
                INSERT dbo.NHA_CUNG_CAP(MANCC,SDT,TENNCC,DIACHI,MST)
                    VALUES ('TAG-NCC','123456','Tag','A','TAG-NCC');
                INSERT dbo.PHIEU_NHAP(MAPN,NGAYNHAP,LOAIPHIEUNHAP,MANCC,TRANGTHAI) VALUES
                    ('TAG-P0',DATEADD(DAY,-31,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập mua','TAG-NCC',1),
                    ('TAG-P1',DATEADD(DAY,-29,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập bổ sung','TAG-NCC',1),
                    ('TAG-P2',DATEADD(DAY,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập bổ sung','TAG-NCC',1),
                    ('TAG-P3',DATEADD(DAY,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập mua','TAG-NCC',0),
                    ('TAG-P4',DATEADD(DAY,1,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập mua','TAG-NCC',1);
                INSERT dbo.CHI_TIET_PHIEU_NHAP(MAPN,MASP,DONGIA,SOLUONG,VAT) VALUES
                    ('TAG-P0','TAG-A',1000,10,0),('TAG-P0','TAG-C',1000,10,0),
                    ('TAG-P1','TAG-C',1000,2,0),('TAG-P2','TAG-C',1000,8,0),
                    ('TAG-P3','TAG-D',1000,1,0),('TAG-P4','TAG-D',1000,1,0);
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI) VALUES
                    ('TAG-HD',DATEADD(DAY,-29,@VN),500000,1),
                    ('TAG-HUY',DATEADD(DAY,-1,@VN),500000,0),
                    ('TAG-CU',DATEADD(DAY,-31,@VN),500000,1);
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON) VALUES
                    ('TAG-HD','TAG-B',10000,3,0,0),('TAG-HD','TAG-C',12000,2,0,0),
                    ('TAG-HD','TAG-D',9000,5,0,0),('TAG-CU','TAG-A',5000,30,0,0),
                    ('TAG-HUY','TAG-A',5000,20,0,0);
                INSERT dbo.PHIEU_DOI_TRA(MAPDT,NGAY_DOI_TRA,LY_DO,TONG_TIEN_HOAN,MAHD,MANV)
                    VALUES ('TAG-RET',@VN,N'Trả',9000,'TAG-HD','admin');
                INSERT dbo.CHI_TIET_DOI_TRA(MASP,MAPDT,SOLUONG,TINHTRANGHANG,HINH_THUC_XU_LY)
                    VALUES ('TAG-D','TAG-RET',1,1,0);
                INSERT dbo.NHOM_SAN_PHAM(TENNHOM) VALUES (N'Bộ bút thử nhãn');
                DECLARE @id int=SCOPE_IDENTITY();
                INSERT dbo.THANH_VIEN_NHOM(MANHOM,MASP,THUTU) VALUES (@id,'TAG-B',1),(@id,'TAG-C',2);
            """, "Tạo sản phẩm, hóa đơn và nhóm thử nhãn")
            c = db.cursor()

            def card(code):
                return next(card for card in labels.catalog(db)["items"]
                            if any(m["code"] == code for m in card["members"]))

            def change(item, trending, popular):
                return labels.LabelChange(code=item["code"], group_id=item["group_id"],
                                          revision=item["revision"], trending=trending, popular=popular)

            c.execute("EXECUTE AS USER=N'ci_label_manager'")
            group = card("TAG-C")
            pen = card("TAG-D")
            self.assertEqual((group["sold"], len(group["members"])), (5, 2))
            self.assertTrue(group["auto_popular"] and group["auto_trending"])
            self.assertIsNone(pen["last_import"])
            self.assertEqual(pen["sold"], 4)
            c.execute("REVERT;")
            c.execute("EXECUTE AS USER=N'bookhub_online_api'")

            def codes(sort="newest", limit=24, **filters):
                items = list_products(c, keyword="TAG-", genre=None, product_type=None, sort=sort,
                                      offset=0, limit=limit, **filters)["items"]
                return [item["product_code"] for item in items]

            self.assertEqual(codes(limit=1), ["TAG-B"])
            self.assertEqual(codes(trending=True, best_seller=True, flash_only=True), ["TAG-B"])
            self.assertEqual(codes(sort="price_asc", limit=1), ["TAG-A"])
            self.assertEqual(codes(trending=True), ["TAG-B"])
            self.assertEqual(codes(best_seller=True), ["TAG-B"])
            self.assertTrue(get_product(c, "TAG-C")["best_seller"])
            self.assertFalse(get_product(c, "TAG-D")["trending"])
            self.assertFalse(get_product(c, "TAG-A")["trending"])
            self.assertTrue(get_product(c, "TAG-B")["trending"])
            self.assertTrue(get_product(c, "TAG-C")["trending"])
            c.execute("REVERT;")
            c.execute("EXECUTE AS USER=N'ci_label_manager'")
            labels._save(c, [change(group, False, None), change(pen, True, True)])
            self.assertEqual(codes(trending=True), ["TAG-D"])
            self.assertCountEqual(codes(best_seller=True), ["TAG-B", "TAG-D"])
            self.assertFalse(get_product(c, "TAG-C")["trending"])
            self.assertTrue(card("TAG-B")["auto_trending"])
            labels._save(c, [change(card("TAG-B"), None, False)])
            self.assertEqual(codes(best_seller=True), ["TAG-D"])
            labels._save(c, [change(card("TAG-C"), None, None), change(card("TAG-D"), None, None)])
            self.assertEqual(codes(best_seller=True), ["TAG-B"])
            c.execute("REVERT;")
            c.execute("UPDATE dbo.PHIEU_NHAP SET TRANGTHAI=0 WHERE MAPN='TAG-P2'")
            self.assertLess(card("TAG-C")["last_import"], group["last_import"])
            self.assertEqual(codes(trending=True), ["TAG-B"])
            c.execute("UPDATE dbo.CHI_TIET_PHIEU_NHAP SET MASP='TAG-A' WHERE MAPN='TAG-P1'")
            self.assertEqual(codes(trending=True), ["TAG-A"])
            c.execute("UPDATE dbo.PHIEU_NHAP SET TRANGTHAI=0 WHERE MAPN='TAG-P1'")
            c.close()
            execute_batches(db, """
                EXEC dbo.sp_LuuDiaGioi 'staging',9401,9402,N'Tỉnh thử',N'Phường thử';
                INSERT dbo.DON_HANG_ONLINE
                    (MADH,SESSION_KEY,TRANGTHAI,TRANGTHAI_THANH_TOAN,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT ID,REPLICATE('X',64),'DA_GIAO',PAY,N'An','0',9402,N'Test'
                FROM (VALUES ('TAG-PAID','COD_DA_THU'),('TAG-OPEN','COD_CHO_THU'),('TAG-OLD','THANH_CONG')) O(ID,PAY);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE(MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
                SELECT MADH,'TAG-A',N'Bút A',5000,0,5 FROM dbo.DON_HANG_ONLINE WHERE MADH LIKE 'TAG-%';
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAY_GIAO_THANH_CONG)
                SELECT MADH,'Test','GIAO_THANH_CONG',DATEADD(DAY,IIF(MADH='TAG-OLD',-31,-2),DATEADD(HOUR, 7, SYSUTCDATETIME()))
                FROM dbo.DON_HANG_ONLINE WHERE MADH LIKE 'TAG-%';
            """, "Tạo đơn giao và thanh toán thử nhãn")
            c = db.cursor()
            self.assertEqual(codes(trending=True), [])
            self.assertTrue(get_product(c, "TAG-A")["best_seller"])
            c.execute("INSERT dbo.BIEN_BAN_TRA_ONLINE(MADH,MANV) VALUES ('TAG-PAID','admin')")
            self.assertFalse(get_product(c, "TAG-A")["best_seller"])
            c.close()
            execute_batches(db, """
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE)
                SELECT CONCAT('TOP',N),N'Thử',N'Cây',1000,0,100,1 FROM
                  (VALUES(1),(2),(3),(4),(5),(6),(7),(8),(9),(10)) V(N);
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
                SELECT 'TAG-HD',MASP,1000,6,0,0 FROM dbo.SAN_PHAM WHERE MASP LIKE 'TOP%';
            """, "Tạo mười sản phẩm bán nhiều hơn")
            c = db.cursor()
            self.assertEqual(codes(best_seller=True), [])
            db.rollback()

    def test_shop_label_priority_precedes_pagination_but_not_explicit_sort(self):
        from backend.storefront_catalog import list_products

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            # Hàng thường mới cập nhật và rẻ nhất, còn Flash Sale cũ nhất và đắt nhất.
            c.execute("""
                DECLARE @VN datetime=DATEADD(HOUR, 7, SYSUTCDATETIME());
                INSERT dbo.CHUONG_TRINH_KM(MAKM,TENKM,TYLEGIAM,NGAYBD,NGAYKT,PHAM_VI)
                VALUES ('PRI-F',N'Flash Sale',10,DATEADD(HOUR,-1,@VN),DATEADD(HOUR,1,@VN),'flash');
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE,NGAY_CAP_NHAT_WEB,MAKM)
                VALUES ('PRI-A',N'Hàng thường',N'Cây',10000,0,10,1,'20260105',NULL),
                       ('PRI-B',N'Phổ biến',N'Cây',20000,0,10,1,'20260104',NULL),
                       ('PRI-C',N'Xu hướng',N'Cây',30000,0,10,1,'20260103',NULL),
                       ('PRI-D',N'Cả hai nhãn',N'Cây',40000,0,10,1,'20260102',NULL),
                       ('PRI-E',N'Flash Sale',N'Cây',50000,0,10,1,'20260101','PRI-F');
                INSERT dbo.NHAN_SAN_PHAM_SHOP(MASP,XU_HUONG,PHO_BIEN)
                VALUES ('PRI-B',0,1),('PRI-C',1,0),('PRI-D',1,1);
                EXECUTE AS USER=N'bookhub_online_api';
            """)

            def page(offset, sort="newest"):
                result = list_products(c, keyword="PRI-", genre=None, product_type=None,
                                       sort=sort, limit=2, offset=offset)
                return [item["product_code"] for item in result["items"]]

            self.assertEqual(page(0), ["PRI-E", "PRI-D"])
            self.assertEqual(page(2), ["PRI-C", "PRI-B"])
            self.assertEqual(page(4), ["PRI-A"])
            self.assertEqual(page(0, "price_asc"), ["PRI-A", "PRI-B"])
            c.execute("REVERT;")
            db.rollback()

    def test_shop_ranks_trends_by_restock_and_popular_by_recent_group_sales(self):
        from backend.storefront_catalog import list_products

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            execute_batches(db, """
                DECLARE @VN datetime=DATEADD(HOUR, 7, SYSUTCDATETIME());
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE,NGAY_CAP_NHAT_WEB)
                VALUES ('ORD-A',N'Nhập bổ sung',N'Cây',10000,0,10,1,'20260101'),
                       ('ORD-B',N'Cả hai nhãn',N'Cây',20000,0,10,1,'20260102'),
                       ('ORD-C',N'Phổ biến',N'Cây',30000,0,100,1,'20260103'),
                       ('ORD-D',N'Bộ 1',N'Cây',40000,0,10,1,'20260101'),
                       ('ORD-E',N'Bộ 2',N'Cây',50000,0,10,1,'20260101'),
                       ('ORD-F',N'Chưa nhập',N'Cây',60000,0,10,1,'20260106');
                INSERT dbo.NHOM_SAN_PHAM(TENNHOM) VALUES (N'Bộ thử thứ tự');
                DECLARE @id int=SCOPE_IDENTITY();
                INSERT dbo.THANH_VIEN_NHOM(MANHOM,MASP,THUTU) VALUES (@id,'ORD-D',1),(@id,'ORD-E',2);
                INSERT dbo.NHA_CUNG_CAP(MANCC,SDT,TENNCC,DIACHI,MST)
                    VALUES ('ORD-NCC','123456','Ord','A','ORD-NCC');
                INSERT dbo.PHIEU_NHAP(MAPN,NGAYNHAP,LOAIPHIEUNHAP,MANCC,TRANGTHAI) VALUES
                    ('ORD-P1',DATEADD(DAY,-20,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập mua','ORD-NCC',1),
                    ('ORD-P2',DATEADD(DAY,-5,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập mua','ORD-NCC',1),
                    ('ORD-P3',DATEADD(DAY,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập bổ sung','ORD-NCC',1);
                INSERT dbo.CHI_TIET_PHIEU_NHAP(MAPN,MASP,DONGIA,SOLUONG,VAT) VALUES
                    ('ORD-P1','ORD-A',1000,10,0),('ORD-P2','ORD-B',1000,10,0),('ORD-P3','ORD-A',1000,3,0);
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI)
                VALUES ('ORD-HD',DATEADD(DAY,-29,@VN),1000000,1),('ORD-OLD',DATEADD(DAY,-31,@VN),3000000,1);
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON) VALUES
                    ('ORD-HD','ORD-B',20000,6,0,0),('ORD-HD','ORD-C',30000,5,0,0),
                    ('ORD-HD','ORD-D',40000,4,0,0),('ORD-HD','ORD-E',50000,4,0,0),
                    ('ORD-OLD','ORD-C',30000,70,0,0);
                INSERT dbo.NHAN_SAN_PHAM_SHOP(MASP,XU_HUONG) VALUES ('ORD-F',1);
            """, "Xếp nhãn theo nhập bổ sung và doanh số 30 ngày")
            c = db.cursor()

            def page(offset=0, **filters):
                result = list_products(c, keyword="ORD-", genre=None, product_type=None,
                                       sort="newest", limit=2, offset=offset, **filters)
                return [item["product_code"] for item in result["items"]]

            c.execute("EXECUTE AS USER=N'bookhub_online_api'")
            self.assertEqual(page(), ["ORD-A", "ORD-B"])
            self.assertEqual(page(2), ["ORD-F", "ORD-D"])
            self.assertEqual(page(4), ["ORD-C"])
            self.assertEqual(page(trending=True), ["ORD-A", "ORD-B"])
            self.assertEqual(page(best_seller=True), ["ORD-D", "ORD-B"])
            self.assertEqual(page(2, best_seller=True), ["ORD-C"])
            c.execute("REVERT;")
            c.execute("UPDATE dbo.PHIEU_NHAP SET TRANGTHAI=0 WHERE MAPN='ORD-P3'")
            self.assertEqual(page(), ["ORD-B", "ORD-A"])
            db.rollback()

    def test_shop_filters_only_offer_public_choices_and_match_exact_codes(self):
        from backend.storefront_catalog import list_genres, list_products

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.DANH_MUC_SACH(MADMS,TENDMS) VALUES
                   ('FC-A',N'Văn học'),('FC-B',N'Truyện'),('FC-H',N'Đang ẩn');
                INSERT dbo.NHA_XUAT_BAN(MANXB,TENNXB) VALUES
                   ('FP-A',N'Văn học'),('FP-B',N'Văn học trẻ'),('FP-H',N'Đang ẩn');
                INSERT dbo.THUONG_HIEU(MATH,TENTH,XUATXU) VALUES
                   ('FB-A',N'Bút Việt',N'Việt Nam'),('FB-B',N'Bút Việt Nam',N'Nhật Bản');
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE) VALUES
                   ('FIX-A',N'Sách A',N'Cuốn',50000,0,4,1),('FIX-B',N'Sách B',N'Cuốn',30000,0,2,1),
                   ('FIX-H',N'Ẩn',N'Cuốn',20000,0,1,0),('FIX-X',N'Bút A',N'Cây',2000,0,4,1),
                   ('FIX-Y',N'Bút B',N'Cây',1000,0,3,1);
                INSERT dbo.SACH(MASP,MANXB,NAMXB) VALUES
                   ('FIX-A','FP-A',2024),('FIX-B','FP-B',2020),('FIX-H','FP-H',2025);
                INSERT dbo.THUOC_DMS(MASP,MADMS) VALUES
                   ('FIX-A','FC-A'),('FIX-A','FC-B'),('FIX-B','FC-B'),('FIX-H','FC-H');
                INSERT dbo.SAN_PHAM_KHAC(MASP,MATH) VALUES ('FIX-X','FB-A'),('FIX-Y','FB-B');
                EXECUTE AS USER=N'bookhub_online_api';
            """)
            choices = list_genres(c)
            self.assertEqual({o["code"] for o in choices["categories"] if o["code"].startswith("FC-")}, {"FC-A","FC-B"})
            self.assertNotIn("FP-H", [o["code"] for o in choices["publishers"]])
            self.assertIn("FB-B", [o["code"] for o in choices["brands"]])

            def codes(**filters):
                result = list_products(c, keyword="FIX-", genre=None, product_type=None, sort="price_asc",
                                       limit=1, offset=0, **filters)
                return [item["product_code"] for item in result["items"]]

            self.assertEqual(codes(category="FC-B", publisher_code="FP-A"), ["FIX-A"])
            self.assertEqual(codes(category="FC-A", publisher_code="FP-B"), [])
            self.assertEqual(codes(brand_code="FB-A"), ["FIX-X"])
            self.assertIn("Việt Nam", [o["code"] for o in choices["origins"]])
            self.assertEqual(codes(origin="Việt Nam"), ["FIX-X"])
            self.assertEqual(codes(origin="Nhật Bản", brand_code="FB-A"), [])
            self.assertEqual(codes(year_from=2021), ["FIX-A"])
            self.assertEqual(codes(min_discount=0), [])
            c.execute("REVERT")
            db.rollback()

    def test_catalog_groups_only_selected_products_before_search_and_paging(self):
        from backend.storefront_catalog import get_product, list_products

        # Tên có số tập không tự tạo nhóm. Thứ tự chọn do nhân viên quyết định.
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.NHA_XUAT_BAN (MANXB,TENNXB) VALUES ('VOL-A',N'In A'),('VOL-B',N'In B');
                INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE) VALUES
                  ('VOL10',N'Bộ thử - Tập 10',N'Cuốn',30000,0,1,1),
                  ('VOL02',N'Bộ thử – Tập 02',N'Cuốn',45000,0,2,1),
                  ('VOL01',N'Bộ thử TẬP 1',N'Cuốn',40000,0,0,1),
                  ('VOL03',N'Bộ thử - Tập 3',N'Cuốn',10000,0,1,0),
                  ('VOL04',N'Bộ thử - Tập 4',N'Cuốn',50000,0,1,1);
                INSERT dbo.SACH (MASP,MANXB) VALUES ('VOL10','VOL-A'),('VOL02','VOL-A'),
                  ('VOL01','VOL-A'),('VOL03','VOL-A'),('VOL04','VOL-B');
                INSERT dbo.ANH_SAN_PHAM (MASP,URL_ANH) VALUES ('VOL01',N'/assets/products/VOL01.webp');
                EXECUTE AS USER=N'bookhub_online_api';
            """)

            def page(term, offset=0):
                return list_products(c, keyword=term, genre=None, product_type="book",
                                     sort="price_asc", limit=1, offset=offset)["items"]

            self.assertEqual([page("VOL", i)[0]["product_code"] for i in range(4)],
                             ["VOL10", "VOL01", "VOL02", "VOL04"])
            self.assertIsNone(get_product(c, "VOL01")["group"])
            c.execute("""
                REVERT;
                UPDATE dbo.SAN_PHAM SET MO_TA=N'Riêng tập 2' WHERE MASP='VOL02';
                INSERT dbo.NHOM_SAN_PHAM(TENNHOM, MO_TA) VALUES (N'Tủ sách mẫu',N'Mô tả chung');
                DECLARE @id int = SCOPE_IDENTITY();
                INSERT dbo.THANH_VIEN_NHOM (MANHOM, MASP, THUTU) VALUES
                    (@id,'VOL01',0),(@id,'VOL10',1),(@id,'VOL03',2),(@id,'VOL02',3);
                EXECUTE AS USER=N'bookhub_online_api';
            """)
            first, = page("VOL10")
            self.assertEqual((first["product_code"], first["name"], first["group_size"]), ("VOL01", "Tủ sách mẫu", 3))
            self.assertEqual(page("Tủ sách mẫu"), [first])
            self.assertEqual(first["image_url"], "/assets/products/VOL01.webp")
            self.assertEqual((first["price"], first["max_price"], first["stock_quantity"]), (30000, 45000, 3))
            # A detailed filter must derive every value from matching versions.
            filtered, = list_products(c, keyword="VOL", genre=None, product_type="book",
                                      sort="price_asc", min_price=41000, max_price=46000,
                                      limit=1, offset=0)["items"]
            self.assertEqual(
                (filtered["product_code"], filtered["price"], filtered["max_price"], filtered["stock_quantity"]),
                ("VOL02", 45000, 45000, 2),
            )
            self.assertEqual(page("VOL", 1)[0]["product_code"], "VOL04")
            self.assertEqual(page("VOL", 2), [])
            detail = get_product(c, "VOL02")
            self.assertEqual([v["product_code"] for v in detail["group"]["items"]], ["VOL01", "VOL10", "VOL02"])
            self.assertEqual(detail["group"]["name"], "Tủ sách mẫu")
            self.assertEqual(detail["group"]["description"], "Mô tả chung")
            self.assertIsNone(detail["description"])
            self.assertNotIn("short_description", detail)
            self.assertNotIn("short_description", first)
            self.assertEqual(detail["group"]["items"][0]["image_url"], "/assets/products/VOL01.webp")
            self.assertIsNone(get_product(c, "VOL03"))
            self.assertEqual((detail["price"], detail["stock_quantity"]), (45000, 2))
            c.execute("REVERT; UPDATE dbo.THANH_VIEN_NHOM SET LA_DAI_DIEN=1 WHERE MASP='VOL02';")
            self.assertEqual(page("VOL10")[0]["product_code"], "VOL02")
            variants = get_product(c, "VOL02")["group"]["items"]
            self.assertEqual([v["product_code"] for v in variants], ["VOL01", "VOL10", "VOL02"])
            c.execute("UPDATE dbo.SAN_PHAM SET HIEN_THI_ONLINE=0 WHERE MASP='VOL02';")
            self.assertEqual(page("VOL10")[0]["product_code"], "VOL01")
            c.execute("UPDATE dbo.SAN_PHAM SET HIEN_THI_ONLINE=1 WHERE MASP='VOL02';")
            self.assertEqual(page("VOL10")[0]["product_code"], "VOL02")
            c.execute("UPDATE dbo.THANH_VIEN_NHOM SET LA_DAI_DIEN=0 WHERE MASP='VOL02';")
            c.execute("UPDATE dbo.SAN_PHAM SET HIEN_THI_ONLINE=0 WHERE MASP='VOL01';")
            self.assertEqual(page("VOL10")[0]["product_code"], "VOL10")
            c.execute("UPDATE dbo.NHOM_SAN_PHAM SET MO_TA=NULL WHERE TENNHOM=N'Tủ sách mẫu';")
            self.assertIsNone(get_product(c, "VOL02")["group"]["description"])
            c.execute("DELETE dbo.NHOM_SAN_PHAM WHERE TENNHOM=N'Tủ sách mẫu';")
            self.assertEqual(get_product(c, "VOL02")["description"], "Riêng tập 2")
            db.rollback()

    def test_numeric_sort_precedes_pagination_in_shop_and_vote(self):
        from backend.storefront_catalog import list_products
        from backend.routes.book_vote import eligible_books

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("INSERT dbo.NHA_XUAT_BAN (MANXB,TENNXB) VALUES ('SORT',N'Kiểm tra số')")
            names = ["YuruCamp - Tập " + n for n in ("1", "02", "3", "9", "10", "11", "12", "13", "20", "100")]
            names += ["YuruCamp - Tập 101 - Bản 2", "YuruCamp - Tập 101 - Bản 10"]
            for index, name in enumerate(reversed(names)):
                code = f'SORT{index:03}'
                c.execute("INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT,HIEN_THI_ONLINE) "
                          "VALUES (?,?,N'Cuốn',25000,0,1)", code, name)
                c.execute("INSERT dbo.SACH (MASP,MANXB) VALUES (?,'SORT')", code)
            c.execute("EXECUTE AS USER=N'bookhub_online_api'")
            for sort in ("name", "price_asc", "price_desc"):
                pages = [list_products(c, keyword="YuruCamp", genre=None, product_type="book",
                                       sort=sort, limit=4, offset=pos) for pos in range(0, len(names), 4)]
                self.assertEqual([item["name"] for page in pages for item in page["items"]], names)
            c.execute("REVERT;")
            # Giữ transaction của dữ liệu thử mở để rollback sau khi đọc danh sách bình chọn.
            from unittest.mock import Mock
            lookup = Mock()
            lookup.cursor.return_value = db.cursor()
            self.assertEqual([b["name"] for b in eligible_books("YuruCamp", 0, lookup)["items"]], names)
            db.rollback()

    def test_product_group_changes_are_atomic_and_leave_products_intact(self):
        from contextlib import closing

        from fastapi import HTTPException
        from backend.product_groups import GroupWrite, catalog, dissolve, save
        from backend.storefront_catalog import list_products

        db = self.database
        db.execute("""
            CREATE USER ci_group_staff WITHOUT LOGIN;
            ALTER ROLE rl_NhanVienKho ADD MEMBER ci_group_staff;
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT,SLTON,HIEN_THI_ONLINE) VALUES
                ('NHA',N'Bút xanh',N'Cây',9000,0,1,1),('NHB',N'Bút đỏ',N'Cây',6000,0,2,1);
            INSERT dbo.THUONG_HIEU (MATH,TENTH) VALUES ('NH',N'Nhà sách');
            INSERT dbo.SAN_PHAM_KHAC (MASP, MATH) VALUES ('NHA','NH'),('NHB','NH');
        """)
        staff = self.enterContext(closing(connect("CSDLQLNHASACH", autocommit=False)))
        staff.execute("EXECUTE AS USER=N'ci_group_staff'")
        shop = self.enterContext(closing(connect("CSDLQLNHASACH", user="bookhub_online_api",
                                                password=self.service_password, autocommit=False)))
        def listing():
            with closing(shop.cursor()) as c:
                return list_products(c, keyword="Bút", genre=None, product_type="other",
                                     sort="price_asc", limit=10, offset=0)["items"]

        group = save(staff, GroupWrite(name="Màu mực", description="Mô tả", products=["NHA", "NHB"],
                                      representative_code="NHB"))["id"]
        result = catalog(staff)
        members = [(p["code"], p["representative"]) for p in result["products"] if p["group"] == group]
        self.assertEqual(members, [("NHA", False), ("NHB", True)])
        record, = [r for r in result["groups"] if r["id"] == group]
        self.assertEqual(record, {"id": group, "name": "Màu mực", "description": "Mô tả", "revision": 1})
        pen, = listing()
        self.assertEqual((pen["product_code"], pen["name"], pen["group_size"]), ("NHB", "Màu mực", 2))
        for payload, target in [
            (GroupWrite(name="Trùng", products=["NHB"]), None),
            (GroupWrite(name="Thiếu", products=["NHA", "MISSING"], revision=1), group),
        ]:
            with self.assertRaises(HTTPException) as failure:
                save(staff, payload, target)
            self.assertEqual(failure.exception.status_code, 409)
            self.assertEqual(listing(), [pen])
        save(staff, GroupWrite(name="Mực mới", products=["NHA"], revision=1), group)
        self.assertEqual([p["name"] for p in listing()], ["Bút đỏ", "Mực mới"])
        with self.assertRaises(HTTPException):
            dissolve(staff, group, 1)
        dissolve(staff, group, 2)
        self.assertEqual([p["name"] for p in listing()], ["Bút đỏ", "Bút xanh"])
        with self.assertRaises(pyodbc.Error):
            shop.execute("INSERT dbo.NHOM_SAN_PHAM(TENNHOM) VALUES (N'Từ Shop')")

    def test_multiple_product_images_with_only_one_cover(self):
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            db.execute("""
                INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT) VALUES ('IMG01',N'Ảnh',N'Cây',9000,0);
                INSERT dbo.ANH_SAN_PHAM (MASP,URL_ANH,LA_ANH_DAI_DIEN)
                    VALUES ('IMG01','/a',1),('IMG01','/b',0),('IMG01','/c',0);
            """)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.ANH_SAN_PHAM WHERE MASP='IMG01'").fetchval(), 3)
            with self.assertRaises(pyodbc.IntegrityError):
                db.execute("INSERT dbo.ANH_SAN_PHAM(MASP,URL_ANH,LA_ANH_DAI_DIEN) VALUES ('IMG01','/d',1)")
            db.rollback()

    def test_book_vote_bracket_and_roles(self):
        import json
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from threading import Barrier

        from fastapi import HTTPException
        from backend.book_vote import advance_due, game_history, read_game
        from backend.routes.book_vote import Ballot, NewGame, Round, close_game, eligible_books, next_round, start, vote

        def service():
            return connect("CSDLQLNHASACH", user="bookhub_online_api",
                           password=self.service_password, autocommit=False)

        def manager():
            db = connect("CSDLQLNHASACH", autocommit=False)
            db.execute("EXECUTE AS USER=N'ci_vote_manager'")
            return db

        codes = [f"BC{i}" for i in range(10)]
        db = self.database
        db.execute("""
            CREATE USER ci_vote_manager WITHOUT LOGIN;
            ALTER ROLE rl_QuanLy ADD MEMBER ci_vote_manager;
            INSERT dbo.NHA_XUAT_BAN (MANXB,TENNXB) VALUES ('BC',N'Bình chọn');
            INSERT dbo.KHACH_HANG (MAKH,HOTEN) VALUES ('BC1',N'An'),('BC2',N'Bình');
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT,HIEN_THI_ONLINE)
                VALUES ('BCX',N'Bút',N'Cây',10000,0,1);
        """)
        for code in codes:
            db.execute("INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT,HIEN_THI_ONLINE) "
                       "VALUES (?,?,N'Cuốn',20000,0,1)", code, "Sách " + code)
            db.execute("INSERT dbo.SACH (MASP,MANXB) VALUES (?,'BC')", code)
        db.execute("""
            UPDATE dbo.SAN_PHAM SET TENSP=N'Sách BC0 - Tập 1' WHERE MASP='BC0';
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT,HIEN_THI_ONLINE)
                VALUES ('BC-T2',N'Sách BC0 - Tập 2',N'Cuốn',20000,0,1);
            INSERT dbo.SACH (MASP,MANXB) VALUES ('BC-T2','BC');
        """)
        shop = self.enterContext(closing(service()))
        staff = self.enterContext(closing(manager()))
        self.assertIsNone(read_game(shop))
        from backend.product_groups import GroupWrite, save
        self.assertEqual(len(eligible_books("BC", 0, staff)["items"]), 11)
        save(staff, GroupWrite(name="Sách BC0", products=["BC-T2", "BC0"], representative_code="BC0"))
        self.assertEqual(len(eligible_books("BC", 0, staff)["items"]), 10)
        series, = eligible_books("BC-T2", 0, staff)["items"]
        self.assertEqual((series["code"], series["name"], series["group_size"]), ("BC0", "Sách BC0", 2))
        with self.assertRaises(HTTPException):
            start(NewGame(title="Cùng bộ", books=["BC0","BC-T2"]), staff)
        with self.assertRaises(HTTPException):
            start(NewGame(title="Sai loại", books=["BC0","BCX"]), staff)
        for size in (3, 6, 10):
            result = db.execute("EXEC dbo.sp_MoBinhChonSach N'Lệch nhánh', ?, 0",
                                json.dumps(codes[:size])).fetchval()
            self.assertEqual(result, "invalid")
        self.assertIsNone(read_game(shop))
        payload = NewGame(title="Sách tháng này", books=codes[:8])
        start(payload, staff)
        with self.assertRaises(HTTPException):
            start(payload, staff)
        g = read_game(shop)
        self.assertEqual(game_history(shop), {"items": [], "more": False})
        self.assertIsNone(read_game(staff, game_id=g["id"]))
        self.assertEqual(g["round_starts"], [g["deadline"] - timedelta(days=1)])
        first = g["rounds"][0]
        self.assertEqual(first[0]["books"][0]["name"], "Sách BC0")
        self.assertEqual([[b["code"] for b in m["books"]] for m in first],
                         [["BC0","BC1"],["BC2","BC3"],["BC4","BC5"],["BC6","BC7"]])
        self.assertTrue(all(m["winner"] is None for m in first))
        self.assertAlmostEqual((g["deadline"]-g["now"]).total_seconds(), 86400, delta=60)
        key = dict(game_id=g["id"], round=1)
        session = {"customer_code": "BC1"}

        def choose(slot, code):
            vote(Ballot(**key, slot=slot, book=code), session, shop)

        choose(1,"BC1")
        choose(1,"BC1")
        choose(2,"BC2")
        choose(3,"BC4")
        choose(4,"BC7")
        for slot, code in [(1,"BC0"), (2,"BC3"), (3,"BC0")]:
            with self.assertRaises(HTTPException):
                choose(slot, code)
        self.assertEqual(read_game(shop,"BC1")["rounds"][0][0]["books"][1]["votes"], 1)
        self.assertTrue(read_game(shop,"BC1")["rounds"][0][0]["books"][1]["chosen"])
        self.assertFalse(read_game(shop,"BC2")["rounds"][0][0]["books"][1]["chosen"])
        self.assertEqual(advance_due(shop), "idle")
        with self.assertRaises(pyodbc.Error):
            next_round(Round(**key), shop)
        with self.assertRaises(pyodbc.Error):
            vote(Ballot(**key,slot=1,book="BC0"), session, staff)

        ready = Barrier(2)
        def advance(_):
            with closing(manager()) as conn:
                ready.wait(timeout=10)
                try:
                    next_round(Round(**key), conn)
                    return 200
                except HTTPException as exc:
                    return exc.status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(advance, range(2)), [200,409])
        g = read_game(shop)
        self.assertEqual(len(g["round_starts"]), 2)
        self.assertEqual(g["round_starts"][1], g["deadline"] - timedelta(days=1))
        self.assertEqual([[b["code"] for b in m["books"]] for m in g["rounds"][1]],
                         [["BC1","BC2"],["BC4","BC7"]])
        with self.assertRaises(HTTPException):
            choose(1,"BC1")
        db.execute("UPDATE dbo.BINH_CHON_SACH SET HAN_VONG=DATEADD(SECOND,-1,DATEADD(HOUR, 7, SYSUTCDATETIME()))")
        with self.assertRaises(HTTPException):
            vote(Ballot(game_id=g["id"],round=2,slot=1,book="BC1"), session, shop)
        self.assertEqual(advance_due(shop), "ok")
        self.assertEqual(advance_due(shop), "idle")
        g = read_game(shop)
        self.assertEqual(g["current"], 3)
        final = g["rounds"][2][0]["books"]
        self.assertIn(final[0]["code"], ["BC1","BC2"])
        self.assertIn(final[1]["code"], ["BC4","BC7"])
        next_round(Round(game_id=g["id"],round=3), staff)
        finished = read_game(shop)
        self.assertIsNotNone(finished["finished"])
        self.assertEqual(len(finished["round_starts"]), 3)
        times = finished["round_starts"] + [finished["finished"]]
        self.assertEqual(times, sorted(times))
        for size in (2,4,8):
            start(NewGame(title="Thủ công", books=codes[:size], automatic=False), staff)
            g = read_game(shop)
            self.assertIsNone(g["deadline"])
            self.assertEqual(sum(len(m["books"]) for m in g["rounds"][0]), size)
            while not g["finished"]:
                self.assertTrue(all(len(m["books"]) == 2 and m["winner"] is None for m in g["rounds"][-1]))
                next_round(Round(game_id=g["id"],round=g["current"]), staff)
                g = read_game(shop)
            self.assertEqual(g["current"], (size-1).bit_length())
            self.assertTrue(all(g["round_starts"]))
            self.assertIn(g["rounds"][-1][0]["winner"], codes[:size])

        history = game_history(staff)["items"]
        self.assertEqual(len(history), 4)
        self.assertEqual(history[-1], {"id": finished["id"], "title": finished["title"],
                                      "started": times[0], "finished": times[-1], "round_count": 3, "closure": None})
        self.assertEqual(game_history(shop, before=history[1]["id"])["items"], history[2:])
        old = read_game(shop, "BC1", game_id=finished["id"])
        self.assertEqual(old["round_starts"], finished["round_starts"])
        self.assertTrue(old["rounds"][0][0]["books"][1]["chosen"])
        self.assertEqual(read_game(staff, game_id=old["id"])["rounds"], finished["rounds"])
        self.assertEqual(read_game(shop, game_id=old["id"])["rounds"], finished["rounds"])

        # Chốt chung kết vẫn công khai. Đóng chỉ ẩn kết quả và không hiện lại cuộc trước.
        latest = Round(game_id=g["id"], round=g["current"])
        with self.assertRaises(pyodbc.Error):
            close_game(latest, shop, cancel=False)
        with self.assertRaises(HTTPException):
            close_game(latest, staff, cancel=True)
        close_game(latest, staff, cancel=False)
        with self.assertRaises(HTTPException):
            close_game(latest, staff, cancel=False)
        self.assertIsNone(read_game(staff))
        self.assertIsNone(read_game(shop))
        for manager_flag in (False, True):
            self.assertEqual(game_history(shop, manager=manager_flag)["items"], history[1:])
            self.assertIsNone(read_game(shop, game_id=g["id"], manager=manager_flag))
        archived = read_game(staff, game_id=g["id"], manager=True)
        self.assertEqual(archived["closure"], "closed")
        self.assertEqual(archived["finished"], g["finished"])
        self.assertEqual(archived["rounds"], g["rounds"])

        start(payload, staff)
        current = read_game(shop)
        pending = Round(game_id=current["id"], round=1)
        ballot = Ballot(**pending.model_dump(), slot=1, book="BC1")
        vote(ballot, session, shop)
        with self.assertRaises(HTTPException):
            close_game(pending, staff, cancel=False)
        with self.assertRaises(HTTPException):
            close_game(Round(game_id=current["id"], round=2), staff, cancel=True)
        close_game(pending, staff, cancel=True)
        self.assertIsNone(read_game(shop))
        self.assertEqual(advance_due(shop), "idle")
        with self.assertRaises(HTTPException):
            next_round(pending, staff)
        with self.assertRaises(HTTPException):
            vote(ballot, session, shop)
        self.assertIsNone(read_game(shop, game_id=current["id"]))
        self.assertEqual(game_history(shop)["items"], history[1:])
        self.assertEqual([row["closure"] for row in game_history(staff, manager=True)["items"][:2]],
                         ["cancelled", "closed"])
        cancelled = read_game(staff, game_id=current["id"], manager=True)
        self.assertEqual(cancelled["closure"], "cancelled")
        self.assertIsNone(cancelled["deadline"])
        self.assertTrue(all(m["winner"] is None for m in cancelled["rounds"][0]))
        self.assertEqual(cancelled["rounds"][0][0]["books"][1]["votes"], 1)
        start(payload, staff)
        self.assertNotEqual(read_game(shop)["id"], pending.game_id)

    def test_schema_audit_matches_fresh_database(self):
        script = (ROOT / "scripts/audit_schema.sql").read_text(encoding="utf-8-sig")
        cursor = self.database.cursor()
        try:
            cursor.execute(script.rsplit("\nGO", 1)[0])
            tables = cursor.fetchall()
            self.assertEqual(len(tables), 62)
            self.assertTrue(all(row.TINH_TRANG == "Có" and row.KHOA_CHINH for row in tables))
            self.assertFalse({"NHAT_KY_KHUYEN_MAI", "VNPAY_TAI_QUAY"} & {row.BANG for row in tables})
            self.assertTrue(cursor.nextset())
            self.assertEqual(cursor.fetchall(), [])
            self.assertTrue(cursor.nextset())
            self.assertEqual(tuple(cursor.fetchall()[0]), (1, 0, 0, 0))
            self.assertTrue(cursor.nextset())
            self.assertEqual(cursor.fetchval(), 3)
        finally:
            cursor.close()

    def test_order_ownership_and_return_line_integrity(self):
        # Exercise constraints on the same schema as Shop, isolated from checkout tests.
        db = connect("CSDLQLNHASACH", autocommit=False)
        self.addCleanup(db.close)
        cursor = db.cursor()

        def create_order_fixture():
            cursor.execute("""
                INSERT dbo.KHACH_HANG (MAKH,HOTEN) VALUES ('KH1',N'An');
                EXEC dbo.sp_LuuDiaGioi 'staging',1,2,N'Tỉnh',N'Phường';
                INSERT dbo.DON_HANG_ONLINE
                    (MADH,MAKH,SESSION_KEY,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                VALUES ('D1','KH1',NULL,N'An','0900000001',2,N'A'),
                       ('D2',NULL,REPLICATE('a',64),N'An','0900000001',2,N'B');
                INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT) VALUES ('A',N'A',N'Cái',1,0), ('B',N'B',N'Cái',2,0);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE (MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
                    VALUES ('D1','A',N'A',1,0,3), ('D2','B',N'B',2,0,1);
                INSERT dbo.YEU_CAU_TRA_HANG_ONLINE (MADH,MANV_LAP,KENH,LY_DO,KHOA_GUI,DAU_VAN_TAY)
                    VALUES ('D1','admin','CHAT',N'Lỗi','key','hash');
                INSERT dbo.CHI_TIET_TRA_HANG_ONLINE (MAYC,MASP,SOLUONG) VALUES (SCOPE_IDENTITY(),'A',2);
            """)

        for error, statement in [
            ("CK_DH_ONLINE_CHU_SO_HUU", "UPDATE dbo.DON_HANG_ONLINE SET MAKH=NULL WHERE MADH='D1'"),
            ("CK_DH_ONLINE_CHU_SO_HUU", "UPDATE dbo.DON_HANG_ONLINE SET MAKH='KH1' WHERE MADH='D2'"),
            ("CK_DH_ONLINE_CHU_SO_HUU", "UPDATE dbo.DON_HANG_ONLINE SET SESSION_KEY='' WHERE MADH='D2'"),
            ("51025", "UPDATE dbo.CHI_TIET_TRA_HANG_ONLINE SET MASP='B' WHERE MASP='A'"),
            ("51026", "UPDATE dbo.YEU_CAU_TRA_HANG_ONLINE SET MADH='D2' WHERE MADH='D1'"),
            ("51027", "DELETE dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH='D1'"),
        ]:
            with self.subTest(statement=statement):
                create_order_fixture()
                with self.assertRaisesRegex(pyodbc.Error, error):
                    cursor.execute(statement)
                db.rollback()

        create_order_fixture()
        cursor.execute("""
            UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI='DA_GIAO' WHERE MADH='D1';
            UPDATE dbo.YEU_CAU_TRA_HANG_ONLINE SET TRANGTHAI='CHO_NHAN_HANG',
                MANV_DUYET='admin', NGAY_DUYET=DATEADD(HOUR, 7, SYSUTCDATETIME()) WHERE MADH='D1';
        """)
        request_id = cursor.execute("SELECT MAYC FROM dbo.YEU_CAU_TRA_HANG_ONLINE WHERE MADH='D1'").fetchval()
        cursor.execute("EXECUTE AS USER='bookhub_online_api';")
        for owner, method in (("KH2", "TU_GUI"), (None, "TU_GUI"), ("KH1", "TAI_QUAY"), ("KH1", "NHAN_KIEN")):
            self.assertEqual(cursor.execute(
                "EXEC dbo.sp_GhiNhanGuiTra 'D1', ?, ?, ?, N'Bưu điện','VN123';", request_id, owner, method
            ).fetchval(), 0)
        cursor.execute("REVERT; EXECUTE AS USER='admin';")
        for expected in (1, 0):
            self.assertEqual(cursor.execute(
                "EXEC dbo.sp_GhiNhanGuiTra 'D1', ?, NULL, 'TAI_QUAY', NULL, NULL;", request_id
            ).fetchval(), expected)
        self.assertEqual(cursor.execute(
            "EXEC dbo.sp_DatLayHangTra 'D1', ?, 12345, 'BHR-D1', 'hash';", request_id
        ).fetchval(), 0)
        cursor.execute("REVERT;")
        db.rollback()

    def test_fresh_install_schema_has_no_redundant_header_attributes(self):
        cursor = self.database.cursor()
        try:
            columns = {}
            for table in ("SACH", "PHIEU_NHAP", "DIA_CHI_KHACH_HANG", "DON_HANG_ONLINE", "GIU_HANG_DON_HANG"):
                columns[table] = {
                    row[0] for row in cursor.execute("""
                        SELECT COLUMN_NAME
                        FROM INFORMATION_SCHEMA.COLUMNS
                        WHERE TABLE_SCHEMA='dbo' AND TABLE_NAME=?;
                    """, table).fetchall()
                }

            self.assertNotIn("SOLUONG_GIU", columns["GIU_HANG_DON_HANG"])
            self.assertIn("MAPX", columns["DON_HANG_ONLINE"])
            for field in ("MOI_TRUONG", "MATT", "TENTT", "TENPX", "MADC"):
                self.assertNotIn(field, columns["DON_HANG_ONLINE"])
            self.assertNotIn("MADMS", columns["SACH"])
            self.assertNotIn("TONGTRIGIA", columns["PHIEU_NHAP"])
            for redundant in ("QUAN_HUYEN", "MA_TINH", "MA_XA", "MA_BUU_CHINH"):
                self.assertNotIn(redundant, columns["DIA_CHI_KHACH_HANG"])
            for redundant in ("QUAN_HUYEN", "MA_TINH", "MA_XA", "TIEN_HANG", "TIEN_GIAM", "TONG_THANH_TOAN"):
                self.assertNotIn(redundant, columns["DON_HANG_ONLINE"])

            self.assertIsNotNone(cursor.execute(
                "SELECT OBJECT_ID(N'dbo.THUOC_DMS', N'U');"
            ).fetchone()[0])
            self.assertIsNotNone(cursor.execute(
                "SELECT OBJECT_ID(N'dbo.vw_DanhSachPhieuNhap', N'V');"
            ).fetchone()[0])
            self.assertIsNotNone(cursor.execute(
                "SELECT OBJECT_ID(N'dbo.vw_TongTienDonHangOnline', N'V');"
            ).fetchone()[0])
        finally:
            cursor.close()

    def check_report_reconciliation(self, db, stock):
        """Reconcile the entire demo before later tests move document dates."""
        from datetime import date
        from types import SimpleNamespace
        from zipfile import ZipFile

        from backend.routes.reports import REPORTS, _build_workbook, _report_parameters

        context = SimpleNamespace(db=db, principal={"permissions": ["report_center"]})
        totals = {}
        for key, definition in REPORTS.items():
            with self.subTest(report=key):
                start, end = (None, None) if definition.get("today_only") else (date(1753, 1, 1), date(9999, 12, 30))
                payload = _report_parameters(key, context, start, end, "day", "", 5, "all")
                totals[key] = payload["totals"]
                amount_col = {"daily_sales": 5, "sales_detail": 5, "sales_time": 4, "cash_flow": 1,
                              "sales_employee": 5, "revenue": 2, "revenue_by_shift": 3, "shift": 8, "shift_history": 8}
                if key in ("shift","shift_history","revenue_by_shift"):
                    end_col = len(payload["headers"]) - 1
                    self.assertAlmostEqual(totals[key][end_col] + totals[key][end_col-1],
                                           totals[key][amount_col[key]], places=2)
                with ZipFile(_build_workbook(key, payload)) as workbook:
                    self.assertIsNone(workbook.testzip())
                if key == "stock_movement":
                    closing = {row[0]: row[9] for row in payload["rows"]}
                    for row in payload["rows"]:
                        self.assertEqual(row[3] + row[5] - row[7], row[9])
                if key == "current_inventory":
                    physical = {row[1]: row[4] for row in payload["rows"]}
                    for row in payload["rows"]:
                        self.assertEqual(row[4] - row[9], row[10])
        self.assertEqual(physical, closing)
        self.assertEqual(totals["stock_movement"][9], stock)
        self.assertEqual(totals["stock_card"][8], totals["stock_movement"][5])
        self.assertEqual(totals["stock_card"][10], totals["stock_movement"][7])
        self.assertEqual(totals["sales_time"][6], totals["sales_detail"][7])
        self.assertEqual(totals["channel_sales"][7], totals["sales_time"][6])
        self.assertEqual(totals["best_sellers"][5], totals["sales_product"][3])
        self.assertEqual(totals["revenue"][6], totals["actual_profit"][8])
        for key, index in [("sales_product",5), ("revenue",2), ("sales_employee",5), ("promotion",6), ("sales_detail",5)]:
            self.assertEqual(totals[key][index], totals["channel_sales"][5], key)
        self.assertEqual(totals["sales_time"][1], totals["channel_sales"][2])
        self.assertEqual(totals["sales_time"][7]+totals["sales_time"][8]+totals["online_sales"][5], totals["sales_time"][4])
        self.assertEqual(totals["actual_profit"][5], totals["channel_sales"][7])
        if not totals["actual_profit"][10]:
            self.assertAlmostEqual(totals["actual_profit"][8], totals["actual_profit"][5]
                                   - totals["actual_profit"][6] - totals["actual_profit"][7], places=2)
        self.assertEqual(totals["cash_flow"][2], totals["import_detail"][9])

    def test_document_reports_disambiguate_employees_and_suppliers(self):
        from core.bao_cao.repository import BaoCaoRepository

        db = connect("CSDLQLNHASACH", autocommit=False)
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        cursor = db.cursor()
        self.addCleanup(cursor.close)
        cursor.execute("""
            SET NOCOUNT ON;
            INSERT dbo.NHAN_VIEN(MANV,TENNV,VAITRO)
            VALUES ('RPN-1',N'An',N'Quản lý'),('RPN-2',N'An',N'Quản lý');
            INSERT dbo.NHA_CUNG_CAP(MANCC,TENNCC)
            VALUES ('RPN-A',N'Lạc Việt'),('RPN-B',N'Lạc Việt');
            INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT)
            VALUES ('RPN-SP',N'Sách',N'Cuốn',100,10,0);
            INSERT dbo.PHIEU_NHAP(MAPN,NGAYNHAP,LOAIPHIEUNHAP,MANV,MANCC)
            VALUES ('RPN-P1','20261203',N'Mua','RPN-1','RPN-A'),('RPN-P2','20261203',N'Mua','RPN-2','RPN-B');
            INSERT dbo.CHI_TIET_PHIEU_NHAP(MAPN,MASP,DONGIA,SOLUONG,VAT)
            VALUES ('RPN-P1','RPN-SP',60,1,0),('RPN-P2','RPN-SP',60,2,0);
            INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV)
            VALUES ('RPN-H1','20261203',100,1,'RPN-1'),('RPN-H2','20261203',100,1,'RPN-2');
            INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
            VALUES ('RPN-H1','RPN-SP',100,1,0,60),('RPN-H2','RPN-SP',100,1,0,60);
            INSERT dbo.PHIEU_DOI_TRA(MAPDT,NGAY_DOI_TRA,LY_DO,TONG_TIEN_HOAN,MAHD,MANV)
            VALUES ('RPN-T1','20261203',N'Trả',100,'RPN-H1','RPN-2');
            INSERT dbo.CHI_TIET_DOI_TRA(MASP,MAPDT,SOLUONG,TINHTRANGHANG,HINH_THUC_XU_LY)
            VALUES ('RPN-SP','RPN-T1',1,1,0);
        """)
        repo = BaoCaoRepository(db)
        day = "2026-12-03"
        sales = repo.daily_sales_report(day, day, keyword="RPN-")
        self.assertEqual({row[0]: row[8] for row in sales}, {
            "RPN-H1": "An · RPN-1", "RPN-H2": "An · RPN-2", "RPN-T1": "An · RPN-2",
        })
        self.assertEqual(repo.return_detail_report(day, day, "RPN-")[0][3], "An · RPN-2")
        imports = repo.import_detail_report(day, day, "RPN-")
        self.assertEqual({(row[3], row[11], row[9]) for row in imports},
                         {("Lạc Việt · RPN-A", "An · RPN-1", 60), ("Lạc Việt · RPN-B", "An · RPN-2", 120)})

    def test_stock_sales_filter_only_after_selecting_latest_shipment(self):
        from contextlib import closing
        from core.bao_cao.repository import BaoCaoRepository

        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            db.execute("""
                SET NOCOUNT ON;
                EXEC dbo.sp_LuuDiaGioi 'staging',9681,9682,N'Tỉnh',N'Phường';
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
                VALUES ('NETVD',N'Sách',N'Cuốn',200,100,20,0);
                INSERT dbo.DON_HANG_ONLINE(MADH,SESSION_KEY,TRANGTHAI,TRANGTHAI_THANH_TOAN,
                    TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT CONCAT('NETVD',N),REPLICATE('S',64),'DA_GIAO','COD_DA_THU',N'Thử','0',9682,N'Thử'
                FROM (VALUES(1),(2),(3)) V(N);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE(MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
                SELECT CONCAT('NETVD',N),'NETVD',N'Sách',200,0,N FROM (VALUES(1),(2),(3)) V(N);
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAYTAO,NGAY_GIAO_THANH_CONG)
                SELECT CONCAT('NETVD',N),'Test','GIAO_THANH_CONG','20401230','20401231'
                FROM (VALUES(1),(2),(3)) V(N);
                -- Same creation time. Higher MAVD wins even if outside the day or undelivered.
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAYTAO,NGAY_GIAO_THANH_CONG)
                VALUES ('NETVD1','Test','DANG_GIAO','20401230',NULL),
                       ('NETVD2','Test','GIAO_THANH_CONG','20401230','20410101'),
                       ('NETVD3','Test','GIAO_THANH_CONG','20401230','2040-12-31T23:59:59.999');
                -- A later insert with an earlier creation time must lose.
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAYTAO)
                VALUES ('NETVD3','Test','DANG_GIAO','20401229');
                SET NOCOUNT OFF;
                EXECUTE AS USER='admin';
            """)
            repo = BaoCaoRepository(db)
            for day, expected in (("2040-12-31", (3, 23, 3)), ("2041-01-01", (2, 0, 2))):
                rows = repo.stock_sales_by_hour(day, day, ["NETVD"])
                self.assertEqual([tuple(row[3:]) for row in rows if row[0] == "NETVD"], [expected])
            db.execute("REVERT;")
            db.rollback()

    def test_stock_chart_combines_store_and_risk_leaders_without_duplicate_hours(self):
        from core.bao_cao.repository import BaoCaoRepository

        db = connect("CSDLQLNHASACH", autocommit=False)
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        db.execute("""
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
            SELECT CONCAT('TOP',N), N'Vở', N'Cuốn', 100, 60, 20, 0
            FROM (VALUES(1),(2),(3),(4),(5),(6),(7)) V(N);
            INSERT dbo.HOA_DON (MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV)
            VALUES ('TOP-SALE','20251107 12:00',2800,1,'admin');
            INSERT dbo.CHI_TIET_HOA_DON (MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
            SELECT 'TOP-SALE', CONCAT('TOP',N), 100, N, 0, 60
            FROM (VALUES(1),(2),(3),(4),(5),(6),(7)) V(N);
        """)
        rows = BaoCaoRepository(db).stock_sales_by_hour("2025-11-07", "2025-11-07", ["TOP7", "TOP1"])
        self.assertEqual([(row[0], row[3], row[4], row[5]) for row in rows],
                         [(f"TOP{n}", n, 12, n) for n in (7, 6, 5, 4, 3, 1)])

    def test_report_documents_and_channel_totals_reconcile_in_vietnam_time(self):
        from unittest.mock import patch
        from backend.online_time import VIETNAM_TIMEZONE
        from backend.routes.overview import sales_overview
        from core.bao_cao.repository import BaoCaoRepository

        db = connect("CSDLQLNHASACH", autocommit=False)
        self.addCleanup(db.close)
        self.addCleanup(db.rollback)
        cursor = db.cursor()
        self.addCleanup(cursor.close)
        cursor.execute("""
            SET NOCOUNT ON;
            CREATE USER ci_reports WITHOUT LOGIN;
            ALTER ROLE rl_KeToan ADD MEMBER ci_reports;
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
            VALUES ('RP1',N'Sách',N'Cuốn',100,60,10,0);
            INSERT dbo.CA_LAM_VIEC (SOCA,TGMO,TGDONG,NGAYLAM,TMDAUCA,TMCUOICA)
            VALUES (3,'22:00','06:00','20261201',0,0);
            DECLARE @Ca INT = SCOPE_IDENTITY();
            INSERT dbo.CA_LAM_VIEC (SOCA,TGMO,TGDONG,NGAYLAM,TMDAUCA)
            VALUES (1,'07:00','12:00','20261202',0);
            INSERT dbo.LAMCA (MANV,MACA) VALUES ('admin',@Ca);
            INSERT dbo.HOA_DON (MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV,MACA)
            VALUES ('RP-SALE','20261201 22:30',200,1,'admin',@Ca),
                   ('RP-NIGHT','20261202 01:00',100,1,'admin',@Ca),
                   ('RP-CANCEL','20261202 02:00',0,0,'admin',@Ca);
            INSERT dbo.CHI_TIET_HOA_DON (MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
            VALUES ('RP-SALE','RP1',100,2,0,60), ('RP-NIGHT','RP1',100,1,0,60);
            INSERT dbo.PHIEU_DOI_TRA (MAPDT,NGAY_DOI_TRA,LY_DO,TONG_TIEN_HOAN,MAHD,MANV)
            VALUES ('RP-REFUND','20261202 02:00',N'Trả',100,'RP-SALE','admin');
            INSERT dbo.CHI_TIET_DOI_TRA (MASP,MAPDT,SOLUONG,TINHTRANGHANG,HINH_THUC_XU_LY)
            VALUES ('RP1','RP-REFUND',1,1,0);
            UPDATE dbo.SAN_PHAM SET SLTON=SLTON+1 WHERE MASP='RP1';

            EXEC dbo.sp_LuuDiaGioi 'staging',3,4,N'Tỉnh',N'Phường';
            INSERT dbo.DON_HANG_ONLINE
                (MADH,TRANGTHAI,TRANGTHAI_THANH_TOAN,PHI_VAN_CHUYEN,SESSION_KEY,
                 TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
            SELECT X.ID,X.TT,X.PAY,15,REPLICATE('a',64),N'Test','0',4,N'Test'
            FROM (VALUES ('RP-A','DA_GIAO','COD_CHO_THU'), ('RP-B','DA_HOAN_TAT','COD_DA_THU'),
                         ('RP-C','DA_HUY','DA_HOAN_TIEN'), ('RP-D','DA_XAC_NHAN','COD_CHO_THU')) X(ID,TT,PAY);
            INSERT dbo.CHI_TIET_DON_HANG_ONLINE (MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG,TIEN_GIAM)
            SELECT MADH,'RP1',N'Sách',100,0,2,10 FROM dbo.DON_HANG_ONLINE WHERE MADH LIKE 'RP-%';
            INSERT dbo.GIU_HANG_DON_HANG (MADH,MASP) VALUES ('RP-D','RP1');
            INSERT dbo.VAN_DON (MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAYTAO,NGAY_GIAO_THANH_CONG)
            VALUES ('RP-A','Test','GIAO_THAT_BAI','20261128',NULL),
                   ('RP-A','Test','GIAO_THANH_CONG','20261129','2026-12-02T00:00:00'),
                   ('RP-B','Test','GIAO_THANH_CONG','20261129','2026-12-03T00:00:00'),
                   ('RP-C','Test','DA_HOAN_VE','20261129',NULL);
            INSERT dbo.LICH_SU_DON_HANG (MADH,TRANGTHAI_MOI,NGUON_CAP_NHAT,NGAYCAPNHAT)
            VALUES ('RP-C','DA_HUY','HE_THONG','2026-12-02T00:00:00');
            INSERT dbo.YEU_CAU_TRA_HANG_ONLINE (MADH,MANV_LAP,KENH,LY_DO,KHOA_GUI,DAU_VAN_TAY,NGAY_YEU_CAU)
            VALUES ('RP-A','admin','CHAT',N'Lỗi','test','test','2026-12-02T23:59:59');
            INSERT dbo.CHI_TIET_TRA_HANG_ONLINE (MAYC,MASP,SOLUONG) VALUES (SCOPE_IDENTITY(),'RP1',1);
            INSERT dbo.GIU_HANG_DON_HANG(MADH,MASP,GIAVON_XUAT,TRANGTHAI,NGAYCAPNHAT)
            VALUES ('RP-A','RP1',42,'DA_XUAT','20261130');
            INSERT dbo.CHUONG_TRINH_KM(MAKM,TENKM,TYLEGIAM,NGAYBD,NGAYKT,PHAM_VI)
            VALUES ('VOUCHER-RP',N'Voucher báo cáo',5,'20261101','20261231','shop');
            UPDATE dbo.DON_HANG_ONLINE SET NGAYDAT='2026-12-02T00:00:00',
               MAKM=CASE WHEN MADH='RP-B' THEN NULL ELSE 'VOUCHER-RP' END WHERE MADH LIKE 'RP-%';
            EXECUTE AS USER = 'ci_reports';
        """)
        repo = BaoCaoRepository(db)
        first, day = "2026-12-01", "2026-12-02"
        self.assertEqual(repo.daily_sales_report(first, first)[0][6:8], (0, 200))
        refunds = repo.daily_sales_report(day, day, keyword="RP-SALE")
        self.assertEqual(len(refunds), 1)
        self.assertEqual(refunds[0][0], "RP-REFUND")
        self.assertEqual(refunds[0][6:8], (100, -100))
        self.assertEqual(repo.shift_report(first, first)[0][6:11], (2, 3, 300, 1, 100))
        self.assertEqual(repo.closed_shift_report(first, first), [])
        self.assertEqual([row[2] for row in repo.closed_shift_report(day, day)], [3])
        self.assertEqual(repo.cash_flow_report(day, day)[0][1:], (100, 0, 100, 100, 0, 100, 0))
        self.assertEqual(refunds[0][12:], (None, None, 0, 0))
        self.assertEqual(repo.closed_shift_report(day, day)[0][-2:], (300, 0))
        channels = {row[1]: row[2:] for row in repo.channel_sales_report(day, day)}
        self.assertEqual(repo.sales_by_period_report(day, day)[0][1:], (2,300,10,290,100,190,100,0))
        self.assertEqual(repo.sales_by_product_report(day,day,"RP1")[0][3:6], (3,300,290))
        self.assertEqual(repo.sales_by_employee_report(day,day,"Shop")[0][2:7], (1,200,10,190,0))
        self.assertEqual(repo.promotion_report(day,day,"VOUCHER-RP")[0][3:7], (1,200,10,190))
        self.assertEqual(repo.revenue_report(day,day)[0][1:], (3,290,84,0,100,106,100,0))
        self.assertIsNone(repo.revenue_report("2026-12-03","2026-12-03")[0][6])
        self.assertEqual(repo.cash_flow_report("2026-12-03","2026-12-03")[0][1],190)
        self.assertEqual([r[0] for r in repo.daily_sales_report(day,day,keyword="Shop")], ["RP-A"])
        self.assertEqual([r[0] for r in repo.daily_sales_report("2026-12-03","2026-12-03",keyword="Shop")], ["RP-B"])
        self.assertEqual(channels["Shop"], (1, 200, 10, 190, 0, 190, 15, 205, 0))
        with patch("backend.routes.overview.datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 2, 16, tzinfo=VIETNAM_TIMEZONE)
            dashboard = sales_overview(AuthenticatedContext("ci", {}, db, {"permissions": ["home", "report_center"]}))
        self.assertEqual(dashboard["totals"]["day"]["amount"], 190)
        for local_day in (first, day, "2026-12-03"):
            ledger = [Decimal(0)] * 24
            for row in repo.daily_sales_report(local_day, local_day):
                if row[10] == "Hợp lệ":
                    ledger[row[1].hour] += row[7]
            hours = repo.hourly_sales(local_day)
            self.assertEqual(len(hours), len({h for h, _ in hours}))
            by_hour = dict(hours)
            self.assertEqual([by_hour.get(h, 0) for h in range(24)], ledger)
        self.assertEqual(dashboard["totals"]["day"]["orders"], 2)
        self.assertEqual(dashboard["totals"]["day"]["delivered"], 1)
        # The selected range cuts through Q4. All five procedures keep the exact
        # filter while dating the aggregate to the start of that quarter.
        for query in (repo.channel_sales_report, repo.cash_flow_report, repo.revenue_report,
                      repo.actual_profit_report, repo.sales_by_period_report):
            quarterly = query(day, day, "quarter")
            self.assertEqual({str(row[0]) for row in quarterly}, {"2026-10-01"})
            self.assertCountEqual([row[1:] for row in quarterly], [row[1:] for row in query(day, day)])
        quarter = repo.channel_sales_report(first, "2026-12-03", "quarter")
        self.assertEqual([row[2] for row in quarter if row[1]=="Shop"], [2])
        self.assertEqual(dashboard["daily"][-1]["amount"], 190)
        self.assertEqual(repo.online_sales_report(day, day)[0][0], "RP-A")
        # Cost at issue differs from current purchase price. Cross-day returns restore only the original cost.
        profit = {r[1]: r for r in repo.actual_profit_report(day, day)}
        self.assertEqual(profit["Shop"][5:], (190, 84, 0, 106, Decimal("55.79"), 0))
        self.assertEqual(profit["Tại quầy"][5:], (0, 0, 0, 0, None, 0))
        missing = repo.actual_profit_report("2026-12-03", "2026-12-03")[0]
        self.assertEqual(missing[6:], (None, 0, None, None, 1))
        order = repo.restock_report(day, 2, 7, 2, "RP1")[0]
        self.assertEqual(order[5:10], (8, 2, 6, 4, 16))
        self.assertEqual(order[3:5], (10, 600))
        alerts = {r[0]: r for r in repo.stock_alerts(day, 2, 7, 2, 90)}
        self.assertEqual(alerts["RP1"][3:8], (8, 2, 6, 4, 10))
        # 22:30 at the counter, midnight Shop delivery, then a sale and a refund.
        hourly = repo.stock_sales_by_hour(first, day, ["RP1", "RP2"])
        self.assertEqual([tuple(row[4:]) for row in hourly if row[0] == "RP1"],
                         [(22, 2), (24, 2), (25, 1), (26, -1)])
        self.assertEqual(sum(row[5] for row in hourly if row[0] == "RP1"), alerts["RP1"][6])
        self.assertIn(("RP1", "Sách", "Cuốn", 4, 22, 2),
                      [tuple(row) for row in repo.stock_sales_by_hour(first, day, [])])
        recent = {r[0]: r for r in repo.stock_alerts(day, 30, 14, 2, 90)}["RP1"]
        self.assertGreaterEqual(recent[10] / recent[11], 4 / 3)
        self.assertEqual(recent[7], (recent[10] * 14 + recent[11] - 1) // recent[11] + 2 - 6)
        self.assertFalse(repo.restock_report(day, 2, 1, 0, "RP1"))
        performance = repo.voucher_report(day, day, "VOUCHER-RP")[0]
        self.assertEqual(performance[3:13], (3, 1, 1, Decimal("33.33"), 200, 10, 190, 190, 0, 5))
        self.assertEqual(performance[13:], (84, 106, Decimal("55.79"), 0, 0))
        self.assertEqual(repo.online_sales_report("2026-12-03", "2026-12-03")[0][7:9], (0, 205))
        self.assertEqual(repo.best_sellers_report(day, day, "RP1")[0][3:], (1, 2, 3, 100, 200, 300, 6, "Còn hàng"))
        self.assertEqual(repo.best_sellers_report(day, day, "RP1", 6, "low")[0][-1], "Sắp hết")
        self.assertFalse(repo.best_sellers_report(day, day, "RP1", 5, "low"))
        # Accounting can read product totals without access to group membership.
        top = repo.overview_best_sellers(day, day, include_groups=False)
        self.assertIn(("product", "RP1", "Sách", 1, 2, 3, 6), [tuple(row) for row in top])
        self.assertEqual(repo.online_cancellations_report(day, day)[0][2:], (205, "Chờ kiểm nhận", None, 0, 205))
        self.assertEqual(repo.online_returns_report(day, day)[0][4:7], (1, 1, "Chờ duyệt"))
        self.assertEqual(repo.current_inventory_report(6, "low", "RP1")[0][9:], (2, 6, "Sắp hết"))
        self.assertEqual(repo.current_inventory_report(5, "low", "RP1"), [])
        movement = repo.stock_movement_report(day, day, "RP1")[0]
        self.assertEqual(movement[3::2], (8, 1, 1, 8))
        card = repo.stock_card_report(day, day, "RP1")
        self.assertEqual([row[12] for row in card], [8, 7, 8])
        self.assertEqual(card[0][13], 480)
        cursor.execute("REVERT;")

        # A second SKU in the same group contributes once, including when the
        # product names match. Only delivered Shop quantities count.
        cursor.execute("""
            CREATE USER ci_overview WITHOUT LOGIN;
            ALTER ROLE rl_QuanLy ADD MEMBER ci_overview;
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT)
            VALUES ('RP2',N'Sách',N'Cuốn',100,60,10,0);
            INSERT dbo.CHI_TIET_HOA_DON (MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
            VALUES ('RP-NIGHT','RP2',100,4,0,60);
            INSERT dbo.NHOM_SAN_PHAM(TENNHOM) VALUES (N'Bộ sách thử');
            DECLARE @GroupId INT = SCOPE_IDENTITY();
            INSERT dbo.THANH_VIEN_NHOM(MASP,MANHOM,THUTU)
            VALUES ('RP1',@GroupId,0),('RP2',@GroupId,1);
            EXECUTE AS USER = 'ci_overview';
        """)
        top = repo.overview_best_sellers(day, day, include_groups=True)
        self.assertIn(("Bộ sách thử", 5, 2, 7), [row[2:6] for row in top if row[0] == "group"])
        self.assertEqual({row[1]: row[5] for row in top if row[0] == "product" and row[1] in ("RP1", "RP2")},
                         {"RP1": 3, "RP2": 4})
        cursor.execute("REVERT;")

        # A second delivery in the same order cohort has no recorded issue cost.
        cursor.execute("UPDATE dbo.DON_HANG_ONLINE SET MAKM='VOUCHER-RP' WHERE MADH='RP-B';")
        incomplete = repo.voucher_report(day, day, "VOUCHER-RP")[0]
        self.assertEqual(incomplete[4], 2)
        self.assertEqual(incomplete[9], 380)
        self.assertEqual(incomplete[13:], (None, None, None, 1, 0))

    def test_sale_return_and_reversal_use_current_prices_and_restore_stock_once(self):
        import json

        db = connect()
        self.addCleanup(db.close)
        name = "CSDLQLNHASACH_CI_POS"
        execute_file(db, "database/script.sql", {"CSDLQLNHASACH": name})
        admin = connect(name, user="admin", password=self.admin_password)
        self.addCleanup(admin.close)
        cursor = admin.cursor()
        self.addCleanup(cursor.close)
        cursor.execute("""
            INSERT dbo.SAN_PHAM (MASP, TENSP, DVT, GIABAN, SLTON, VAT)
            VALUES ('CI-POS', N'Sách', N'Cuốn', 50000, 2, 0);
        """)

        def inventory():
            return tuple(cursor.execute(
                "SELECT SLTON, IS_DELETED FROM dbo.SAN_PHAM WHERE MASP = 'CI-POS'"
            ).fetchone())

        def sell(price, vat):
            items = [{"product_code": "CI-POS", "quantity": 1, "price": price, "vat": vat}]
            return cursor.execute("""
                EXEC dbo.sp_TaoHoaDon @MANV='admin', @TIENKHACHDUA=100000, @ChiTietJson=?;
            """, json.dumps(items)).fetchone()[0]

        for price, vat in ((49000, 0), (50000, 5)):
            with self.subTest(price=price, vat=vat):
                with self.assertRaisesRegex(pyodbc.Error, "51111"):
                    sell(price, vat)
                self.assertEqual(inventory(), (2, False))

        invoice = sell(50000, 0)
        self.assertEqual(inventory(), (1, False))
        cursor.execute("UPDATE dbo.SAN_PHAM SET IS_DELETED=1 WHERE MASP='CI-POS';")
        refund = """
            EXEC dbo.sp_TaoPhieuDoiTra @MAHD=?, @MANV='admin', @LY_DO=N'Hoàn sách',
                @ChiTietJson=N'[{"product_code":"CI-POS","quantity":1,"condition":1,"action":0}]',
                @RestoreJson=?;
        """
        with self.assertRaisesRegex(pyodbc.Error, "51814"):
            cursor.execute(refund, invoice, "[]")
        self.assertEqual(inventory(), (1, True))
        voucher = cursor.execute(refund, invoice, '["CI-POS"]').fetchone()[0]
        self.assertEqual(inventory(), (2, False))
        with self.assertRaisesRegex(pyodbc.Error, "51204"):
            cursor.execute("EXEC dbo.sp_HuyHoaDon @MAHD=?, @MANV='admin';", invoice)
        self.assertEqual(inventory(), (2, False))

        delete_return = "EXEC dbo.sp_XoaPhieuDoiTra @MAPDT=?;"
        cursor.execute(delete_return, voucher).fetchone()
        self.assertEqual(inventory(), (1, False))
        with self.assertRaisesRegex(pyodbc.Error, "51902"):
            cursor.execute(delete_return, voucher)
        self.assertEqual(inventory(), (1, False))

    def test_voucher_web_checkout_is_scoped_revalidated_and_persisted(self):
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from backend.online_security import StoreSessionStore
        from backend.routes.storefront import router
        from core.hoa_don.repository import HoaDonRepository
        from core.khuyen_mai.repository import KhuyenMaiRepository
        from core.khuyen_mai.service import KhuyenMaiService
        from tests.test_ghn import FakeGhn, ghn_settings

        self.database.cursor().execute("""
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT,HIEN_THI_ONLINE)
            VALUES ('VBOOK',N'Sách',N'Cuốn',100000,40000,10,0,1),('VPEN',N'Bút',N'Cây',12000,5000,10,0,1);
        """)
        admin = connect("CSDLQLNHASACH",user="admin",password=self.admin_password,autocommit=False)
        self.addCleanup(admin.close)
        repo = KhuyenMaiRepository(admin)
        service = KhuyenMaiService(repo)
        self.assertTrue(any(p["code"]=="VBOOK" for p in repo.voucher_products()))
        now = datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None)
        data = dict(name="CI", start_at=now-timedelta(hours=1), end_at=now+timedelta(hours=1))
        rule = dict(product_code="VBOOK",kind="percent",value=20)
        campaign = dict(data,scope="items",voucher_code="book20",discount_rate=0,items=[rule], minimum_subtotal=212000)
        code = service.create_promotion(campaign, can_manage=True)
        common = service.create_promotion(dict(data,scope="both",voucher_code="CART10",discount_rate=10,minimum_subtotal=200000),
                                          can_manage=True)
        web = service.create_promotion(dict(data,scope="shop",voucher_code="CART15",discount_rate=15,
                                             max_discount=14000,usage_limit=1,budget=14000),
                                       can_manage=True)
        self.assertEqual(code, "BOOK20")
        self.assertEqual(repo.get_promotion(code)[7:], ("items", 212000, False, 0, 0, 0, 0, 0, 0, False, 0, False, 0, 0))
        self.assertEqual(repo.get_promotion(web)[10], 14000)
        self.assertEqual(repo.voucher_items(code)[0]["value"], 20)
        eligible = {r[0] for r in HoaDonRepository(admin).list_active_promotions()}
        self.assertIn(common, eligible)
        self.assertFalse({web,code} & eligible)
        admin.commit()
        for forbidden, error in ((web, "51112"), (code, "51112"), (common, "51131")):
            with self.assertRaisesRegex(pyodbc.Error, error):
                admin.cursor().execute("""
                    EXEC dbo.sp_TaoHoaDon @MANV='admin',@TIENKHACHDUA=300000,@MAKM=?,
                      @ChiTietJson=N'[{"product_code":"VBOOK","quantity":1,"price":100000,"vat":0}]';
                """, forbidden)
            admin.rollback()

        receipt_code = admin.cursor().execute("""
            EXEC dbo.sp_TaoHoaDon @MANV='admin',@TIENKHACHDUA=180000,@MAKM=?,
              @ChiTietJson=N'[{"product_code":"VBOOK","quantity":2,"price":100000,"vat":0}]';
        """, common).fetchone()[0]
        self.assertTrue(receipt_code)
        admin.commit()
        with self.assertRaisesRegex(pyodbc.Error, "52610"):
            service.update_promotion(common, dict(campaign, voucher_code="CART10"), can_manage=True)
        with self.assertRaisesRegex(pyodbc.Error, "52610"):
            service.soft_delete_promotion(common,can_manage=True)
        service.rename_promotion(common, "Giảm toàn đơn", can_manage=True)
        self.assertTrue(repo.get_promotion(common)[9])
        admin.commit()

        app = FastAPI()
        factory = lambda: connect("CSDLQLNHASACH", user="bookhub_online_api",
                                  password=self.service_password, autocommit=False)
        app.state.store_sessions = StoreSessionStore(connection_factory=factory)
        app.state.online_db_factory = factory
        app.include_router(router)
        install_chat(app)
        store = "/api/v1/storefront"
        with (patch.dict(os.environ, ghn_settings()), patch("backend.ghn.httpx.request", FakeGhn()),
              TestClient(app) as client):
            headers = {"X-CSRF-Token": self._current_storefront_csrf(client), "Idempotency-Key": "test-voucher"}
            for sku, qty in (("VBOOK",2),("VPEN",1)):
                cart = client.post(store + "/cart/items", json=dict(product_code=sku, quantity=qty), headers=headers)
                self.assertEqual(cart.status_code, 200, cart.text)
            base = dict(province_id=17, ward_id=10101, address_detail="10 Nguyễn Văn Linh",
                        payment_method="COD", cart_revision=cart.json()["revision"])

            def quote(voucher):
                response = client.post(store+"/shipping/ghn/quote", json=dict(base,voucher_code=voucher), headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()

            self.assertEqual(quote("CART10")["total"], 212000 - 21200 + 21800)
            self.assertEqual(quote("CART15")["discount"], 14000)
            offer = quote("book20")
            self.assertEqual(offer["line_discounts"], {"VBOOK": 40000})
            order = dict(base, receiver_name="Test Buyer", receiver_phone="0912345678",
                         voucher_code="BOOK20",expected_total=193800,ghn_quote=offer["quote"])
            post = lambda payload: client.post(store+"/orders",json=payload,headers=headers)
            self.assertEqual(post(dict(order,voucher_code=["BOOK20","CART10"])).status_code,422)
            self.assertEqual(post(dict(order,voucher_code="CART10")).status_code,409)
            service.update_promotion(code, dict(campaign, max_discount=12000), can_manage=True)
            self.assertEqual(post(order).status_code, 409)
            limited = quote("BOOK20")
            self.assertEqual(limited["max_discount"], 12000)
            self.assertEqual(limited["line_discounts"], {"VBOOK": 12000})
            self.assertEqual(limited["total"], 221800)
            service.update_promotion(code, dict(campaign, minimum_subtotal=212001), can_manage=True)
            blocked = post(order)
            self.assertEqual(blocked.status_code, 409)
            self.assertIn("Mua thêm 1 đ", blocked.json()["detail"])
            service.update_promotion(code, dict(campaign, minimum_subtotal=0), can_manage=True)
            service.update_voucher_items(code,[dict(rule,kind="amount",value=10000)])
            self.assertEqual(post(order).status_code,409)
            offer = quote("BOOK20")
            order.update(expected_total=213800,ghn_quote=offer["quote"])
            placed = post(order)
            self.assertEqual(placed.status_code,201,placed.text)
            order_id = placed.json()["order_code"]
            self.assertTrue(repo.get_promotion(code)[9])
            self.assertTrue(repo.voucher_items(code)[0]["locked"])
            admin.commit()
            pen = dict(rule, product_code="VPEN")
            original = dict(rule,kind="amount",value=10000)
            with self.assertRaisesRegex(pyodbc.Error, "52610"):
                service.update_promotion(code, campaign, can_manage=True)
            with self.assertRaisesRegex(pyodbc.Error, "52610"):
                service.soft_delete_promotion(code,can_manage=True)
            service.rename_promotion(code, "Đổi tên sau khi dùng", can_manage=True)
            service.update_voucher_items(code, [original, pen])
            self.assertEqual([r["locked"] for r in repo.voucher_items(code)], [True, False])
            with self.assertRaisesRegex(pyodbc.Error, "52611"):
                service.update_voucher_items(code, [pen])
            with self.assertRaisesRegex(pyodbc.Error, "52611"):
                service.update_voucher_items(code, [rule, pen])
            service.update_voucher_items(code, [original])
            self.assertEqual(len(repo.voucher_items(code)), 1)
            admin.commit()
            self.assertEqual(post(order).json()["order_code"],order_id)
            lookup = client.post(store + "/orders/lookup", headers=headers, json={
                "order_code": order_id, "receiver_phone": order["receiver_phone"],
            })
            self.assertEqual(lookup.status_code, 200, lookup.text)
            receipt = lookup.json()["item"]
            self.assertEqual(receipt["voucher_code"], "BOOK20")
            self.assertEqual([line["discount"] for line in receipt["items"]], [20000, 0])
            saved = self.database.cursor().execute("""
                SELECT D.MAKM, C.MASP, C.TIEN_GIAM, P.SOTIEN FROM dbo.DON_HANG_ONLINE D
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON D.MADH=C.MADH
                JOIN dbo.GIAO_DICH_THANH_TOAN P ON D.MADH=P.MADH WHERE D.MADH=? ORDER BY C.MASP
            """,order_id).fetchall()
            self.assertEqual([tuple(r) for r in saved],[(code,"VBOOK",20000,213800),(code,"VPEN",0,213800)])

            # A fresh checkout uses one whole-basket code, including both lines but excluding freight.
            headers["Idempotency-Key"] = "test-whole-order"
            for sku in ("VPEN", "VBOOK"):
                cart = client.post(store + "/cart/items", json=dict(product_code=sku, quantity=1), headers=headers)
                self.assertEqual(cart.status_code, 200, cart.text)
            base["cart_revision"] = cart.json()["revision"]
            unused = service.create_promotion(dict(data,scope="shop",voucher_code="STOP",discount_rate=10),can_manage=True)
            service.soft_delete_promotion(unused, can_manage=True)
            stopped = client.post(store+"/shipping/ghn/quote", json=dict(base, voucher_code="STOP"), headers=headers)
            self.assertEqual(stopped.status_code, 409)
            offer = quote("CART15")
            self.assertEqual(offer["line_discounts"], {"VBOOK": 12500, "VPEN": 1500})
            whole = post(dict(order, **base, voucher_code="CART15", expected_total=119800, ghn_quote=offer["quote"]))
            self.assertEqual(whole.status_code, 201, whole.text)
            stored = self.database.cursor().execute("""
                SELECT D.MAKM, T.TIEN_HANG, T.TIEN_GIAM, T.TONG_THANH_TOAN
                FROM dbo.DON_HANG_ONLINE D JOIN dbo.vw_TongTienDonHangOnline T ON T.MADH=D.MADH
                WHERE D.MADH=?
            """, whole.json()["order_code"]).fetchone()
            self.assertEqual(tuple(stored), (web, 112000, 14000, 119800))
            with self.assertRaisesRegex(pyodbc.Error, "52610"):
                admin.cursor().execute("UPDATE dbo.CHUONG_TRINH_KM SET GIAM_TOI_DA=0 WHERE MAKM=?", web)
            admin.rollback()
            service.rename_promotion(web, "Tên mới", can_manage=True)
            self.assertEqual(repo.get_promotion(web)[10:15], (14000, 1, 14000, 1, 14000))

            # Sale price forms the cart and shipping quote. A second code applies to that price.
            headers["Idempotency-Key"] = "flash-and-voucher"
            cart = client.post(store+"/cart/items", json=dict(product_code="VBOOK", quantity=2), headers=headers)
            base["cart_revision"] = cart.json()["revision"]
            prior = quote("BOOK20")
            sale = dict(data, scope="flash", voucher_code="FLASH20", items=[rule], discount_rate=20)
            service.create_promotion(sale, can_manage=True)
            stale = post(dict(order, **base, expected_total=prior["total"], ghn_quote=prior["quote"]))
            self.assertEqual(stale.status_code, 409)
            with self.assertRaisesRegex(pyodbc.Error, "52614"):
                service.create_promotion(dict(sale, voucher_code="CONFLICT"), can_manage=True)
            fresh = client.get(store+"/cart").json()
            self.assertEqual(fresh["subtotal"], 160000)
            self.assertEqual(fresh["items"][0]["makm"], "FLASH20")
            base["cart_revision"] = fresh["revision"]
            self.assertEqual(client.post(store+"/shipping/ghn/quote",
                             json=dict(base,voucher_code="FLASH20"), headers=headers).status_code, 409)
            service.create_promotion(dict(data,scope="shop",voucher_code="EXTRA10",discount_rate=10),can_manage=True)
            offer = quote("EXTRA10")
            self.assertEqual(offer["total"], 144000+21800)
            response = post(dict(order, **base, voucher_code="EXTRA10", expected_total=offer["total"],
                                 ghn_quote=offer["quote"]))
            self.assertEqual(response.status_code, 201, response.text)
            service.soft_delete_promotion("FLASH20", can_manage=True)
            snapshot = self.database.execute("""
                SELECT D.MAKM, C.MAKM_SP, C.GIA_GOC, C.DONGIA, C.TIEN_GIAM
                FROM dbo.DON_HANG_ONLINE D JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON D.MADH=C.MADH
                WHERE D.MADH=?
            """, response.json()["order_code"]).fetchone()
            self.assertEqual(tuple(snapshot), ("EXTRA10","FLASH20",100000,80000,16000))

    def test_product_list_and_search_only_expose_current_shop_promotion(self):
        from core.san_pham.repository import SanPhamRepository

        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            db.execute("""
                DECLARE @Now DATETIME = DATEADD(HOUR, 7, SYSUTCDATETIME());
                INSERT dbo.CHUONG_TRINH_KM(MAKM,TENKM,TYLEGIAM,PHAM_VI,NGAYBD,NGAYKT)
                VALUES ('FSCW',N'Giảm giá',20,'flash',DATEADD(HOUR,-2,@Now),DATEADD(HOUR,2,@Now));
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT,HIEN_THI_ONLINE,MAKM)
                VALUES ('MAKM-CHECK',N'Sách',N'Cuốn',100000,40000,10,0,1,'FSCW');
            """)
            catalog = SanPhamRepository(db)

            def check(active):
                product, = catalog.list_products("MAKM-CHECK")
                self.assertEqual((product["makm"], product["offer_scope"], product["offer_price"]),
                                 ("FSCW", "flash", 80000) if active else (None, None, None))
                self.assertEqual(product.get("offer_remaining_ms", 0) > 0, active)
                self.assertEqual([p["masp"] for p in catalog.list_products("FSCW")],
                                 ["MAKM-CHECK"] if active else [])
                self.assertEqual(db.execute("SELECT MAKM FROM dbo.SAN_PHAM WHERE MASP='MAKM-CHECK'").fetchval(),
                                 "FSCW")

            check(True)
            db.execute("UPDATE dbo.CHUONG_TRINH_KM SET NGAYKT=DATEADD(HOUR,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MAKM='FSCW'")
            check(False)
            db.execute("""UPDATE dbo.CHUONG_TRINH_KM SET NGAYBD=DATEADD(HOUR,1,DATEADD(HOUR, 7, SYSUTCDATETIME())),
                          NGAYKT=DATEADD(HOUR,2,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MAKM='FSCW'""")
            check(False)
            db.execute("UPDATE dbo.CHUONG_TRINH_KM SET NGAYBD=DATEADD(HOUR,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MAKM='FSCW'")
            check(True)
            db.execute("EXEC dbo.sp_XoaMemKhuyenMai 'FSCW'").fetchval()
            check(False)
            db.rollback()

    def test_direct_price_is_available_without_stock_history_and_separate_from_flash(self):
        from backend.routes.storefront import featured_flash_sale
        from backend.storefront_catalog import get_product, list_products
        from backend.shop_vouchers import public_vouchers
        from core.khuyen_mai.repository import KhuyenMaiRepository
        from core.khuyen_mai.service import KhuyenMaiService
        from core.san_pham.repository import SanPhamRepository

        self.database.cursor().execute("""
            INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT,HIEN_THI_ONLINE) VALUES
                ('DEAL1',N'Sách mới',N'Cuốn',100000,40000,10,0,1),
                ('DEAL2',N'Bút',N'Cây',25000,15000,5,0,1),
                ('DEAL3',N'Hết hàng',N'Bộ',100000,50000,0,0,1)
        """)
        admin = connect("CSDLQLNHASACH",user="admin",password=self.admin_password,autocommit=False)
        self.addCleanup(admin.close)
        service = KhuyenMaiService(KhuyenMaiRepository(admin))
        now = datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None)
        for scope, code, products in (("direct","NEW15",["DEAL1"]), ("flash","NOW15",["DEAL2","DEAL3"])):
            service.create_promotion(dict(name="CI", start_at=now-timedelta(hours=1),
                end_at=now+timedelta(hours=1), scope=scope, voucher_code=code, discount_rate=15,
                items=[dict(product_code=p,kind="percent",value=15) for p in products]),can_manage=True)
        product = SanPhamRepository(admin).list_products("NEW15")[0]
        self.assertEqual((product["makm"],product["offer_scope"],product["offer_price"]),("NEW15","direct",85000))
        admin.commit()
        with connect("CSDLQLNHASACH",user="bookhub_online_api",password=self.service_password) as shop:
            direct = get_product(shop.cursor(),"DEAL1")
            self.assertEqual((direct["price"],direct["offer_scope"],direct["original_price"]),(85000,"direct",100000))
            def discounted(rate, **filters):
                return [p["product_code"] for p in list_products(shop.cursor(), keyword="DEAL", genre=None,
                        product_type=None, sort="discount_desc", limit=24, offset=0, in_stock=True,
                        min_discount=rate, **filters)["items"]]
            self.assertEqual(discounted(15), ["DEAL2", "DEAL1"])
            self.assertEqual(discounted(15, flash_only=True), ["DEAL2"])
            self.assertEqual(discounted(16), [])
            featured = [p for p in featured_flash_sale(shop)["items"] if p["product_code"].startswith("DEAL")]
            self.assertEqual([(p["product_code"],p["price"]) for p in featured], [("DEAL2",21250)])
            self.assertEqual(featured[0]["flash_sold"], 0)
            visible = public_vouchers(shop.cursor(), {"DEAL1":(Decimal(85000),1)}, None)
            self.assertFalse(any(v["code"] in ("NEW15","NOW15") for v in visible))
        for code in ("NEW15","NOW15"):
            service.soft_delete_promotion(code,can_manage=True)

    def test_customer_directory_and_combined_purchase_history(self):
        from fastapi import Response
        from backend.routes.customers import CustomerSearch, purchases, search

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            execute_batches(db, """
                CREATE USER ci_customer_manager WITHOUT LOGIN;
                CREATE USER ci_customer_cashier WITHOUT LOGIN;
                ALTER ROLE rl_QuanLy ADD MEMBER ci_customer_manager;
                ALTER ROLE rl_ThuNgan ADD MEMBER ci_customer_cashier;
                EXEC dbo.sp_LuuDiaGioi 'staging',9461,9462,N'Tỉnh',N'Phường';
                INSERT dbo.KHACH_HANG (MAKH,HOTEN,EMAIL,MATKHAU_HASH,SDT,TAO_TAI_QUAY)
                    VALUES ('CM-OLD',N'Minh Anh','cm@example.test','fixture','0900000056',1),
                           ('CM-OTHER',N'An','cm2@example.test','fixture','0900000056',0),
                           ('CM-POS',N'Khách mới','pos@example.test',NULL,'0909876543',1);
                UPDATE dbo.KHACH_HANG SET EMAIL_DA_XAC_THUC=1 WHERE MAKH='CM-OLD';
                INSERT dbo.LICH_SU_GOP_KHACH (MA_CU,MAKH) VALUES ('CM-SHOP','CM-OLD');
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,GIANHAP)
                    VALUES ('CM-SP',N'Bút máy',N'Cây',100000,0,100,10000);
                DECLARE @Jan datetime=DATEFROMPARTS(YEAR(DATEADD(HOUR, 7, SYSUTCDATETIME())),1,1);
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MAKH) VALUES
                    ('CM-H1',@Jan,300000,1,'CM-OLD'),('CM-H2',@Jan,300000,0,'CM-OLD'),
                    ('CM-H3',DATEADD(DAY,-1,@Jan),300000,1,'CM-OLD'),
                    ('CM-H4',@Jan,300000,1,NULL),('CM-H5',@Jan,300000,1,'CM-OTHER');
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
                    SELECT MAHD,'CM-SP',100000,3,0,10000 FROM dbo.HOA_DON WHERE MAHD LIKE 'CM-H%';
                INSERT dbo.PHIEU_DOI_TRA(MAPDT,NGAY_DOI_TRA,LY_DO,TONG_TIEN_HOAN,MAHD,MANV)
                    VALUES ('CM-T',@Jan,N'Trả một phần',100000,'CM-H1','admin');
                INSERT dbo.DON_HANG_ONLINE
                    (MADH,MAKH,TRANGTHAI,TRANGTHAI_THANH_TOAN,NGAYDAT,PHI_VAN_CHUYEN,
                     TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                    SELECT ID,'CM-OLD','DA_GIAO',PAY,DATEADD(HOUR,-17,@Jan),25000,N'An','0',9462,N'Test'
                    FROM (VALUES ('CM-A','COD_DA_THU'),('CM-B','COD_CHO_THU'),('CM-C','THANH_CONG')) O(ID,PAY);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE(MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG,TIEN_GIAM)
                    SELECT MADH,'CM-SP',N'Bút ban đầu',100000,0,2,10000 FROM dbo.DON_HANG_ONLINE WHERE MAKH='CM-OLD';
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAY_GIAO_THANH_CONG)
                    SELECT MADH,'Test','GIAO_THANH_CONG',@Jan
                    FROM dbo.DON_HANG_ONLINE WHERE MAKH='CM-OLD';
                INSERT dbo.BIEN_BAN_TRA_ONLINE(MADH,MANV) VALUES ('CM-C','admin');
            """, "Tra cứu lịch sử mua hàng")
            c = db.cursor()
            c.execute("EXECUTE AS USER=N'ci_customer_cashier'")
            for name in ("sp_DanhSachKhachHang", "sp_LichSuMuaHangKhach"):
                self.assertEqual(c.execute("SELECT HAS_PERMS_BY_NAME(?,'OBJECT','EXECUTE')","dbo."+name).fetchval(),0)
            c.execute("REVERT; EXECUTE AS USER=N'ci_customer_manager'")
            ctx = AuthenticatedContext("session",{},db,{"user":{"username":"QL","role":"Quản lý"},
                                                        "permissions":["customers"]})
            self.assertEqual(search(CustomerSearch(keyword="+84 925 678 123"),Response(),ctx)["total"],0)
            for word in ("CM-OLD", "CM-SHOP", "cm@example.test"):
                result = search(CustomerSearch(keyword=word, tier=1),Response(),ctx)
                self.assertEqual(result["total"],1)
                self.assertEqual(result["items"][0]["code"],"CM-OLD")
            self.assertEqual(search(CustomerSearch(keyword="CM-"),Response(),ctx)["total"],3)
            self.assertEqual(search(CustomerSearch(keyword="CM-",sort="spend",limit=1,offset=1),
                                    Response(),ctx)["items"][0]["code"],"CM-OTHER")

            def history(channel="all",credited=False,offset=0,limit=10,code="CM-OLD"):
                return purchases(Response(),code,channel,credited,offset,limit,ctx)

            result = history()
            self.assertEqual(result["customer"]["code"],"CM-OLD")
            self.assertEqual(history(code="CM-SHOP"), result)
            self.assertTrue(result["customer"]["from_counter"])
            self.assertEqual(result["customer"]["orders"],2)
            self.assertEqual(result["customer"]["spend"],390000)
            self.assertEqual(result["total"],6)
            self.assertEqual(history("online")["total"],3)
            self.assertEqual(history("pos")["total"],3)
            self.assertEqual(history(code="CM-POS")["items"],[])
            self.assertEqual(history(code="CM-POS")["customer"]["tier"],1)
            self.assertEqual([p["code"] for i in (0,2,4) for p in history(offset=i,limit=2)["items"]],
                             [p["code"] for p in result["items"]])
            paid = {p["code"]:p for p in history(credited=True)["items"]}
            self.assertEqual(set(paid),{"CM-H1","CM-A"})
            self.assertEqual(paid["CM-H1"]["annual_credit"],200000)
            self.assertEqual(paid["CM-H1"]["status"],"HOAN_MOT_PHAN")
            self.assertEqual(paid["CM-A"]["annual_credit"],190000)
            self.assertEqual(paid["CM-A"]["total"],215000)
            self.assertEqual(paid["CM-A"]["lines"][0]["name"],"Bút ban đầu")
            self.assertEqual(paid["CM-H1"]["lines"][0]["quantity"],3)
            c.execute("REVERT")
            from tests.shop_history_sql import verify_shop_history
            verify_shop_history(self, db)
            db.rollback()

    def test_shop_history_permissions_on_fresh_install(self):
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            db.execute("EXECUTE AS USER=N'bookhub_online_api'")
            self.assertEqual(db.execute(
                "SELECT HAS_PERMS_BY_NAME('dbo.sp_LichSuDonShop','OBJECT','EXECUTE')").fetchval(), 1)
            db.execute("REVERT")
            db.rollback()

    def test_counter_and_warehouse_routes_use_the_same_database(self):
        from datetime import date
        from unittest.mock import Mock
        from backend.routes import invoices, stock_issues

        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            # Các API dùng cursor thật nhưng để giao dịch ngoài hoàn tác toàn bộ dữ liệu thử.
            connection = Mock(spec=["cursor", "commit", "rollback"])
            connection.cursor = db.cursor
            context = AuthenticatedContext("session", {}, connection, {
                "user":{"username":"admin","role":"Quản trị hệ thống"},
                "permissions":["stock_issues","invoices"],
            })
            db.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                VALUES ('PX-API',N'Bút máy',N'Cây',200000,12,0,50000);
            """)
            item = {"product_code":"PX-API","quantity":1}
            profile = invoices.MemberInput(contact="thuy@shop.test", additional_contact="0912 555 999", full_name="Thủy")
            member = invoices.resolve_member(profile,context)
            sale = invoices.InvoiceCreate(items=[item], customer_code=member["code"], cash=500000)
            for _ in range(5):
                receipt = invoices.create_invoice(sale,context)
            header = invoices.get_invoice_detail(receipt["mahd"],context)["header"]
            self.assertEqual(header["customer_name"],"Thủy")
            progress = invoices.resolve_member(invoices.MemberInput(contact="+84912555999"),context)
            self.assertEqual((progress["tier"],progress["orders"],progress["spend"]), (2,5,1000000))
            data = stock_issues.lookups(context)
            self.assertEqual(next(x["stock"] for x in data["products"] if x["masp"]=="PX-API"),7)
            issue = stock_issues.Issue(request_id=uuid.uuid4(),kind="TANG",reason="Tặng bạn đọc",items=[item])
            code = stock_issues.create(issue,context)["code"]
            for keyword in ("","Bút máy",code):
                rows = stock_issues.history(date(2000,1,1),date(2100,1,1),keyword,context)["items"]
                self.assertTrue(any(row["code"]==code for row in rows))
            self.assertEqual(stock_issues.detail(code,context)["items"][0]["cost"],50000)
            stock_issues.cancel(code,stock_issues.Reason(reason="Nhập nhầm"),context)
            self.assertEqual(stock_issues.detail(code,context)["cancelled_by"],"admin")
            self.assertEqual(db.execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='PX-API'").fetchval(),7)
            db.rollback()

    def test_non_sale_stock_issues(self):
        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP,HIEN_THI_ONLINE)
                VALUES ('PX-A',N'Sách',N'Cuốn',200000,6,0,50000,1);
                INSERT dbo.NHA_CUNG_CAP(MANCC,SDT,TENNCC,DIACHI,MST)
                VALUES ('PX-NCC','123456','PX','A','PX-NCC');
            """)
            key = str(uuid.uuid4())
            issue = """EXEC dbo.sp_TaoPhieuXuat ?,'TRA_NCC',N'Rách bìa','PX-NCC',
                N'[{"product_code":"PX-A","quantity":2}]'"""
            code = c.execute(issue, key).fetchval()
            self.assertEqual(c.execute(issue, key).fetchval(), code)
            def balance():
                return tuple(c.execute("SELECT SLTON,GIANHAP FROM dbo.SAN_PHAM WHERE MASP='PX-A'").fetchone())
            self.assertEqual(balance(), (4,50000))
            self.assertEqual(c.execute("SELECT GIA_TRI FROM dbo.vw_PhieuXuat WHERE MAPXK=?", code).fetchval(),100000)
            self.assertEqual(c.execute("SELECT DA_BAN FROM dbo.vw_NhanShop WHERE MASP='PX-A'").fetchval(),0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM dbo.fn_BienDongSauNhap('20000101',1) WHERE MASP='PX-A'").fetchval(),1)
            c.execute("EXEC dbo.sp_HuyPhieuXuat ?,N'Ghi nhầm phiếu'", code).fetchval()
            self.assertEqual(balance(), (6,50000))
            self.assertEqual(tuple(c.execute("""
                SELECT SUM(SL_NHAP),SUM(SL_XUAT),SUM(GT_XUAT) FROM dbo.vw_BienDongKho WHERE CHUNG_TU=?
            """,code).fetchone()), (2,2,100000))
            with self.assertRaisesRegex(pyodbc.Error, "51810"):
                c.execute("EXEC dbo.sp_HuyPhieuXuat ?,N'Gửi lại'", code)
            db.rollback()

    def test_stock_issue_edits_and_optional_reason(self):
        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                VALUES ('PX-1',N'Sách',N'Cuốn',200000,6,0,50000),('PX-2',N'Bút',N'Cây',5000,2,0,2000);
            """)
            key = str(uuid.uuid4())
            issue = """EXEC dbo.sp_TaoPhieuXuat @KhoaGui=?,@Loai='TANG',@MaNCC=NULL,
                @ChiTiet=N'[{"product_code":"PX-1","quantity":2}]'"""
            code = c.execute(issue, key).fetchval()
            self.assertEqual(c.execute(issue, key).fetchval(), code)
            self.assertIsNone(c.execute("SELECT LY_DO FROM dbo.vw_PhieuXuat WHERE MAPXK=?", code).fetchval())
            def balances():
                return [tuple(r) for r in c.execute(
                    "SELECT SLTON,GIANHAP FROM dbo.SAN_PHAM WHERE MASP IN ('PX-1','PX-2') ORDER BY MASP")]
            self.assertEqual(balances(), [(4,50000),(2,2000)])
            c.execute("""EXEC dbo.sp_SuaPhieuXuat ?,1,'NOI_BO',N' ',NULL,
                N'[{"product_code":"PX-1","quantity":6},{"product_code":"PX-2","quantity":1}]'""", code).fetchval()
            self.assertEqual(balances(), [(0,50000),(1,2000)])
            c.execute("""EXEC dbo.sp_SuaPhieuXuat ?,2,'HUY',NULL,NULL,
                N'[{"product_code":"PX-1","quantity":3}]'""", code).fetchval()
            self.assertEqual(balances(), [(3,50000),(2,2000)])
            self.assertEqual(c.execute("SELECT GIA_TRI FROM dbo.vw_PhieuXuat WHERE MAPXK=?", code).fetchval(),150000)
            c.execute("EXEC dbo.sp_HuyPhieuXuat ?,N'Nhầm phiếu'", code).fetchval()
            self.assertEqual(balances(), [(6,50000),(2,2000)])
            db.rollback()

    def test_stock_issue_edits_guard_history_and_version(self):
        for invalid, error in [
            ("EXEC dbo.sp_HuyPhieuXuat ?,N'Nhầm phiếu',1", "51840"),
            ("EXEC dbo.sp_SuaPhieuXuat ?,2,'KHAC',N'  ',NULL", "51802"),
            ("EXEC dbo.sp_SuaPhieuXuat ?,1,'TANG',NULL,NULL", "51840"),
            ("""EXEC dbo.sp_SuaPhieuXuat ?,2,'TANG',NULL,NULL,
                N'[{"product_code":"PX-NEW","quantity":9}]'""", "51807"),
            ("""EXEC dbo.sp_SuaPhieuXuat ?,2,'TANG',NULL,NULL,
                N'[{"product_code":"PX-NEW","quantity":1}]'""", "51841"),
        ]:
            with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
                c = db.cursor()
                c.execute("""
                    INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                    VALUES ('PX-OLD',N'Sách',N'Cuốn',200000,6,0,50000),('PX-NEW',N'Bút',N'Cây',5000,2,0,2000);
                """)
                create = """EXEC dbo.sp_TaoPhieuXuat ?,'HUY',NULL,NULL,
                    N'[{"product_code":"PX-OLD","quantity":1}]'"""
                code = c.execute(create, str(uuid.uuid4())).fetchval()
                self.assertEqual(c.execute("EXEC dbo.sp_ChiTietPhieuXuat ?", code).fetchone()[-1], 0)
                c.execute(create, str(uuid.uuid4())).fetchval()
                self.assertEqual(c.execute("EXEC dbo.sp_ChiTietPhieuXuat ?", code).fetchone()[-1], 1)
                c.execute("EXEC dbo.sp_SuaPhieuXuat ?,1,'KHAC',N'Mẫu trưng bày',NULL", code).fetchval()
                self.assertEqual(c.execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='PX-OLD'").fetchval(),4)
                with self.assertRaisesRegex(pyodbc.Error, error):
                    c.execute(invalid, code)
                db.rollback()

    def test_stock_issue_same_datetime_tick_blocks_detail_edits(self):
        # SQL Server stores .003 as .0033333 in DATETIME, but the stock view uses DATETIME2(3).
        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                VALUES ('PX-TICK',N'Sách',N'Cuốn',200000,6,0,50000);
            """)
            create = """EXEC dbo.sp_TaoPhieuXuat ?,'TANG',NULL,NULL,
                N'[{"product_code":"PX-TICK","quantity":1}]'"""
            first = c.execute(create, str(uuid.uuid4())).fetchval()
            second = c.execute(create, str(uuid.uuid4())).fetchval()
            c.execute("""UPDATE dbo.PHIEU_XUAT SET NGAYXUAT='2026-01-01T08:00:00.003'
                         WHERE MAPXK IN (?,?)""", first, second)
            self.assertEqual(c.execute("EXEC dbo.sp_ChiTietPhieuXuat ?", first).fetchone()[-1], 1)
            with self.assertRaisesRegex(pyodbc.Error, "51841"):
                c.execute("""EXEC dbo.sp_SuaPhieuXuat ?,1,'TANG',NULL,NULL,
                    N'[{"product_code":"PX-TICK","quantity":2}]'""", first)
            db.rollback()

    def test_stock_issue_checks_stock_and_history_of_new_product(self):
        # The original line is untouched. Only the item being added has a later
        # movement or a reservation, neither visible when the old issue opens.
        for reserved, error in [(True, "51807"), (False, "51841")]:
            with self.subTest(reserved=reserved), connect(
                "CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False
            ) as db:
                c = db.cursor()
                c.execute("""
                    INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                    VALUES ('PX-FIRST',N'Sách',N'Cuốn',200000,6,0,50000),
                           ('PX-ADD',N'Bút',N'Cây',20000,3,0,5000);
                """)
                create = """EXEC dbo.sp_TaoPhieuXuat ?,'TANG',NULL,NULL,
                    N'[{"product_code":"PX-FIRST","quantity":1}]'"""
                code = c.execute(create, str(uuid.uuid4())).fetchval()
                if reserved:
                    c.execute("""EXEC dbo.sp_TaoHoaDon @MANV='admin',@TIENKHACHDUA=40000,@PhuongThuc='VNPAY',
                        @ChiTietJson=N'[{"product_code":"PX-ADD","quantity":2,"price":20000,"vat":0}]'""").fetchone()
                else:
                    c.execute(create.replace("PX-FIRST", "PX-ADD"), str(uuid.uuid4())).fetchval()
                self.assertEqual(c.execute("EXEC dbo.sp_ChiTietPhieuXuat ?", code).fetchone()[-1], 0)
                with self.assertRaisesRegex(pyodbc.Error, error):
                    c.execute("""EXEC dbo.sp_SuaPhieuXuat ?,1,'TANG',NULL,NULL,
                        N'[{"product_code":"PX-FIRST","quantity":1},{"product_code":"PX-ADD","quantity":2}]'""", code)
                db.rollback()

    def test_stock_issue_cannot_take_reserved_items(self):
        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                SET NOCOUNT ON;
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                VALUES ('PX-RES',N'Bút',N'Cây',20000,2,0,5000);
                EXEC dbo.sp_TaoHoaDon @MANV='admin',@TIENKHACHDUA=20000,@PhuongThuc='VNPAY',
                    @ChiTietJson=N'[{"product_code":"PX-RES","quantity":1,"price":20000,"vat":0}]';
            """).fetchone()
            with self.assertRaisesRegex(pyodbc.Error, "51807"):
                c.execute("""EXEC dbo.sp_TaoPhieuXuat ?,'HUY',N'Bút hỏng',NULL,
                    N'[{"product_code":"PX-RES","quantity":2}]'""", str(uuid.uuid4()))
            db.rollback()

    def test_login_merges_guest_cart_with_service_role_and_clamps_quantities(self):
        from contextlib import closing
        from backend.routes.storefront import _merge_guest_cart

        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            c = db.cursor()
            c.execute("""
                SET NOCOUNT ON;
                INSERT dbo.KHACH_HANG(MAKH,HOTEN,EMAIL,TAO_TAI_QUAY)
                VALUES ('CART-LAB',N'Lab','cart@lab.test',1);
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT)
                SELECT code, code, N'Cuốn', 1000, 0
                FROM (VALUES ('Cart1'), ('Cart2'), ('Cart3'), ('Cart4')) T(code);
                DECLARE @guest BIGINT, @account BIGINT;
                INSERT dbo.GIO_HANG(SESSION_KEY) VALUES(REPLICATE('a',64));
                SET @guest=SCOPE_IDENTITY();
                INSERT dbo.GIO_HANG(MAKH) VALUES ('CART-LAB');
                SET @account=SCOPE_IDENTITY();
                INSERT dbo.CHI_TIET_GIO_HANG(MAGH,MASP,SOLUONG) VALUES
                    (@guest,'Cart1',60), (@guest,'Cart2',75), (@guest,'Cart3',2147483647),
                    (@account,'Cart1',35), (@account,'Cart3',1), (@account,'Cart4',8);
                EXECUTE AS USER='bookhub_online_api';
            """)
            for _ in range(2):
                _merge_guest_cart(c, "a" * 64, "CART-LAB")
            items = c.execute("""
                SELECT C.MASP, C.SOLUONG FROM dbo.CHI_TIET_GIO_HANG C
                JOIN dbo.GIO_HANG G ON G.MAGH=C.MAGH
                WHERE G.MAKH='CART-LAB' AND G.TRANGTHAI='DANG_HOAT_DONG'
            """).fetchall()
            self.assertEqual(dict(items), {"Cart1": 95, "Cart2": 75, "Cart3": 2147483647, "Cart4": 8})
            c.execute("REVERT;")
            db.rollback()

    def test_order_cursor_handles_insertions_and_equal_timestamps_in_both_directions(self):
        from contextlib import closing
        from types import SimpleNamespace
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from backend.routes.online_orders import router

        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            app = FastAPI()
            app.include_router(router)
            context = AuthenticatedContext("fixture", {}, SimpleNamespace(get_connection=lambda: db),
                                           {"user": {"username": "admin"}, "permissions": ["online_orders"]})
            app.dependency_overrides[get_authenticated_context] = lambda: context
            db.execute("EXEC dbo.sp_LuuDiaGioi 'staging', 9671, 9672, N'Tỉnh', N'Phường'")
            insert = """
                INSERT dbo.DON_HANG_ONLINE(MADH,SESSION_KEY,NGAYDAT,NGAYCAPNHAT,TRANGTHAI,
                    TRANGTHAI_THANH_TOAN,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT ?,REPLICATE('Z',64),?,?,'DA_GIAO','COD_CHO_THU',N'Thử','0',9672,N'Thử';
            """
            moment = datetime(2026, 12, 31, 23, 59, 59, 123000)
            for code in ("CUR-A", "CUR-B", "CUR-C", "CUR-D", "CUR-E", "SKIP"):
                db.execute(insert, code, moment, moment)
            db.execute("EXECUTE AS USER='admin'")
            with TestClient(app) as client:
                path = "/api/v1/online-orders"
                for params in ({"after_code": "A"}, {"after_time": moment.isoformat()},
                               {"after_code": "A", "after_time": moment.isoformat(), "offset": 1}):
                    self.assertEqual(client.get(path, params=params).status_code, 422)
                for queue, expected in [(False, "EDCBA"), (True, "ABCDE")]:
                    params = {"keyword": "CUR-", "limit": 2}
                    if queue:
                        params["queue"] = "cod"
                    batch = client.get(path, params=params).raise_for_status().json()
                    self.assertEqual(batch["total"], 5)
                    orders = batch["items"]
                    db.execute("REVERT")
                    db.execute(insert, "CUR-NEW", moment + timedelta(seconds=1), moment - timedelta(seconds=1))
                    db.execute("EXECUTE AS USER='admin'")
                    for more in (True, False):
                        last = orders[-1]
                        params.update(after_time=last["waiting_since" if queue else "created_at"],
                                      after_code=last["order_code"])
                        batch = client.get(path, params=params).raise_for_status().json()
                        self.assertIsNone(batch["total"])
                        self.assertEqual(batch["has_more"], more)
                        orders.extend(batch["items"])
                    self.assertEqual([r["order_code"] for r in orders], ["CUR-" + k for k in expected])
                    db.execute("REVERT; DELETE dbo.DON_HANG_ONLINE WHERE MADH='CUR-NEW'; EXECUTE AS USER='admin'")
            db.execute("REVERT")
            db.rollback()

    def test_sales_pages_over_odbc_after_full_ledger_read(self):
        from contextlib import closing
        from core.bao_cao.repository import BaoCaoRepository
        from backend.routes.reports import REPORTS, _payload

        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            db.execute("""
                SET NOCOUNT ON;
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIANHAP,GIABAN,SLTON,VAT)
                VALUES ('PG10K', N'Sách', N'Cuốn', 100.25, 200, 10000, 0);
                SELECT TOP (10000) ROW_NUMBER() OVER (ORDER BY A.object_id, B.object_id) AS N
                INTO #PG10K FROM sys.all_objects A CROSS JOIN sys.all_objects B;
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV)
                SELECT CONCAT('PG10K',N), DATEADD(SECOND,N,'20401231'), 200, 1, 'admin' FROM #PG10K;
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
                SELECT CONCAT('PG10K',N),'PG10K',200,1,0,100.25 FROM #PG10K;
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV)
                VALUES ('PG10KC','20401231',0,0,'admin');
                SET NOCOUNT OFF;
                EXECUTE AS USER='admin';
            """)
            self.assertEqual(db.execute("SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='PG10K'").fetchval(), 0)
            args = ("2040-12-31", "2040-12-31")
            full = list(BaoCaoRepository(db, stream=True).daily_sales_report(*args))
            self.assertEqual(len(full), 10001)
            for page in (1, 99, 1000000):
                rows = BaoCaoRepository(db, stream=True, page=(page, 30)).daily_sales_report(*args)
                self.assertEqual((rows.count, rows.included), (10001, 10000))
                self.assertEqual(rows.sums, (10000, 2000000, 0, 2000000, 0, 2000000, 2000000, 0))
                self.assertEqual(
                    _payload("sales_detail", REPORTS["sales_detail"], rows, "day", page, 30),
                    _payload("sales_detail", REPORTS["sales_detail"], full, "day", page, 30),
                )
            # A delivered legacy order without detail rows has NULL SL. SQL
            # must still return both result sets and count the document once.
            db.execute("""
                REVERT;
                SET NOCOUNT ON;
                EXEC dbo.sp_LuuDiaGioi 'staging',9681,9682,N'Tỉnh',N'Phường';
                INSERT dbo.DON_HANG_ONLINE(MADH,SESSION_KEY,TRANGTHAI,TRANGTHAI_THANH_TOAN,
                    TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT CONCAT('PGSHOP',N),REPLICATE('S',64),'DA_GIAO',
                       IIF(N<=50,'COD_DA_THU','COD_CHO_THU'),N'Thử','0',9682,N'Thử'
                FROM #PG10K WHERE N<=100;
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE(MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,
                    DONGIA,VAT,SOLUONG,TIEN_GIAM)
                SELECT CONCAT('PGSHOP',N),'PG10K',N'Sách',200,5,1,20 FROM #PG10K WHERE N<100;
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAY_GIAO_THANH_CONG)
                SELECT CONCAT('PGSHOP',N),'Test','GIAO_THANH_CONG','2040-12-31T23:59:59'
                FROM #PG10K WHERE N<=100;
                SET NOCOUNT OFF;
                EXECUTE AS USER='admin';
            """)
            full = list(BaoCaoRepository(db, stream=True).daily_sales_report(*args))
            self.assertEqual(len(full), 10101)
            self.assertEqual(sum(row[2] is None for row in full), 1)
            for page in (1, 4, 1000000):
                rows = BaoCaoRepository(db, stream=True, page=(page, 30)).daily_sales_report(*args)
                self.assertEqual((rows.count, rows.included), (10101, 10100))
                self.assertEqual(rows.sums, (10099, 2019800, 1980, 2017820, 0, 2017820, 2000000, 0))
                self.assertEqual(
                    _payload("sales_detail", REPORTS["sales_detail"], rows, "day", page, 30),
                    _payload("sales_detail", REPORTS["sales_detail"], full, "day", page, 30),
                )
            db.execute("REVERT;")
            db.rollback()

    def test_report_page_matches_full_totals_under_sql_login(self):
        from contextlib import closing
        from backend.routes.reports import REPORTS, _payload
        from core.bao_cao.repository import BaoCaoRepository

        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            # The cancelled receipt stays visible but must not contribute to sums.
            db.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIANHAP,GIABAN,SLTON,VAT)
                SELECT CONCAT('PGTEST',N), N'Sách trùng', N'Cuốn', 100.25, 200, 5, 0
                FROM (VALUES(1),(2),(3)) T(N);
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MANV)
                VALUES ('PGTEST1','20261231',200,1,'admin'),('PGTEST2','20261231',0,0,'admin');
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
                VALUES ('PGTEST1','PGTEST1',200,1,0,100.25);
                EXECUTE AS USER='admin';
            """)
            for key, method, args in [
                ("current_inventory", "current_inventory_report", (5, "all", "PGTEST")),
                ("stock_movement", "stock_movement_report", ("20261231", "20261231", "PGTEST")),
                ("sales_detail", "daily_sales_report", ("20261231", "20261231", None, "PGTEST")),
            ]:
                full = getattr(BaoCaoRepository(db), method)(*args)
                self.assertEqual(len(full), 2 if key == "sales_detail" else 3)
                for page in (1, 2, 10**24):
                    result = getattr(BaoCaoRepository(db, page=(page, 1)), method)(*args)
                    self.assertEqual(len(result.rows), 1)
                    self.assertEqual(_payload(key, REPORTS[key], result, "day", page, 1),
                                     _payload(key, REPORTS[key], full, "day", page, 1))
                empty = getattr(BaoCaoRepository(db, page=(5, 1)), method)(*args[:-1], "PGTESTNOMATCH")
                self.assertEqual(_payload(key, REPORTS[key], empty, "day", 5, 1),
                                 _payload(key, REPORTS[key], [], "day", 5, 1))
            db.execute("REVERT;")
            db.rollback()

    def test_inventory_first_page_totals_include_hidden_rows(self):
        from contextlib import closing
        from decimal import Decimal
        from core.bao_cao.repository import BaoCaoRepository

        with closing(connect("CSDLQLNHASACH", autocommit=False)) as db:
            db.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIANHAP,GIABAN,SLTON,VAT)
                SELECT CONCAT('IO44-',N), N'Sách trùng', N'Cuốn', 100.25, 200, N, 0
                FROM (VALUES(0),(1),(2),(3),(4),(5),(6)) T(N);
                EXECUTE AS USER='admin';
            """)
            for status, keyword, count, stock in [
                ("all", "IO44-", 7, 21), ("low", "IO44-", 5, 15),
                ("out", "IO44-", 1, 0), ("all", "IO44-missing", 0, 0),
            ]:
                args = (5, status, keyword)
                full = BaoCaoRepository(db).current_inventory_report(*args)
                for size in (1, 3, 7, 100):
                    with self.subTest(status=status, count=count, size=size):
                        page = BaoCaoRepository(db, page=(1, size)).current_inventory_report(*args)
                        self.assertEqual((page.count, page.included), (count, count))
                        self.assertEqual(page.sums, (stock, stock * Decimal("100.25"), 0, stock))
                        self.assertEqual(page.rows, full[:size])
            db.execute("REVERT;")
            db.rollback()

    def test_report_update_can_be_reapplied_to_an_installed_database(self):
        from contextlib import closing
        from scripts.export_report_update import build_update

        with closing(connect("CSDLQLNHASACH")) as db:
            before = db.execute("SELECT COUNT(*) FROM dbo.SAN_PHAM").fetchval()
            execute_batches(db, build_update(), "report and counter update")
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dbo.SAN_PHAM").fetchval(), before)

    def test_counter_phone_prefix_is_limited_to_active_members(self):
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                CREATE USER ci_phone_lookup WITHOUT LOGIN;
                ALTER ROLE rl_ThuNgan ADD MEMBER ci_phone_lookup;
                INSERT dbo.KHACH_HANG(MAKH,HOTEN,EMAIL,SDT,TAO_TAI_QUAY,TRANGTHAI)
                SELECT CONCAT('PHONE-',N),N'An',CONCAT('p',N,'@phone.test'),
                       CASE WHEN N=2 THEN '+84991200001' ELSE CONCAT('099120000',N) END,1,
                       CASE WHEN N=0 THEN 'TAM_KHOA' ELSE 'HOAT_DONG' END
                FROM (VALUES (0),(1),(2),(3),(4),(5),(6),(7)) V(N);
                EXECUTE AS USER='ci_phone_lookup';
            """)
            rows = c.execute("EXEC dbo.sp_GoiYSoDienThoaiTaiQuay '09912'").fetchall()
            self.assertEqual([tuple(row) for row in rows], [(f"099120000{i}", "An" if i != 1 else "Trùng số · tra bằng email") for i in (1,3,4,5,6)])
            c.execute("REVERT;")
            db.rollback()

    def test_counter_member_requires_email_only_on_creation(self):
        for email in (None, " ", "invalid@domain"):
            with self.assertRaisesRegex(pyodbc.Error, "51832"):
                self.database.execute("EXEC dbo.sp_HoiVienTaiQuay ?, '0915555555', N'An'", email)
        with self.assertRaisesRegex(pyodbc.Error, "51832"):
            self.database.execute("""INSERT dbo.KHACH_HANG(MAKH,HOTEN,SDT,TAO_TAI_QUAY)
                                     VALUES ('NO-EMAIL',N'An','0915555555',1)""")
        self.assertIsNone(self.database.execute("EXEC dbo.sp_HoiVienTaiQuay NULL,'0915555555'").fetchone())
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            code = db.execute("EXEC dbo.sp_HoiVienTaiQuay ' An@counter.test ',NULL,N'An'").fetchval()
            self.assertEqual(db.execute("EXEC dbo.sp_HoiVienTaiQuay 'an@counter.test'").fetchval(), code)
            self.assertIsNone(db.execute("SELECT SDT FROM dbo.KHACH_HANG WHERE MAKH=?", code).fetchval())
            db.rollback()

    def test_counter_member_credit_refunds_verification_and_vnpay(self):
        with connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                VALUES ('MEM-SP',N'Sách',N'Cuốn',200000,30,0,50000);
            """)
            member = c.execute("EXEC dbo.sp_HoiVienTaiQuay 'quay@example.test','0912456123',N'An'").fetchone()
            self.assertEqual(tuple(member[2:]), (1,0,0))
            code = member[0]
            def lookup(phone="0912456123"):
                return tuple(c.execute("EXEC dbo.sp_HoiVienTaiQuay NULL,?",phone).fetchone())
            def sell(method='TIEN_MAT'):
                return c.execute("""EXEC dbo.sp_TaoHoaDon @MANV='admin', @MAKH=?, @PhuongThuc=?, @TIENKHACHDUA=400000,
                    @ChiTietJson=N'[{"product_code":"MEM-SP","quantity":2,"price":200000,"vat":0}]'""",code,method).fetchval()
            first = sell()
            self.assertEqual(lookup()[3:], (1,400000))
            c.execute("""EXEC dbo.sp_TaoPhieuDoiTra ?,N'Trả sách','admin',
                N'[{"product_code":"MEM-SP","quantity":1,"condition":1,"action":0}]'""", first).fetchone()
            self.assertEqual(lookup()[3:], (1,200000))
            cancel = sell()
            c.execute("EXEC dbo.sp_HuyHoaDon ?,'admin'", cancel).fetchone()
            self.assertEqual(lookup()[3:], (1,200000))
            ref = sell("VNPAY")
            self.assertEqual(lookup()[3:], (1,200000))
            for _ in range(2):
                c.execute("EXEC dbo.sp_IpnVnpayQuay ?,400000,1,'918273640'", ref).fetchone()
                self.assertEqual(lookup()[3:], (2,600000))
            request = "EXEC dbo.sp_DangKyKhachHang 'QUAY@example.test',?,N'An Shop','0900000088','fixture'"
            self.assertEqual(c.execute(request, "e"*64).fetchval(), "created")
            self.assertEqual(lookup(), (code,'An',1,2,600000))
            self.assertIsNone(c.execute("SELECT MATKHAU_HASH FROM dbo.KHACH_HANG WHERE MAKH=?",code).fetchval())
            self.assertEqual(c.execute("EXEC dbo.sp_DangKyKhachHang 'quay@example.test',?", "d"*64).fetchval(), "resent")
            self.assertFalse(c.execute("SELECT COUNT(*) FROM dbo.BOOKHUB_CUSTOMER_AUTH_TOKEN WHERE TOKEN_HASH=?","e"*64).fetchval())
            c.execute("EXEC dbo.sp_XacThucEmailKhachHang ?", "d"*64)
            self.assertIsNone(c.execute("EXEC dbo.sp_HoiVienTaiQuay NULL,'0912456123'").fetchone())
            self.assertEqual(lookup("0900000088"), (code,'An Shop',1,2,600000))
            self.assertEqual(c.execute(request, "f"*64).fetchval(), "exists")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM dbo.KHACH_HANG WHERE EMAIL='quay@example.test'").fetchval(),1)
            self.assertEqual(tuple(c.execute("SELECT TAO_TAI_QUAY,MATKHAU_HASH,SDT FROM dbo.KHACH_HANG WHERE MAKH=?",code).fetchone()),
                             (True,'fixture','0900000088'))
            self.assertEqual(c.execute("SELECT DIEM FROM dbo.vw_HoiVien WHERE MAKH=?",code).fetchval(),60)
            db.rollback()

    def test_counter_credit_at_the_recorded_instant(self):
        # Freeze the clock in a transactional copy of the installed view. At .0084s,
        # DATETIME rounds to .010s, while a detour through DATETIME2(3) gives .007s.
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            definition = db.execute("SELECT OBJECT_DEFINITION(OBJECT_ID('dbo.vw_HoiVien'))").fetchval()
            moment = "CONVERT(datetime2(7),'2027-01-01T00:00:00.0084000')"
            db.execute(definition.replace("dbo.vw_HoiVien", "dbo.ci_HoiVien")
                       .replace("DATEADD(HOUR, 7, SYSUTCDATETIME())", moment))
            db.execute("""
                INSERT dbo.KHACH_HANG(MAKH,HOTEN,EMAIL,TAO_TAI_QUAY)
                    VALUES ('CI-TIME',N'An','clock@example.test',1);
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,VAT,SLTON,GIANHAP)
                    VALUES ('CI-TIME',N'Bút',N'Cây',100000,0,10,10000);
                DECLARE @Now datetime2(7)='2027-01-01T00:00:00.0084000';
                INSERT dbo.HOA_DON(MAHD,NGAYLAP,TIENKHACHDUA,TRANGTHAI,MAKH) VALUES
                    ('CI-OLD',DATEADD(SECOND,-1,@Now),100000,1,'CI-TIME'),
                    ('CI-NOW',@Now,200000,1,'CI-TIME'),
                    ('CI-NEXT',DATEADD(MILLISECOND,5,@Now),300000,1,'CI-TIME');
                INSERT dbo.CHI_TIET_HOA_DON(MAHD,MASP,DONGIA,SOLUONG,VAT,GIAVON)
                    SELECT MAHD,'CI-TIME',TIENKHACHDUA,1,0,10000 FROM dbo.HOA_DON WHERE MAKH='CI-TIME';
            """)
            row = db.execute("SELECT NAM,SO_DON,CHI_TIEU FROM dbo.ci_HoiVien WHERE MAKH='CI-TIME'").fetchone()
            self.assertEqual(tuple(row), (2027, 1, 200000))
            db.rollback()

    def test_annual_membership_boundaries_and_disjoint_voucher_tiers(self):
        from backend.shop_vouchers import public_vouchers, apply_voucher
        from fastapi import HTTPException
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                EXEC dbo.sp_LuuDiaGioi 'staging',9391,9392,N'Tỉnh',N'Phường';
                INSERT dbo.KHACH_HANG(MAKH,HOTEN,EMAIL,MATKHAU_HASH)
                    VALUES ('LV-Y',N'An','annual@example.test','fixture');
                INSERT dbo.CHUONG_TRINH_KM(MAKM,TENKM,TYLEGIAM,NGAYBD,NGAYKT,PHAM_VI,CONG_KHAI,HANG_AP_DUNG)
                    VALUES ('LV13',N'Đồng và Vàng',10,DATEADD(HOUR,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),DATEADD(HOUR,1,DATEADD(HOUR, 7, SYSUTCDATETIME())),'shop',1,5);
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP,HIEN_THI_ONLINE)
                    VALUES ('LV-SP',N'Sách',N'Cuốn',200000,100,0,100000,1);
                DECLARE @Start datetime2=CONVERT(datetime2,DATEFROMPARTS(YEAR(DATEADD(HOUR, 7, SYSUTCDATETIME())),1,1));
                INSERT dbo.DON_HANG_ONLINE
                    (MADH,MAKH,TRANGTHAI,TRANGTHAI_THANH_TOAN,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT CONCAT('LV-Y',N),'LV-Y','DA_GIAO',IIF(N<=5,'COD_DA_THU','COD_CHO_THU'),N'An','0',9392,N'Test'
                FROM (VALUES(0),(1),(2),(3),(4),(5),(6),(7),(8),(9),(10),(11),(12),(13),(14),(15)) O(N);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE(MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
                SELECT MADH,'LV-SP',N'Sách',200000,0,1 FROM dbo.DON_HANG_ONLINE WHERE MAKH='LV-Y';
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAY_GIAO_THANH_CONG)
                SELECT MADH,'Test','GIAO_THANH_CONG',IIF(MADH='LV-Y0',DATEADD(SECOND,-1,@Start),@Start)
                FROM dbo.DON_HANG_ONLINE WHERE MAKH='LV-Y';
            """)
            def progress():
                return tuple(c.execute("SELECT HANG,SO_DON,CHI_TIEU,MOC_DON,MOC_TIEN FROM dbo.vw_HoiVien WHERE MAKH='LV-Y'").fetchone())

            def codes(customer):
                return [o["code"] for o in public_vouchers(c, {}, customer, member_only=True)]

            self.assertEqual(progress(), (2,5,1000000,15,3000000))
            self.assertNotIn("LV13", codes(None))
            self.assertNotIn("LV13", codes("LV-Y"))
            with self.assertRaises(HTTPException):
                apply_voucher(c, "LV13", {"LV-SP": (Decimal(200000),1)}, "LV-Y")
            c.execute("UPDATE dbo.CHI_TIET_DON_HANG_ONLINE SET TIEN_GIAM=1 WHERE MADH='LV-Y1'")
            self.assertEqual(progress(), (1,5,999999,5,1000000))
            self.assertIn("LV13", codes("LV-Y"))
            c.execute("UPDATE dbo.CHI_TIET_DON_HANG_ONLINE SET TIEN_GIAM=0 WHERE MADH='LV-Y1'")
            c.execute("UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI_THANH_TOAN='COD_DA_THU' WHERE MAKH='LV-Y'")
            self.assertEqual(progress(), (3,15,3000000,75,15000000))
            self.assertIn("LV13", codes("LV-Y"))
            self.assertEqual(apply_voucher(c, "LV13", {"LV-SP": (Decimal(200000),1)}, "LV-Y").total, 20000)
            c.execute("""
                INSERT dbo.DON_HANG_ONLINE
                    (MADH,MAKH,TRANGTHAI,TRANGTHAI_THANH_TOAN,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT CONCAT('LV-D',N,K),'LV-Y','DA_GIAO','COD_DA_THU',N'An','0',9392,N'Test'
                FROM (VALUES(1),(2),(3),(4),(5),(6)) A(N) CROSS JOIN
                     (VALUES(0),(1),(2),(3),(4),(5),(6),(7),(8),(9)) B(K);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE(MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
                SELECT MADH,'LV-SP',N'Sách',200000,0,1 FROM dbo.DON_HANG_ONLINE WHERE MADH LIKE 'LV-D%';
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAY_GIAO_THANH_CONG)
                SELECT MADH,'Test','GIAO_THANH_CONG',DATEADD(HOUR, 7, SYSUTCDATETIME()) FROM dbo.DON_HANG_ONLINE WHERE MADH LIKE 'LV-D%';
            """)
            self.assertEqual(progress(), (4,75,15000000,None,None))
            # Sufficient spend alone cannot compensate for a delivery still in the future.
            c.execute("UPDATE dbo.VAN_DON SET NGAY_GIAO_THANH_CONG=DATEADD(HOUR,1,DATEADD(HOUR, 7, SYSUTCDATETIME())) WHERE MADH='LV-D10'")
            c.execute("UPDATE dbo.CHI_TIET_DON_HANG_ONLINE SET SOLUONG=2 WHERE MADH='LV-D11'")
            self.assertEqual(progress(), (3,74,15000000,75,15000000))
            c.execute("UPDATE dbo.CHI_TIET_DON_HANG_ONLINE SET SOLUONG=1 WHERE MADH='LV-D11'")
            c.execute("UPDATE dbo.VAN_DON SET NGAY_GIAO_THANH_CONG=DATEADD(HOUR, 7, SYSUTCDATETIME()) WHERE MADH='LV-D10'")
            self.assertEqual(progress(), (4,75,15000000,None,None))
            self.assertNotIn("LV13", codes("LV-Y"))
            c.execute("UPDATE dbo.CHUONG_TRINH_KM SET HANG_AP_DUNG=8 WHERE MAKM='LV13'")
            self.assertIn("LV13", codes("LV-Y"))
            self.assertEqual(c.execute("EXEC dbo.sp_BaoCaoHoiVien 4, 'LV-Y'").fetchone()[2], "Kim cương")
            db.rollback()

    def test_membership_and_flash_reports_exclude_returned_orders(self):
        from backend.storefront_catalog import list_products

        def sold(cursor):
            result = list_products(cursor, keyword="MEM-SP", genre=None, product_type=None,
                                   sort="ending", offset=0, limit=12, flash_only=True, in_stock=True)
            return result["items"][0]["flash_sold"]

        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                EXEC dbo.sp_LuuDiaGioi 'staging',9301,9302,N'Tỉnh',N'Phường';
                INSERT dbo.KHACH_HANG(MAKH,HOTEN,EMAIL,MATKHAU_HASH)
                    VALUES ('MEM01',N'An','member@example.test','fixture');
                INSERT dbo.CHUONG_TRINH_KM(MAKM,TENKM,TYLEGIAM,NGAYBD,NGAYKT,PHAM_VI)
                    VALUES ('MEM20','Flash',20,DATEADD(HOUR,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),DATEADD(HOUR,1,DATEADD(HOUR, 7, SYSUTCDATETIME())),'flash');
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP,MAKM,HIEN_THI_ONLINE)
                    VALUES ('MEM-SP',N'Sách',N'Cuốn',750000,10,0,300000,'MEM20',1);
                INSERT dbo.DON_HANG_ONLINE
                    (MADH,MAKH,TRANGTHAI,TRANGTHAI_THANH_TOAN,PHI_VAN_CHUYEN,
                     TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,MAPX,DIA_CHI_GIAO_HANG)
                SELECT ID,'MEM01','DA_GIAO',PAY,30000,N'An','0',9302,N'Test'
                FROM (VALUES ('MEM-A','COD_DA_THU'),('MEM-B','COD_CHO_THU')) O(ID,PAY);
                INSERT dbo.CHI_TIET_DON_HANG_ONLINE
                    (MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG,TIEN_GIAM,MAKM_SP,GIA_GOC)
                SELECT MADH,'MEM-SP',N'Sách',600000,0,2,200000,'MEM20',750000
                    FROM dbo.DON_HANG_ONLINE WHERE MAKH='MEM01';
                INSERT dbo.VAN_DON(MADH,DON_VI_VAN_CHUYEN,TRANGTHAI,NGAYTAO,NGAY_GIAO_THANH_CONG)
                    VALUES ('MEM-A','Test','GIAO_THANH_CONG','20261129','2026-12-02T00:00:00');
            """)
            sales = "EXEC dbo.sp_BaoCaoFlashSale '20261202','20261202','MEM20'"
            self.assertEqual(c.execute(sales).fetchone()[3:], (2,1500000,300000,200000,1000000,"Flash Sale"))
            c.execute("UPDATE dbo.VAN_DON SET NGAY_GIAO_THANH_CONG=DATEADD(HOUR, 7, SYSUTCDATETIME()) WHERE MADH='MEM-A'")
            row = c.execute("EXEC dbo.sp_BaoCaoHoiVien 1,'MEM01'").fetchone()
            self.assertEqual(row[2:7], ("Đồng",1,1000000,4,0))
            self.assertEqual(sold(c), 2)  # MEM-B chưa thu tiền
            c.execute("UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI='DA_HUY',TRANGTHAI_THANH_TOAN='COD_DA_THU' WHERE MADH='MEM-B'")
            self.assertEqual(sold(c), 2)
            c.execute("INSERT dbo.BIEN_BAN_TRA_ONLINE(MADH,MANV) VALUES ('MEM-A','admin')")
            self.assertEqual(sold(c), 0)
            self.assertIsNone(c.execute(sales).fetchone())
            row = c.execute("EXEC dbo.sp_BaoCaoHoiVien 1,'MEM01'").fetchone()
            self.assertEqual(row[2:7], ("Đồng",0,0,5,1000000))
            db.rollback()

    def test_aging_uses_remaining_receipts_and_excludes_invalid_history(self):
        with connect("CSDLQLNHASACH", autocommit=False) as db:
            c = db.cursor()
            c.execute("""
                INSERT dbo.SAN_PHAM(MASP,TENSP,DVT,GIABAN,SLTON,VAT,GIANHAP)
                    VALUES ('FIFO',N'Sách',N'Cuốn',100000,20,5,30000);
                INSERT dbo.NHA_CUNG_CAP(MANCC,SDT,TENNCC,DIACHI,MST) VALUES ('FIFO','12345','A','B','FIFO');
                INSERT dbo.PHIEU_NHAP(MAPN,NGAYNHAP,LOAIPHIEUNHAP,MANCC,TRANGTHAI) VALUES
                    ('FIFO1',DATEADD(YEAR,-3,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập','FIFO',1),
                    ('FIFO2',DATEADD(MONTH,-15,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập','FIFO',1),
                    ('FIFO3',DATEADD(DAY,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập','FIFO',1),
                    ('FIFO4',DATEADD(DAY,-1,DATEADD(HOUR, 7, SYSUTCDATETIME())),N'Nhập','FIFO',0);
                INSERT dbo.CHI_TIET_PHIEU_NHAP(MAPN,MASP,DONGIA,SOLUONG,VAT) VALUES
                    ('FIFO1','FIFO',30000,14,5),('FIFO2','FIFO',30000,6,5),
                    ('FIFO3','FIFO',30000,5,5),('FIFO4','FIFO',30000,8,5);
            """)
            for years, qty in ((1,15), (2,9)):
                row = c.execute("EXEC dbo.sp_BaoCaoTuoiTon ?, 'FIFO'", years).fetchone()
                self.assertEqual(row[4:9], (6,9,0,qty,qty*30000))
            c.execute("UPDATE dbo.SAN_PHAM SET SLTON=26 WHERE MASP='FIFO'")
            self.assertEqual(c.execute("SELECT CHUA_RO FROM dbo.vw_TuoiTonKho WHERE MASP='FIFO'").fetchval(),1)
            db.rollback()

    def test_voucher_catalog_account_limits_bundle_free_shipping_and_rename(self):
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from backend import reservations
        from backend.online_security import StoreSessionStore
        from backend.routes.storefront import router
        from backend.shop_vouchers import apply_voucher
        from core.khuyen_mai.repository import KhuyenMaiRepository
        from core.khuyen_mai.service import KhuyenMaiService
        from tests.test_ghn import FakeGhn, ghn_settings

        cursor = self.database.cursor()
        cursor.execute("""
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT,HIEN_THI_ONLINE)
            VALUES ('VOL1',N'Tập 1',N'Cuốn',100000,40000,10,0,1),('VOL2',N'Tập 2',N'Cuốn',50000,20000,10,0,1);
        """)
        admin = connect("CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False)
        self.addCleanup(admin.close)
        repo = KhuyenMaiRepository(admin)
        service = KhuyenMaiService(repo)
        base = dict(name="Tủ sách", start_at=datetime(2020, 1, 1), end_at=datetime(2099, 1, 1), is_public=True)
        rules = [dict(product_code="VOL1",kind="percent",value=10),dict(product_code="VOL2",kind="amount",value=2000)]
        bundle = dict(base, voucher_code="SET01", scope="items", discount_rate=0, require_bundle=True,
                      minimum_quantity=2, items=rules)
        code = service.create_promotion(bundle, can_manage=True)
        service.update_promotion(code, dict(bundle, voucher_code="SET02", name="Hai tập"), can_manage=True)
        self.assertEqual(len(repo.voucher_items("SET02")), 2)
        self.assertIsNone(repo.get_promotion("SET01"))
        pickup = dict(base, scope="pos", voucher_code="POS-"+"A"*28, discount_rate=10, is_public=False)
        self.assertEqual(service.create_promotion(pickup, can_manage=True), pickup["voucher_code"])
        with self.assertRaisesRegex(pyodbc.Error, "52604"):
            service.create_promotion(dict(pickup, voucher_code="set02"), can_manage=True)
        shipping = dict(base, scope="shipping", discount_rate=100, voucher_code="SHIP", per_account_limit=1)
        service.create_promotion(shipping, can_manage=True)
        service.create_promotion(dict(shipping, voucher_code="HALF", discount_rate=50, max_discount=7000,
                                      is_public=False, per_account_limit=0), can_manage=True)
        service.create_promotion(dict(base, scope="shop", discount_rate=2, voucher_code="TWO"), can_manage=True)

        app = FastAPI()
        factory = lambda: connect("CSDLQLNHASACH", user="bookhub_online_api",
                                  password=self.service_password, autocommit=False)
        app.state.store_sessions = StoreSessionStore(connection_factory=factory)
        app.state.online_db_factory = factory
        app.include_router(router)
        install_chat(app)
        store = "/api/v1/storefront"
        with (patch.dict(os.environ, ghn_settings()), patch("backend.ghn.httpx.request", FakeGhn()),
              TestClient(app) as client):
            headers = {"X-CSRF-Token": self._current_storefront_csrf(client), "Idempotency-Key": "free-shipping-1"}

            def add(sku, qty):
                response = client.post(store+"/cart/items", json=dict(product_code=sku, quantity=qty), headers=headers)
                self.assertEqual(response.status_code, 200, response.text)
                return response.json()["revision"]

            def shelf():
                result = client.get(store+"/vouchers")
                self.assertEqual(result.status_code, 200, result.text)
                self.assertNotIn("budget", result.text)
                return {o["code"]: o for o in result.json()["items"]}

            revision = add("VOL1", 2)
            public = shelf()
            self.assertEqual(set(public), {"SET02","SHIP","TWO"})
            self.assertIn("Đăng nhập", public["SHIP"]["reason"])
            self.assertIn("thiếu", public["SET02"]["reason"])
            self.assertEqual(public["SET02"]["products"], ["Tập 1","Tập 2"])
            address = dict(province_id=17, ward_id=10101, address_detail="10 Nguyễn Văn Linh", payment_method="COD")
            def quote(code):
                return client.post(store+"/shipping/ghn/quote",json=dict(address,cart_revision=revision,
                                   voucher_code=code),headers=headers)
            self.assertEqual(quote("SHIP").status_code, 409)
            self.assertEqual(quote("SET02").status_code, 409)
            self.assertEqual(quote("HALF").json()["shipping_discount"], 7000)
            revision = add("VOL2", 1)
            public = shelf()
            self.assertEqual(list(public)[0], "SET02")
            self.assertEqual(public["SET02"]["saving"], 12000)
            self.assertEqual(quote("SET02").json()["line_discounts"], {"VOL1":10000,"VOL2":2000})
            registration = dict(full_name="Voucher Buyer", email="voucher-buyer@example.test",
                                phone="0912345678", password=temporary_password())
            self._register_and_verify_customer(client, registration, headers["X-CSRF-Token"])
            headers["X-CSRF-Token"] = self._current_storefront_csrf(client)
            revision = client.get(store+"/cart").json()["revision"]
            self.assertTrue(shelf()["SHIP"]["eligible"])
            offer = quote("SHIP")
            self.assertEqual(offer.status_code, 200, offer.text)
            fees = offer.json()
            self.assertEqual((fees["discount"],fees["shipping_fee"],fees["shipping_discount"],fees["total"]),
                             (0,0,21800,250000))
            order = dict(address, voucher_code="SHIP", cart_revision=revision, receiver_name="Voucher Buyer",
                         receiver_phone="0912345678", expected_total=fees["total"], ghn_quote=fees["quote"])
            post = lambda body: client.post(store+"/orders",json=body,headers=headers)
            self.assertEqual(post(dict(order, voucher_codes=["SHIP","SET02"])).status_code, 422)
            self.assertEqual(post(dict(order, voucher_code="SET02")).status_code, 409)
            placed = post(order)
            self.assertEqual(placed.status_code, 201, placed.text)
            order_id = placed.json()["order_code"]
            self.assertEqual(post(order).json()["order_code"], order_id)
            receipt = client.get(store+"/orders/"+order_id)
            self.assertEqual(receipt.status_code, 200, receipt.text)
            item = receipt.json()
            self.assertEqual((item["voucher_code"],item["shipping_discount"],item["shipping_fee"]), ("SHIP",21800,0))
            self.assertEqual(repo.get_promotion("SHIP")[13:15], (1,21800))
            admin.commit()
            revision = add("VOL1", 1)
            self.assertIn("hết lượt", shelf()["SHIP"]["reason"])
            self.assertEqual(quote("SHIP").status_code, 409)
            self.assertEqual(apply_voucher(cursor,"SHIP",{"VOL1":(Decimal(100000),1)},"OTHER").shipping_saving(21800),21800)
            reservations.expire_order(cursor, order_id, "CHO_XAC_NHAN")
            self.assertTrue(shelf()["SHIP"]["eligible"])
            self.assertEqual(quote("SHIP").status_code, 200)

    def test_voucher_last_use_and_budget_are_serialized_and_released_on_cancellation(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from unittest.mock import patch
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from backend import reservations
        from backend.online_security import StoreSessionStore
        from backend.routes.storefront import router
        from tests.test_ghn import FakeGhn, ghn_settings

        cursor = self.database.cursor()
        cursor.execute("""
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,GIANHAP,SLTON,VAT,HIEN_THI_ONLINE)
            VALUES ('LIMITBOOK',N'Sách',N'Cuốn',100000,40000,10,0,1);
            INSERT dbo.CHUONG_TRINH_KM
                (MAKM,TENKM,TYLEGIAM,NGAYBD,NGAYKT,PHAM_VI,GIOI_HAN_LUOT,NGAN_SACH)
            VALUES ('LAST',N'Lượt',10,'20200101','20991231','shop',1,0),
                   ('FUND',N'Ngân sách',10,'20200101','20991231','shop',0,1);
        """)
        app = FastAPI()
        factory = lambda: connect("CSDLQLNHASACH", user="bookhub_online_api",
                                  password=self.service_password, autocommit=False)
        app.state.store_sessions = StoreSessionStore(connection_factory=factory)
        app.state.online_db_factory = factory
        app.include_router(router)
        store = "/api/v1/storefront"

        def prepare(client, voucher):
            headers = {"X-CSRF-Token": self._current_storefront_csrf(client), "Idempotency-Key": "last-" + voucher}
            cart = client.post(store + "/cart/items", json={"product_code": "LIMITBOOK", "quantity": 1}, headers=headers)
            base = dict(province_id=17, ward_id=10101, address_detail="10 Nguyễn Văn Linh", voucher_code=voucher,
                        payment_method="COD", cart_revision=cart.json()["revision"])
            offer = client.post(store + "/shipping/ghn/quote", json=base, headers=headers)
            self.assertEqual(offer.status_code, 200, offer.text)
            self.assertNotIn("budget", offer.json())
            body = dict(base, receiver_name="Test Buyer", receiver_phone="0912345678",
                        expected_total=111800, ghn_quote=offer.json()["quote"])
            return lambda: client.post(store + "/orders", json=body, headers=headers)

        def usage(voucher):
            return tuple(cursor.execute("""
                SELECT LUOT_DUNG, DA_GIAM, DA_SU_DUNG FROM dbo.vw_DanhSachKhuyenMai WHERE MAKM=?
            """, voucher).fetchone())

        for voucher, message in (("LAST", "hết lượt"), ("FUND", "Ngân sách")):
            with (self.subTest(voucher=voucher), patch.dict(os.environ, ghn_settings()),
                  patch("backend.ghn.httpx.request", FakeGhn()), TestClient(app) as a, TestClient(app) as b):
                requests = [prepare(a, voucher), prepare(b, voucher)]
                self.assertEqual(usage(voucher), (0, 0, False))
                barrier = Barrier(2, timeout=10)

                def checkout(post):
                    barrier.wait()
                    return post()

                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(checkout, requests))
                self.assertEqual(sorted(r.status_code for r in results), [201, 409], [r.text for r in results])
                winner = next(i for i, r in enumerate(results) if r.status_code == 201)
                self.assertIn(message, results[1 - winner].json()["detail"])
                order = results[winner].json()["order_code"]
                self.assertEqual(requests[winner]().json()["order_code"], order)
                self.assertEqual(usage(voucher), (1, 10000, True))
                with self.assertRaisesRegex(pyodbc.Error, "52610"):
                    cursor.execute("UPDATE dbo.CHUONG_TRINH_KM SET NGAN_SACH=30000 WHERE MAKM=?", voucher)
                reservations.expire_order(cursor, order, "CHO_XAC_NHAN")
                self.assertEqual(usage(voucher), (0, 0, True))
                retry = requests[1 - winner]()
                self.assertEqual(retry.status_code, 201, retry.text)
                self.assertEqual(usage(voucher), (1, 10000, True))

    def test_product_web_fields_survive_counter_only_edits(self):
        from core.san_pham.repository import SanPhamRepository

        execute_batches(self.database, """
            INSERT INTO dbo.THUONG_HIEU (MATH, TENTH) VALUES ('TH001', N'CI Brand');
        """, "seed product brand")
        connection = connect(
            "CSDLQLNHASACH", user="admin", password=self.admin_password, autocommit=False,
        )
        self.addCleanup(connection.close)
        catalog = SanPhamRepository(connection)
        data = {
            "product_type": "other", "tensp": "Bút", "dvt": "Cây",
            "giaban": Decimal("12000"), "vat": Decimal("0"), "math": "TH001",
        }
        packing = dict(weight_g=15, length_mm=143, width_mm=None, height_mm=11)
        code = catalog.save_product({
            **data, "description": "Bút xanh", "show_online": True, "packing": packing,
        })
        before = catalog.get_product_detail(code)
        self.assertTrue(before["show_online"])
        self.assertEqual(before["description"], "Bút xanh")
        self.assertEqual(before["packing"], packing)
        self.assertEqual(catalog.list_products(code)[0]["packing"], packing)
        row = connection.cursor().execute(
            "SELECT KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM FROM dbo.SAN_PHAM WHERE MASP = ?;", code,
        ).fetchone()
        self.assertEqual(tuple(row), (15, 143, None, 11))
        self.assertEqual(before["brand_name"], "CI Brand")
        self.assertIsNotNone(before["web_updated_at"])
        catalog.save_product({**data, "tensp": "Bút bi"}, product_code=code)
        edited = catalog.get_product_detail(code)
        self.assertEqual(edited["tensp"], "Bút bi")
        for key in ("description", "show_online", "web_updated_at"):
            self.assertEqual(edited[key], before[key])
        self.assertEqual(catalog.get_product_for_edit(code)["packing"], packing)
        with self.assertRaises(pyodbc.Error):
            catalog.save_product({**data, "tensp": "Không ghi", "packing": dict(packing, height_mm=0)}, code)
        self.assertEqual(catalog.get_product_for_edit(code)["packing"], packing)
        self.assertEqual(catalog.get_product(code)["tensp"], "Bút bi")
        catalog.save_product({**data, "show_online": False, "packing": dict.fromkeys(packing)}, product_code=code)
        self.assertIsNone(catalog.get_product_for_edit(code)["packing"])
        hidden = catalog.get_product(code)
        self.assertFalse(hidden["show_online"])
        self.assertIsNone(hidden["description"])

    def test_schema_checkout_roles_and_customer_account(self):
        execute_batches(self.database, """
        CREATE USER ci_store_api WITHOUT LOGIN;
        CREATE USER ci_manager WITHOUT LOGIN;
        CREATE USER ci_manager_b WITHOUT LOGIN;
        CREATE USER ci_warehouse WITHOUT LOGIN;
        CREATE USER ci_cashier WITHOUT LOGIN;
        ALTER ROLE rl_OnlineStoreApi ADD MEMBER ci_store_api;
        ALTER ROLE rl_QuanLy ADD MEMBER ci_manager;
        ALTER ROLE rl_QuanLy ADD MEMBER ci_manager_b;
        ALTER ROLE rl_NhanVienKho ADD MEMBER ci_warehouse;
        ALTER ROLE rl_ThuNgan ADD MEMBER ci_cashier;

        -- Online order staff identities must exist because DON_HANG_ONLINE.MANV_XULY
        -- references NHAN_VIEN.MANV when staff endpoints transition an order.
        INSERT INTO dbo.NHAN_VIEN (MANV, TENNV, VAITRO, SDT)
        VALUES
            ('ci_manager', N'CI Manager', N'Quản lý', '0900000001'),
            ('ci_manager_b', N'CI Manager B', N'Quản lý', '0900000003'),
            ('ci_warehouse', N'CI Warehouse', N'Nhân viên kho', '0900000002');

        INSERT INTO dbo.SAN_PHAM (
            MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE
        )
        VALUES ('CI-PROD', N'BookHub integration product', N'Quyển', 100000, 10, 0, 1),
               ('CI-BULK', N'BookHub bulk purchase', N'Quyển', 10000, 120, 0, 1);
        """, "create principals and seed product")

        # The storefront can read only the public category key and display label.
        self.execute_as(
            "ci_store_api",
            "SELECT TOP (0) MADMS, TENDMS FROM dbo.DANH_MUC_SACH;",
        )

        # Cashier invoice lookup reads the shared active-shift view.
        self.execute_as("ci_cashier", "SELECT MACA, StartAt, EndAt FROM dbo.vw_ThongTinCaLamViec;")

        # Exercise guest cart, checkout, order lines, reservations, history and payment DML.
        self.execute_as("ci_store_api", """
        INSERT INTO dbo.VW_ONLINE_KHACH_HANG_TAO (MAKH, HOTEN, EMAIL, SDT, MATKHAU_HASH)
        VALUES ('CI-GUEST', N'Guest Buyer', 'guest@example.test', '0900000000', NULL);

        DECLARE @CartId BIGINT;
        INSERT INTO dbo.GIO_HANG (MAKH, SESSION_KEY) VALUES ('CI-GUEST', NULL);
        SET @CartId = CONVERT(BIGINT, SCOPE_IDENTITY());
        INSERT INTO dbo.CHI_TIET_GIO_HANG (MAGH, MASP, SOLUONG)
        VALUES (@CartId, 'CI-PROD', 1);

        EXEC dbo.sp_LuuDiaGioi 'staging',17,10101,N'Đà Nẵng',N'Phường Hải Châu';
        INSERT INTO dbo.VW_ONLINE_DON_HANG_TAO (
            MADH, MAKH, TRANGTHAI, TRANGTHAI_THANH_TOAN,
            TEN_NGUOI_NHAN, SDT_NGUOI_NHAN, EMAIL_NGUOI_NHAN,
            MAPX, DIA_CHI_GIAO_HANG,
            GHICHU, PHI_VAN_CHUYEN, HAN_GIU,
            IDEMPOTENCY_KEY, SESSION_KEY, REQUEST_FINGERPRINT, NGAYCAPNHAT
        )
        VALUES (
            'CI-ORDER', 'CI-GUEST', 'CHO_XAC_NHAN', 'COD_CHO_THU',
            N'Guest Buyer', '0900000000', 'guest@example.test',
            10101, N'123 Test Street',
            NULL, 30000, DATEADD(hour,1,DATEADD(HOUR, 7, SYSUTCDATETIME())),
            REPLICATE('C',64), NULL, REPLICATE('B',64), DATEADD(HOUR, 7, SYSUTCDATETIME())
        );

        INSERT INTO dbo.CHI_TIET_DON_HANG_ONLINE (
            MADH, MASP, TENSP_TAI_THOI_DIEM_DAT, DONGIA, VAT, SOLUONG, TIEN_GIAM
        )
        VALUES ('CI-ORDER', 'CI-PROD', N'BookHub integration product', 100000, 0, 1, 0);

        INSERT INTO dbo.GIU_HANG_DON_HANG (MADH, MASP, TRANGTHAI)
        VALUES ('CI-ORDER', 'CI-PROD', 'DANG_GIU');

        INSERT INTO dbo.LICH_SU_DON_HANG (
            MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT, GHICHU
        )
        VALUES ('CI-ORDER', NULL, 'CHO_XAC_NHAN', 'HE_THONG', N'CI', N'Integration test');

        INSERT INTO dbo.vw_GiaoDichShop (MADH, PHUONG_THUC, SOTIEN, TRANGTHAI)
        VALUES ('CI-ORDER', 'COD', 130000, 'CHO_THANH_TOAN');

        UPDATE dbo.GIO_HANG
        SET TRANGTHAI='DA_CHUYEN_DON', NGAYCAPNHAT=DATEADD(HOUR, 7, SYSUTCDATETIME())
        WHERE MAGH=@CartId;

        SELECT MASP, GIABAN FROM dbo.SAN_PHAM WHERE MASP='CI-PROD';
        """)
        order_count = self.database.cursor().execute(
            "SELECT COUNT(*) FROM dbo.DON_HANG_ONLINE WHERE MADH='CI-ORDER'"
        ).fetchone()[0]
        self.assertEqual(order_count, 1)
        calculated_total = self.database.cursor().execute("""
            SELECT TONG_THANH_TOAN
            FROM dbo.vw_TongTienDonHangOnline WHERE MADH='CI-ORDER'
        """).fetchone()[0]
        self.assertEqual(calculated_total, Decimal("130000.00"))
        calculated_line_total = self.database.cursor().execute("""
            SELECT CAST(DONGIA * SOLUONG - TIEN_GIAM AS DECIMAL(15,2))
            FROM dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH='CI-ORDER' AND MASP='CI-PROD'
        """).fetchone()[0]
        self.assertEqual(calculated_line_total, Decimal("100000.00"))

        # Reject an unknown ward in both places. An address book edit must leave the order intact.
        with self.assertRaises(pyodbc.IntegrityError):
            self.database.cursor().execute("""
                INSERT dbo.DIA_CHI_KHACH_HANG
                    (MAKH, TENNGUOINHAN, SDT_NGUOINHAN, MAPX, DIACHI_CHI_TIET)
                VALUES ('CI-GUEST', N'Guest', '0900000000', 999999, N'123');
            """)
        with self.assertRaises(pyodbc.IntegrityError):
            self.database.cursor().execute("UPDATE dbo.DON_HANG_ONLINE SET MAPX=999999 WHERE MADH='CI-ORDER';")
        self.execute_as("ci_store_api", """
        EXEC dbo.sp_LuuDiaGioi 'staging', 17, 10101, N'Đà Nẵng', N'Phường Hải Châu';
        INSERT INTO dbo.DIA_CHI_KHACH_HANG (
            MAKH, TENNGUOINHAN, SDT_NGUOINHAN, MAPX, DIACHI_CHI_TIET, MACDINH
        )
        VALUES ('CI-GUEST', N'Guest Buyer', '0900000000', 10101, N'123 Test Street', 1);
        EXEC dbo.sp_LuuDiaGioi 'staging', 18, 20202, N'Other city', N'Other ward';
        UPDATE dbo.DIA_CHI_KHACH_HANG SET MAPX=20202, DIACHI_CHI_TIET=N'456 Updated Street'
        WHERE MAKH='CI-GUEST';
        IF NOT EXISTS (SELECT 1 FROM dbo.vw_DiaChiKhachHang WHERE MAKH='CI-GUEST'
                       AND TENTT=N'Other city' AND TENPX=N'Other ward')
            THROW 54211, N'Address lookup did not follow MAPX.', 1;
        DELETE FROM dbo.DIA_CHI_KHACH_HANG WHERE MAKH='CI-GUEST';
        IF NOT EXISTS (SELECT 1 FROM dbo.DON_HANG_ONLINE D
                       JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX=D.MAPX
                       WHERE D.MADH='CI-ORDER' AND D.MAPX=10101 AND D.DIA_CHI_GIAO_HANG=N'123 Test Street'
                         AND DG.TENTT=N'Đà Nẵng' AND DG.TENPX=N'Phường Hải Châu')
            THROW 54212, N'Address change affected a historical order.', 1;
        SELECT MAVD FROM dbo.VAN_DON;
        SELECT MALICH_VD FROM dbo.LICH_SU_VAN_DON;
        """)

        # Customer profile updates are exposed only through the narrow procedure.
        current_hash, new_hash = secrets.token_hex(32), secrets.token_hex(32)
        self.execute_as("ci_store_api", f"""
        INSERT INTO dbo.VW_ONLINE_KHACH_HANG_TAO
            (MAKH, HOTEN, EMAIL, SDT, MATKHAU_HASH)
        VALUES ('CI-ACCOUNT', N'Profile Before', 'profile@example.test', '0900000003', '{current_hash}');

        EXEC dbo.sp_CapNhatHoSoKhachHang
            @MAKH='CI-ACCOUNT', @HOTEN=N'Profile After', @SDT='0987654321';
        """)
        updated_profile = self.database.cursor().execute("""
            SELECT HOTEN, SDT
            FROM dbo.KHACH_HANG
            WHERE MAKH='CI-ACCOUNT';
        """).fetchone()
        self.assertEqual(tuple(updated_profile), ("Profile After", "0987654321"))

        self.execute_as("ci_store_api", """
        EXEC dbo.sp_GhiNhanDangNhapKhachHang @MAKH='CI-ACCOUNT';
        """)
        self.execute_as("ci_store_api", f"""
        INSERT INTO dbo.BOOKHUB_STOREFRONT_SESSION
            (SESSION_HASH, MAKH, CSRF_TOKEN, EXPIRES_AT)
        VALUES
            (REPLICATE('A', 64), 'CI-ACCOUNT', 'ci-current-csrf', DATEADD(hour, 1, DATEADD(HOUR, 7, SYSUTCDATETIME()))),
            (REPLICATE('B', 64), 'CI-ACCOUNT', 'ci-other-csrf', DATEADD(hour, 1, DATEADD(HOUR, 7, SYSUTCDATETIME())));

        DECLARE @CurrentSessionHash CHAR(64) = REPLICATE('A', 64);
        EXEC dbo.sp_DoiMatKhauKhachHang
            @MAKH='CI-ACCOUNT',
            @MATKHAU_HASH_HIEN_TAI='{current_hash}',
            @MATKHAU_HASH_MOI='{new_hash}',
            @SESSION_HASH_HIEN_TAI=@CurrentSessionHash;
        """)
        password_and_sessions = self.database.cursor().execute("""
            SELECT K.MATKHAU_HASH,
                   SUM(CASE WHEN S.SESSION_HASH = REPLICATE('A', 64) THEN 1 ELSE 0 END),
                   SUM(CASE WHEN S.SESSION_HASH = REPLICATE('B', 64) THEN 1 ELSE 0 END)
            FROM dbo.KHACH_HANG K
            LEFT JOIN dbo.BOOKHUB_STOREFRONT_SESSION S ON S.MAKH = K.MAKH
            WHERE K.MAKH='CI-ACCOUNT'
            GROUP BY K.MATKHAU_HASH;
        """).fetchone()
        self.assertEqual(password_and_sessions[0], new_hash)
        self.assertEqual(password_and_sessions[1], 1)
        self.assertEqual(password_and_sessions[2], 0)

        login_timestamp = self.database.cursor().execute("""
            SELECT LAN_DANG_NHAP_CUOI
            FROM dbo.KHACH_HANG
            WHERE MAKH='CI-ACCOUNT';
        """).fetchone()
        self.assertIsNotNone(login_timestamp[0])

        connection = connect("CSDLQLNHASACH")
        try:
            with self.assertRaises(RuntimeError):
                execute_batches(
                    connection,
                    "EXECUTE AS USER=N'ci_store_api'; UPDATE dbo.KHACH_HANG SET HOTEN=N'Direct Write' WHERE MAKH='CI-ACCOUNT'; REVERT;",
                    "API customer profile direct-update denial",
                )
        finally:
            connection.close()

        # Direct base-table INSERT must be denied; the updatable allow-list views above are the permitted path.
        denied_base_inserts = (
            "INSERT INTO dbo.KHACH_HANG (MAKH, HOTEN) VALUES ('CI-DIRECT', N'Direct');",
            "INSERT INTO dbo.DON_HANG_ONLINE (MADH, TRANGTHAI, TRANGTHAI_THANH_TOAN, TEN_NGUOI_NHAN, SDT_NGUOI_NHAN, MAPX, DIA_CHI_GIAO_HANG, PHI_VAN_CHUYEN) VALUES ('CI-DIRECT', 'CHO_XAC_NHAN', 'COD_CHO_THU', N'Direct', '0900000000', (SELECT TOP (1) MAPX FROM dbo.vw_DiaGioiDonHang), N'C', 0);",
        )
        for index, statement in enumerate(denied_base_inserts, start=1):
            connection = connect("CSDLQLNHASACH")
            try:
                with self.assertRaises(RuntimeError):
                    execute_batches(
                        connection,
                        f"EXECUTE AS USER=N'ci_store_api'; {statement} REVERT;",
                        f"API base-table INSERT denial {index}",
                    )
            finally:
                connection.close()

        # The storefront role must not see the wholesale price or write inventory.
        for sql, label in (
            ("SELECT GIANHAP FROM dbo.SAN_PHAM;", "API wholesale-price denial"),
            ("UPDATE dbo.DON_HANG_ONLINE SET NGAY_NHAP_LAI=DATEADD(HOUR, 7, SYSUTCDATETIME()) WHERE MADH='CI-ORDER';",
             "API restock denial"),
            ("UPDATE dbo.DON_HANG_ONLINE SET MAPX=20202;", "API order ward write denial"),
            ("UPDATE dbo.TINH_THANH SET TENTT=N'Invalid';", "API province write denial"),
            ("UPDATE dbo.CHI_TIET_DON_HANG_ONLINE SET SOLUONG=2;", "API ordered quantity write denial"),
            ("UPDATE dbo.PHUONG_XA SET TENPX=N'Invalid';", "API direct catalog write denial"),
            ("UPDATE dbo.SAN_PHAM SET SLTON=SLTON-1 WHERE MASP='CI-PROD';", "API stock-update denial"),
        ):
            connection = connect("CSDLQLNHASACH")
            try:
                with self.assertRaises(RuntimeError):
                    execute_batches(
                        connection,
                        f"EXECUTE AS USER=N'ci_store_api'; {sql} REVERT;",
                        label,
                    )
            finally:
                connection.close()

        # Warehouse may fulfil and deduct stock, but cannot record payment settlement.
        self.execute_as("ci_warehouse", """
        UPDATE dbo.DON_HANG_ONLINE SET TRANGTHAI='DANG_CHUAN_BI' WHERE MADH='CI-ORDER';
        UPDATE dbo.SAN_PHAM SET SLTON=SLTON-1 WHERE MASP='CI-PROD';
        UPDATE G SET TRANGTHAI='DA_XUAT', NGAYCAPNHAT=DATEADD(HOUR, 7, SYSUTCDATETIME()), GIAVON_XUAT=SP.GIANHAP
        FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.SAN_PHAM SP ON SP.MASP=G.MASP WHERE G.MADH='CI-ORDER';
        """)
        connection = connect("CSDLQLNHASACH")
        try:
            with self.assertRaises(RuntimeError):
                execute_batches(
                    connection,
                    "EXECUTE AS USER=N'ci_warehouse'; UPDATE dbo.GIAO_DICH_THANH_TOAN SET TRANGTHAI='THANH_CONG' WHERE MADH='CI-ORDER'; REVERT;",
                    "warehouse payment-update denial",
                )
        finally:
            connection.close()

        # Manager may update order and payment status.
        self.execute_as("ci_manager", """
        UPDATE dbo.DON_HANG_ONLINE
        SET TRANGTHAI='DA_XAC_NHAN', TRANGTHAI_THANH_TOAN='COD_DA_THU'
        WHERE MADH='CI-ORDER';
        UPDATE dbo.vw_GiaoDichShop
        SET TRANGTHAI='THANH_CONG'
        WHERE MADH='CI-ORDER';
        """)
        connection = connect("CSDLQLNHASACH")
        try:
            with self.assertRaises(RuntimeError):
                execute_batches(
                    connection,
                    "EXECUTE AS USER=N'ci_cashier'; SELECT MADH FROM dbo.DON_HANG_ONLINE; REVERT;",
                    "cashier online-order read denial",
                )
        finally:
            connection.close()

        # Customer login fields are part of the fresh-install customer table.
        customer_columns = {
            row[0]
            for row in self.database.cursor().execute("""
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA='dbo' AND TABLE_NAME='KHACH_HANG';
            """).fetchall()
        }
        self.assertTrue({
            "MATKHAU_HASH", "EMAIL_DA_XAC_THUC", "LAN_DANG_NHAP_CUOI"
        }.issubset(customer_columns))
        self.assertIsNone(self.database.cursor().execute(
            "SELECT OBJECT_ID(N'dbo.TAI_KHOAN_KHACH_HANG',N'U')"
        ).fetchone()[0])

        payment_constraint = self.database.cursor().execute("""
            SELECT definition FROM sys.check_constraints
            WHERE parent_object_id = OBJECT_ID(N'dbo.GIAO_DICH_THANH_TOAN')
              AND name = N'CK_GDTT_TRANGTHAI';
        """).fetchone()[0]
        self.assertIn("HET_HAN", payment_constraint)
        
        # Exercise the real FastAPI storefront router against SQL Server under rl_OnlineStoreApi.
        from tests.test_ghn import FakeGhn, ghn_settings
        from unittest.mock import patch

        self.carrier = FakeGhn(prefix="CI-BOOK")
        with patch.dict(os.environ, ghn_settings()), patch("backend.ghn.httpx.request", self.carrier):
            self._run_storefront_http_checkout()



    def _quote(self, client, csrf, payload):
        cart = client.get("/api/v1/storefront/cart").json()
        self.assertIsNone(cart["total"])
        self.assertIsNone(cart["shipping_fee"])
        ids = ("province_id", "ward_id")
        fields = {k: payload[k] for k in (*ids, "address_detail", "payment_method")}
        offer = client.post("/api/v1/storefront/shipping/ghn/quote",
                            json={**fields, "cart_revision": cart["revision"]}, headers={"X-CSRF-Token": csrf})
        self.assertEqual(offer.status_code, 200, offer.text)
        return {**payload, "shipping_method": "GHN", "ghn_quote": offer.json()["quote"],
                "cart_revision": cart["revision"], "expected_total": offer.json()["total"]}

    def _run_storefront_http_checkout(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        from cryptography.fernet import Fernet

        from backend.online_security import StoreSessionStore, hash_session_key
        from backend.session_store import SessionStore
        from backend.settings import Settings
        from backend.routes.storefront import router as storefront_router

        def connect_as_store_api():
            # Keep SQL Server's role-based permission checks active for every HTTP request.
            connection = connect("CSDLQLNHASACH", autocommit=False)
            cursor = connection.cursor()
            try:
                cursor.execute("EXECUTE AS USER = N'ci_store_api';")
            finally:
                cursor.close()
            return connection

        app = FastAPI()
        app.state.store_sessions = StoreSessionStore(connection_factory=connect_as_store_api)
        app.state.online_db_factory = connect_as_store_api
        app.include_router(storefront_router)
        install_chat(app)

        stock_before = int(self.database.cursor().execute(
            "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-PROD';"
        ).fetchone()[0])

        payload = {
            "receiver_name": "HTTP Guest",
            "receiver_phone": "0912345678",
            "receiver_email": "http-guest@example.test",
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "123 Test Street",
            "note": "FastAPI SQL Server integration",
            "payment_method": "COD",
        }

        with TestClient(app) as client:
            session_response = client.get("/api/v1/storefront/session")
            self.assertEqual(session_response.status_code, 200, session_response.text)
            csrf_token = session_response.json()["csrf_token"]
            headers = {"X-CSRF-Token": csrf_token}

            base = "/api/v1/storefront/shipping/ghn"
            self.assertEqual(client.get(base + "/provinces").json()["provinces"], [{"_id": 17, "name": "Đà Nẵng"}])
            self.assertEqual(client.get(base + "/wards?province_id=17").json()["wards"],
                             [{"_id": 10101, "name": "Phường Hải Châu"}])

            products_response = client.get(
                "/api/v1/storefront/products?keyword=&sort=newest&limit=24&offset=0"
            )
            self.assertEqual(products_response.status_code, 200, products_response.text)
            product = next(
                item for item in products_response.json()["items"]
                if item["product_code"] == "CI-PROD"
            )
            detail = client.get("/api/v1/storefront" + product["url"])
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertEqual(detail.json()["item"]["product_code"], product["product_code"])

            cart_response = client.get("/api/v1/storefront/cart")
            self.assertEqual(cart_response.status_code, 200, cart_response.text)
            self.assertEqual(cart_response.json()["items"], [])

            csrf_rejected = client.post(
                "/api/v1/storefront/cart/items",
                json={"product_code": "CI-PROD", "quantity": 2},
            )
            self.assertEqual(csrf_rejected.status_code, 403)

            # Cart quantities follow current availability, including cumulative additions.
            items = "/api/v1/storefront/cart/items"
            bulk = {"product_code": "CI-BULK", "quantity": 55}
            for expected in (55, 110):
                added = client.post(items, json=bulk, headers=headers)
                self.assertEqual(added.status_code, 200, added.text)
                self.assertEqual(added.json()["item_count"], expected)
            self.assertEqual(client.post(items, json=bulk, headers=headers).status_code, 409)
            line = items + "/CI-BULK"
            updated = client.patch(line, json={**bulk, "quantity": 120}, headers=headers)
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["item_count"], 120)
            self.assertEqual(client.patch(line, json={**bulk, "quantity": 121}, headers=headers).status_code, 409)
            self.assertEqual(client.delete(line, headers=headers).json()["item_count"], 0)

            add_response = client.post(
                "/api/v1/storefront/cart/items",
                json={"product_code": "CI-PROD", "quantity": 2},
                headers=headers,
            )
            self.assertEqual(add_response.status_code, 200, add_response.text)
            self.assertEqual(add_response.json()["items"][0]["quantity"], 2)

            # Exercise repeated quotes for one session against the simulated carrier.
            for _ in range(13):
                payload = self._quote(client, csrf_token, payload)
            invalid_address_response = client.post(
                "/api/v1/storefront/orders",
                json={**payload, "province_id": 0},
                headers={**headers, "Idempotency-Key": "ci-http-invalid-address"},
            )
            self.assertEqual(invalid_address_response.status_code, 422, invalid_address_response.text)

            # A stale checkout from another tab must never order a different
            # product at the same price. A fresh quote can still be retried.
            from backend.storefront_catalog import cart_revision

            quote = add_response.json()
            stale_revision = cart_revision(
                quote["cart_id"], [("OTHER", 2, Decimal("100000"))],
            )
            stale = client.post(
                "/api/v1/storefront/orders", json={**payload, "cart_revision": stale_revision},
                headers={**headers, "Idempotency-Key": "ci-stale-basket"},
            )
            self.assertEqual(stale.status_code, 409, stale.text)
            self.assertIn("Giỏ hàng", stale.json()["detail"])
            changed_quote = client.post(
                "/api/v1/storefront/orders", json={**payload, "expected_total": 1},
                headers={**headers, "Idempotency-Key": "ci-stale-price"},
            )
            self.assertEqual(changed_quote.status_code, 409, changed_quote.text)
            idempotency_key = "ci-http-checkout-001"
            checkout_headers = {**headers, "Idempotency-Key": idempotency_key}
            order_response = client.post(
                "/api/v1/storefront/orders",
                json=payload,
                headers=checkout_headers,
            )
            self.assertEqual(order_response.status_code, 201, order_response.text)
            first = order_response.json()
            self.assertTrue(first["created"])
            self.assertFalse(first["idempotent_replay"])
            order_code = first["order_code"]

            replay_response = client.post(
                "/api/v1/storefront/orders",
                json=payload,
                headers=checkout_headers,
            )
            self.assertEqual(replay_response.status_code, 201, replay_response.text)
            replay = replay_response.json()
            self.assertEqual(replay["order_code"], order_code)
            self.assertTrue(replay["idempotent_replay"])

            changed_payload = dict(payload)
            changed_payload["receiver_name"] = "Changed Guest"
            conflict_response = client.post(
                "/api/v1/storefront/orders",
                json=changed_payload,
                headers=checkout_headers,
            )
            self.assertEqual(conflict_response.status_code, 409, conflict_response.text)

            detail_response = client.get(f"/api/v1/storefront/orders/{order_code}")
            self.assertEqual(detail_response.status_code, 200, detail_response.text)
            self.assertEqual(detail_response.json()["order_code"], order_code)

            self.assertTrue(detail_response.json()["created_at"].endswith("+07:00"))
            self.assertTrue(detail_response.json()["status_history"][0]["created_at"].endswith("+07:00"))

            # Repeating a lookup never changes the required order and phone match.
            lookup_payload = {"order_code": order_code, "receiver_phone": "0900000000"}
            for _ in range(6):
                lookup = client.post("/api/v1/storefront/orders/lookup", json=lookup_payload, headers=headers)
                self.assertEqual(lookup.status_code, 404, lookup.text)
                self.assertNotIn("retry-after", lookup.headers)

            lookup_payload["receiver_phone"] = payload["receiver_phone"]
            lookup = client.post("/api/v1/storefront/orders/lookup", json=lookup_payload, headers=headers)
            self.assertEqual(lookup.status_code, 200, lookup.text)
            self.assertEqual(lookup.json()["item"]["order_code"], order_code)

            session_token = client.cookies.get("bookstore_store_session")
            self.assertTrue(session_token)
            session_hash = hash_session_key(session_token)

        # A new StoreSessionStore instance (representing another worker/restart)
        # must be able to load the same session using only the bearer-token hash.
        restored_store = StoreSessionStore(connection_factory=connect_as_store_api)
        restored_session = restored_store.load(session_token)
        self.assertIsNotNone(restored_session)
        self.assertEqual(restored_session["csrf_token"], csrf_token)
        self.assertIsNone(restored_session["customer_code"])

        # Staff session SQL passwords are encrypted at rest; a different worker
        # can decrypt them only when it has the same external Fernet key.
        settings = Settings(
            session_cookie_name="bookstore_session",
            csrf_cookie_name="bookstore_csrf",
            session_idle_seconds=60,
            session_absolute_seconds=300,
            cookie_secure=True,
            allowed_origins=(),
        )
        employee_password = temporary_password()
        rotated_password = temporary_password()
        encryption_key = Fernet.generate_key().decode("ascii")
        staff_store_a = SessionStore(
            settings, connection_factory=connect_as_store_api,
            encryption_key=encryption_key,
        )
        principal = {
            "user": {"username": "ci_manager", "role": "Quản lý"},
            "permissions": ["online_orders"],
        }
        staff_token, staff_csrf, _ = staff_store_a.create(
            "ci_manager", employee_password, principal
        )
        previous_token, _, _ = staff_store_a.create("ci_manager", employee_password, principal)
        independent, _, _ = staff_store_a.create("ci_warehouse", temporary_password(), {
            "user": {"username": "ci_warehouse", "role": "Nhân viên kho"}, "permissions": ["online_orders"]
        })
        staff_store_b = SessionStore(
            settings, connection_factory=connect_as_store_api,
            encryption_key=encryption_key,
        )
        self.assertTrue(staff_store_b.is_active(previous_token))
        # Reading the header clock must not keep an idle staff session alive.
        def session_snapshot():
            return self.database.cursor().execute("""
                SELECT LAST_SEEN_AT, DATEADD(HOUR, 7, SYSUTCDATETIME()) FROM dbo.BOOKHUB_WEB_SESSION
                WHERE SESSION_HASH = ?;
            """, hashlib.sha256(previous_token.encode("utf-8")).hexdigest()).fetchone()

        last_seen, before = session_snapshot()
        clock = staff_store_b.sql_time_for_session(previous_token)
        seen_after, after = session_snapshot()
        self.assertEqual(last_seen, seen_after)
        self.assertLessEqual(before, clock)
        self.assertLessEqual(clock, after)
        staff_session = staff_store_b.load(staff_token)
        self.assertIsNotNone(staff_session)
        self.assertEqual(staff_session["sql_password"], employee_password)
        self.assertEqual(staff_session["csrf_token"], staff_csrf)
        changed_principal = {
            "user": {"username": "ci_manager", "role": "Quản lý"},
            "permissions": ["online_orders", "reports"],
        }
        staff_store_b.update_principal(staff_token, staff_session, changed_principal)
        staff_store_b.rotate_sql_password(
            staff_token, staff_session, rotated_password, changed_principal
        )
        self.assertFalse(staff_store_a.is_active(previous_token))
        self.assertIsNone(staff_store_a.load(previous_token))
        self.assertIsNotNone(staff_store_a.load(independent))
        staff_store_a.revoke(independent)
        self.assertEqual(
            staff_store_a.load(staff_token)["sql_password"], rotated_password
        )
        session_row = self.database.cursor().execute("""
            SELECT SESSION_HASH, SQL_PASSWORD_CIPHER, USERNAME, JSON_VALUE(PRINCIPAL_JSON, '$.user.username')
            FROM dbo.BOOKHUB_WEB_SESSION WHERE SESSION_HASH = ?;
        """, hashlib.sha256(staff_token.encode("utf-8")).hexdigest()).fetchone()
        self.assertIsNotNone(session_row)
        self.assertNotEqual(session_row[0], staff_token)
        self.assertNotIn(rotated_password, session_row[1])
        self.assertEqual(tuple(session_row[2:]), ("ci_manager", None))
        self.assertEqual(staff_store_a.load(staff_token)["principal"], changed_principal)
        staff_store_b.revoke(staff_token)
        self.assertFalse(staff_store_a.is_active(staff_token))
        self.assertIsNone(staff_store_a.load(staff_token))

        cursor = self.database.cursor()
        try:
            order = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN,
                       IDEMPOTENCY_KEY, SESSION_KEY
                FROM dbo.DON_HANG_ONLINE
                WHERE MADH = ?;
            """, order_code).fetchone()
            self.assertIsNotNone(order)
            self.assertEqual(order[0], "CHO_XAC_NHAN")
            self.assertEqual(order[1], "COD_CHO_THU")
            expected_key = hashlib.sha256(f"guest:{session_hash}:{idempotency_key}".encode()).hexdigest()
            self.assertEqual(order[2], expected_key)
            self.assertEqual(order[3], session_hash)

            hold = cursor.execute("""
                SELECT C.SOLUONG, G.TRANGTHAI, D.HAN_GIU
                FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=G.MADH AND C.MASP=G.MASP
                WHERE G.MADH = ? AND G.MASP = 'CI-PROD';
            """, order_code).fetchone()
            self.assertIsNotNone(hold)
            self.assertEqual(int(hold[0]), 2)
            self.assertEqual(hold[1], "DANG_GIU")
            self.assertGreater(hold[2], datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None))

            order_count = cursor.execute("""
                SELECT COUNT(*) FROM dbo.DON_HANG_ONLINE
                WHERE IDEMPOTENCY_KEY = ? AND SESSION_KEY = ?;
            """, expected_key, session_hash).fetchone()[0]
            payment_count = cursor.execute(
                "SELECT COUNT(*) FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH = ?;",
                order_code,
            ).fetchone()[0]
            self.assertEqual(order_count, 1)
            self.assertEqual(payment_count, 1)

            stock_after = int(cursor.execute(
                "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-PROD';"
            ).fetchone()[0])
            self.assertEqual(stock_after, stock_before, "Reservation must not deduct physical stock.")

            cart_status = cursor.execute("""
                SELECT TOP (1) TRANGTHAI
                FROM dbo.GIO_HANG
                WHERE SESSION_KEY = ? AND MAKH IS NULL
                ORDER BY MAGH DESC;
            """, session_hash).fetchone()
            self.assertIsNotNone(cart_status)
            self.assertEqual(cart_status[0], "DA_CHUYEN_DON")
        finally:
            cursor.close()

        self._run_customer_saved_address_scenario(app)
        self._run_customer_password_reset_scenario(app)
        self._run_customer_cancellation_scenario(app)
        self._run_vnpay_ipn_scenarios(app, stock_before)
        self._run_expired_vnpay_replay_scenario(app)
        self._run_vnpay_expiry_worker_scenario(app)
        self._run_staff_order_api_scenario(app, order_code)
        self._run_concurrent_checkout_scenario(app)
        self._run_expired_hold_checkout_scenario(app)
        from tests.ghn_sql import check_ghn, check_internal_shipping
        check_ghn(self, app)
        check_internal_shipping(self, app)


    def _current_storefront_csrf(self, client):
        session = client.get("/api/v1/storefront/session")
        self.assertEqual(session.status_code, 200, session.text)
        return session.json()["csrf_token"]


    def _register_and_verify_customer(self, client, registration, csrf_token, *, counter_code=None):
        import os
        import re
        from unittest.mock import patch

        smtp_settings = {
            "BOOKSTORE_SMTP_HOST": "smtp.example.test",
            "BOOKSTORE_SMTP_PORT": "587",
            "BOOKSTORE_SMTP_FROM": "BookHub CI <no-reply@example.test>",
            "BOOKSTORE_SMTP_USER": "",
            "BOOKSTORE_SMTP_PASSWORD": "",
            "BOOKSTORE_SMTP_STARTTLS": "false",
            "BOOKSTORE_SMTP_SSL": "false",
            "BOOKSTORE_STOREFRONT_URL": "https://shop.example.test",
        }
        with patch.dict(os.environ, smtp_settings, clear=False), patch(
            "backend.routes.storefront.send_customer_email"
        ) as send_email:
            register = client.post(
                "/api/v1/storefront/auth/register",
                json=registration,
                headers={"X-CSRF-Token": csrf_token},
            )

        self.assertEqual(register.status_code, 201, register.text)
        self.assertTrue(register.json()["verification_required"])
        self.assertTrue(send_email.called)

        email_body = send_email.call_args.args[2]
        match = re.search(r"#verify-email=([A-Za-z0-9_-]{30,128})", email_body)
        self.assertIsNotNone(match, "Registration email must contain a one-time verification token.")
        token = match.group(1)

        blocked_login = client.post(
            "/api/v1/storefront/auth/login",
            json={"email": registration["email"], "password": registration["password"]},
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(blocked_login.status_code, 401 if counter_code else 403, blocked_login.text)

        verified = client.post(
            "/api/v1/storefront/auth/verify-email",
            json={"token": token},
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(verified.status_code, 200, verified.text)
        self.assertTrue(verified.json()["verified"])

        token_reuse = client.post(
            "/api/v1/storefront/auth/verify-email",
            json={"token": token},
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(token_reuse.status_code, 400, token_reuse.text)

        login = client.post(
            "/api/v1/storefront/auth/login",
            json={"email": registration["email"], "password": registration["password"]},
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(login.status_code, 200, login.text)
        self.assertTrue(login.json()["customer"]["email_verified"])
        account = client.get("/api/v1/storefront/auth/me")
        self.assertEqual(account.status_code, 200, account.text)
        self.assertEqual(
            account.json()["customer"]["customer_code"],
            login.json()["customer"]["customer_code"],
        )
        if counter_code:
            self.assertEqual(login.json()["customer"]["customer_code"], counter_code)
        return login.json()["customer"]["customer_code"]


    def _run_customer_password_reset_scenario(self, app):
        import os
        import re
        from unittest.mock import patch

        from fastapi.testclient import TestClient

        registration = {
            "full_name": "Password Reset Buyer",
            "email": "password-reset@example.test",
            "phone": "0912345699",
            "password": temporary_password(),
        }
        smtp_settings = {
            "BOOKSTORE_SMTP_HOST": "smtp.example.test",
            "BOOKSTORE_SMTP_PORT": "587",
            "BOOKSTORE_SMTP_FROM": "BookHub CI <no-reply@example.test>",
            "BOOKSTORE_SMTP_STARTTLS": "false",
            "BOOKSTORE_SMTP_SSL": "false",
            "BOOKSTORE_STOREFRONT_URL": "https://shop.example.test",
        }
        reset_password = temporary_password()
        replay_password = temporary_password()

        with TestClient(app) as owner:
            session = owner.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            csrf = session.json()["csrf_token"]
            customer_code = self._register_and_verify_customer(owner, registration, csrf)
            self.assertTrue(customer_code)
            csrf = self._current_storefront_csrf(owner)
            self.assertTrue(csrf)

            with TestClient(app) as other_device:
                other_session = other_device.get("/api/v1/storefront/session")
                self.assertEqual(other_session.status_code, 200, other_session.text)
                second_login = other_device.post(
                    "/api/v1/storefront/auth/login",
                    json={
                        "email": registration["email"],
                        "password": registration["password"],
                    },
                    headers={"X-CSRF-Token": other_session.json()["csrf_token"]},
                )
                self.assertEqual(second_login.status_code, 200, second_login.text)

                with patch.dict(os.environ, smtp_settings, clear=False), patch(
                    "backend.routes.storefront.send_customer_email"
                ) as send_email:
                    requested = owner.post(
                        "/api/v1/storefront/auth/password/forgot",
                        json={"email": registration["email"]},
                        headers={"X-CSRF-Token": csrf},
                    )

                self.assertEqual(requested.status_code, 200, requested.text)
                self.assertTrue(requested.json()["accepted"])
                self.assertTrue(send_email.called)
                email_body = send_email.call_args.args[2]
                match = re.search(
                    r"#reset-password=([A-Za-z0-9_-]{30,128})",
                    email_body,
                )
                self.assertIsNotNone(
                    match,
                    "Password reset email must contain a one-time reset token.",
                )
                token = match.group(1)

                reset = owner.post(
                    "/api/v1/storefront/auth/password/reset",
                    json={
                        "token": token,
                        "new_password": reset_password,
                        "confirm_password": reset_password,
                    },
                    headers={"X-CSRF-Token": csrf},
                )
                self.assertEqual(reset.status_code, 200, reset.text)
                self.assertTrue(reset.json()["reset"])
                self.assertTrue(reset.json()["sessions_revoked"])

                revoked_session = other_device.get("/api/v1/storefront/auth/me")
                self.assertEqual(revoked_session.status_code, 401, revoked_session.text)

            with TestClient(app) as fresh_client:
                fresh_session = fresh_client.get("/api/v1/storefront/session")
                self.assertEqual(fresh_session.status_code, 200, fresh_session.text)
                fresh_csrf = fresh_session.json()["csrf_token"]

                replay = fresh_client.post(
                    "/api/v1/storefront/auth/password/reset",
                    json={
                        "token": token,
                        "new_password": replay_password,
                        "confirm_password": replay_password,
                    },
                    headers={"X-CSRF-Token": fresh_csrf},
                )
                self.assertEqual(replay.status_code, 400, replay.text)

                old_password_login = fresh_client.post(
                    "/api/v1/storefront/auth/login",
                    json={
                        "email": registration["email"],
                        "password": registration["password"],
                    },
                    headers={"X-CSRF-Token": fresh_csrf},
                )
                self.assertEqual(old_password_login.status_code, 401, old_password_login.text)

                new_password_login = fresh_client.post(
                    "/api/v1/storefront/auth/login",
                    json={
                        "email": registration["email"],
                        "password": reset_password,
                    },
                    headers={"X-CSRF-Token": fresh_csrf},
                )
                self.assertEqual(new_password_login.status_code, 200, new_password_login.text)

    def _run_customer_saved_address_scenario(self, app):
        from fastapi.testclient import TestClient

        registration = {
            "full_name": "Checkout Address Buyer",
            "email": "checkout-address@example.test",
            "phone": "0912345678",
            "password": temporary_password(),
        }
        order_payload = {
            "receiver_name": registration["full_name"],
            "receiver_phone": registration["phone"],
            "receiver_email": registration["email"],
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "88 Nguyễn Văn Linh, Phường Hải Châu, TP. Đà Nẵng",
            "note": "Customer save address integration test",
            "payment_method": "COD",
            "save_address": True,
        }

        with TestClient(app) as client:
            session = client.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            csrf = session.json()["csrf_token"]
            counter_code = self.database.cursor().execute(
                "EXEC dbo.sp_HoiVienTaiQuay ?,NULL,?", registration["email"], "An"
            ).fetchval()
            customer_code = self._register_and_verify_customer(client, registration, csrf, counter_code=counter_code)
            csrf = self._current_storefront_csrf(client)
            self.assertTrue(csrf)

            added = client.post(
                "/api/v1/storefront/cart/items",
                json={"product_code": "CI-PROD", "quantity": 1},
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(added.status_code, 200, added.text)

            endpoint = "/api/v1/storefront/orders"
            payload = self._quote(client, csrf, order_payload)
            headers = {"X-CSRF-Token": csrf, "Idempotency-Key": "ci-customer-save-address"}
            order_response = client.post(endpoint, json=payload, headers=headers)
            self.assertEqual(order_response.status_code, 201, order_response.text)
            order_code = order_response.json()["order_code"]
            owner = self.database.cursor().execute("""
                SELECT MAKH, SESSION_KEY, IDEMPOTENCY_KEY FROM dbo.DON_HANG_ONLINE WHERE MADH = ?;
            """, order_code).fetchone()
            self.assertEqual(tuple(owner[:2]), (customer_code, None))
            self.assertRegex(owner[2], r"^[0-9a-f]{64}$")

            # A new login must still see the same purchase and cannot create another payment.
            with TestClient(app) as second:
                login = second.post("/api/v1/storefront/auth/login",
                                    json={k: registration[k] for k in ("email", "password")},
                                    headers={"X-CSRF-Token": self._current_storefront_csrf(second)})
                self.assertEqual(login.status_code, 200, login.text)
                retry = {**headers, "X-CSRF-Token": self._current_storefront_csrf(second)}
                replay = second.post(endpoint, json=payload, headers=retry)
                self.assertEqual(replay.status_code, 201, replay.text)
                self.assertTrue(replay.json()["idempotent_replay"])
                self.assertEqual(replay.json()["order_code"], order_code)
                # Reproduce a retry with the key saved before a Shop code was retired.
                old_key = hashlib.sha256(b"customer:CI-OLD-SHOP:ci-customer-save-address").hexdigest()
                self.database.execute("""
                    INSERT dbo.LICH_SU_GOP_KHACH(MA_CU, MAKH) VALUES ('CI-OLD-SHOP', ?);
                    UPDATE dbo.DON_HANG_ONLINE SET IDEMPOTENCY_KEY=? WHERE MADH=?;
                """, customer_code, old_key, order_code)
                replay = second.post(endpoint, json=payload, headers=retry)
                self.assertEqual(replay.status_code, 201, replay.text)
                self.assertTrue(replay.json()["idempotent_replay"])
                self.assertEqual(replay.json()["order_code"], order_code)
                changed = second.post(endpoint, json=dict(payload, note="Khác"), headers=retry)
                self.assertEqual(changed.status_code, 409, changed.text)
            self.assertEqual(self.database.cursor().execute(
                "SELECT COUNT(*) FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH=?", order_code).fetchval(), 1)

            # Round-trip both the order snapshot and the separate GHN address book.
            address_path = "/api/v1/storefront/addresses"
            saved_address, = client.get(address_path).json()["items"]
            self.assertNotIn("note", saved_address)
            self.assertEqual((saved_address["province_id"], saved_address["ward_id"]), (17, 10101))
            self.assertFalse(saved_address["requires_update"])
            self.assertEqual(saved_address["address_detail"], "88 Nguyễn Văn Linh")
            address = dict(full_name=registration["full_name"], phone=registration["phone"],
                           province_id=17, ward_id=10101,
                           address_detail="12 Nguyễn Văn Linh, căn 3, Phường Hải Châu, Đà Nẵng")
            headers = {"X-CSRF-Token": csrf}
            added_address = client.post(address_path, json=address, headers=headers)
            self.assertEqual(added_address.status_code, 201, added_address.text)
            self.assertNotIn("note", added_address.json()["item"])
            duplicate = client.post(address_path, json=address, headers=headers)
            self.assertEqual(duplicate.status_code, 409, duplicate.text)
            self.assertEqual(added_address.json()["item"]["address_detail"], "12 Nguyễn Văn Linh, căn 3")
            item_path = address_path + "/" + str(added_address.json()["item"]["address_id"])
            rejected = client.put(item_path, json=dict(address, ward_id=999), headers=headers)
            self.assertEqual(rejected.status_code, 422, rejected.text)
            blank = client.put(item_path, json=dict(address, address_detail="Phường Hải Châu, Đà Nẵng"), headers=headers)
            self.assertEqual(blank.status_code, 422)
            updated = client.put(item_path, json=dict(address, address_detail="16 Nguyễn Văn Linh, Đà Nẵng"), headers=headers)
            self.assertEqual(updated.status_code, 200, updated.text)
            self.assertEqual(updated.json()["item"]["address_detail"], "16 Nguyễn Văn Linh")
            self.assertEqual(updated.json()["item"]["ward_id"], 10101)
            self.assertNotIn("note", updated.json()["item"])
            self.assertEqual(client.delete(item_path, headers=headers).status_code, 200)
            changed = client.put(address_path + "/" + str(saved_address["address_id"]),
                                 json=dict(address, is_default=True, address_detail="90 Nguyễn Văn Linh"), headers=headers)
            self.assertEqual(changed.status_code, 200, changed.text)
            detail = client.get("/api/v1/storefront/orders/" + order_code).json()
            self.assertEqual(detail["note"], order_payload["note"])
            receiver = detail["receiver"]
            self.assertEqual((receiver["province_id"], receiver["ward_id"]), (17, 10101))
            self.assertEqual(receiver["address"], "88 Nguyễn Văn Linh")
            self.assertEqual((receiver["ward"], receiver["province"]), ("Phường Hải Châu", "Đà Nẵng"))
            self.assertNotIn("district", receiver)


            cursor = self.database.cursor()
            try:
                cursor.execute("""
                    INSERT INTO dbo.VAN_DON (
                        MADH, DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU,
                        PHI_VAN_CHUYEN, TRANGTHAI
                    )
                    OUTPUT INSERTED.MAVD
                    VALUES (
                        ?, N'GHN', 'GHN-CUSTOMER-TRACK-001',
                        NULL,
                        15000, 'DANG_GIAO'
                    );
                """, order_code)
                shipment_id = int(cursor.fetchone()[0])
                cursor.execute("""
                    INSERT INTO dbo.LICH_SU_VAN_DON
                        (MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT)
                    VALUES
                        (?, 'DA_LAY_HANG', N'Đơn vị vận chuyển đã lấy hàng', N'Đà Nẵng'),
                        (?, 'DANG_GIAO', N'Đơn hàng đang trên đường giao', N'Hải Châu');
                """, shipment_id, shipment_id)
                self.database.commit()
            finally:
                cursor.close()

            customer_orders = client.get(
                f"/api/v1/storefront/orders?limit=1&offset=0&status=CHO_XAC_NHAN&keyword={order_code[:2]}"
            )
            self.assertEqual(customer_orders.status_code, 200, customer_orders.text)
            self.assertEqual(customer_orders.json()["total"], 1)
            self.assertEqual(customer_orders.json()["limit"], 1)
            self.assertEqual(customer_orders.json()["offset"], 0)
            customer_order = next(
                item for item in customer_orders.json()["items"]
                if item["order_code"] == order_code
            )

            second_page = client.get("/api/v1/storefront/orders?limit=1&offset=1")
            self.assertEqual(second_page.status_code, 200, second_page.text)
            self.assertEqual(second_page.json()["items"], [])
            self.assertEqual(second_page.json()["total"], 1)

            unmatched_status = client.get(
                "/api/v1/storefront/orders?status=NOT_A_STATUS"
            )
            self.assertEqual(unmatched_status.status_code, 422, unmatched_status.text)
            self.assertEqual(customer_order["channel"], "online")
            self.assertEqual(customer_order["carrier"], "GHN")
            self.assertEqual(customer_order["tracking_code"], "GHN-CUSTOMER-TRACK-001")
            self.assertEqual(customer_order["shipment_status"], "DANG_GIAO")
            self.assertIsNone(customer_order["tracking_url"])
            self.assertEqual(customer_order["line_count"], 1)
            self.assertNotIn("receiver", customer_order)
            self.assertEqual(client.post(endpoint + "/" + order_code + "/reorder", headers=headers).status_code, 404)

            customer_detail = client.get(f"/api/v1/storefront/orders/{order_code}")
            self.assertEqual(customer_detail.status_code, 200, customer_detail.text)
            line = customer_order["items"][0]
            self.assertEqual(line["product_code"], "CI-PROD")
            self.assertEqual(line, {key: customer_detail.json()["items"][0][key] for key in (
                "product_code", "name", "quantity", "unit_price", "line_total", "image_url", "publisher", "publication_year", "brand"
            )})
            tracking = customer_detail.json()["tracking"]
            self.assertEqual(tracking["carrier"], "GHN")
            self.assertEqual(tracking["tracking_code"], "GHN-CUSTOMER-TRACK-001")
            self.assertEqual(tracking["status"], "DANG_GIAO")
            self.assertEqual(len(tracking["history"]), 2)
            self.assertEqual(tracking["history"][-1]["status"], "DANG_GIAO")

            guest_lookup = client.post(
                "/api/v1/storefront/orders/lookup",
                json={"order_code": order_code, "receiver_phone": registration["phone"]},
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(guest_lookup.status_code, 200, guest_lookup.text)
            self.assertEqual(guest_lookup.json()["item"]["receiver"], receiver)
            self.assertEqual(
                guest_lookup.json()["item"]["tracking"]["tracking_code"],
                "GHN-CUSTOMER-TRACK-001",
            )

        with TestClient(app) as other_customer:
            session = other_customer.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            self._register_and_verify_customer(
                other_customer,
                {
                    "full_name": "Other Customer",
                    "email": "other-customer@example.test",
                    "phone": "0912345679",
                    "password": temporary_password(),
                },
                session.json()["csrf_token"],
            )
            other_order_list = other_customer.get(
                "/api/v1/storefront/orders?limit=1&offset=0"
            )
            self.assertEqual(other_order_list.status_code, 200, other_order_list.text)
            self.assertEqual(other_order_list.json()["items"], [])
            self.assertEqual(other_order_list.json()["total"], 0)

            forbidden_order = other_customer.get(
                f"/api/v1/storefront/orders/{order_code}"
            )
            self.assertEqual(forbidden_order.status_code, 404, forbidden_order.text)

        cursor = self.database.cursor()
        try:
            saved = cursor.execute("""
                SELECT A.MAKH, A.TENNGUOINHAN, A.DIACHI_CHI_TIET, A.MACDINH,
                       A.MATT, A.MAPX, A.TENTT, A.TENPX, dbo.fn_MoiTruongGHN()
                FROM dbo.vw_DiaChiKhachHang A
                INNER JOIN dbo.DON_HANG_ONLINE D ON D.MAKH = A.MAKH
                WHERE D.MADH = ? AND A.MAKH = ?;
            """, order_code, customer_code).fetchone()
            self.assertIsNotNone(saved)
            self.assertEqual(saved[0], customer_code)
            self.assertEqual(saved[1], "Checkout Address Buyer")
            self.assertEqual(saved[2], "90 Nguyễn Văn Linh")
            self.assertTrue(bool(saved[3]))
            self.assertEqual(tuple(saved[4:]), (17, 10101, "Đà Nẵng", "Phường Hải Châu", "staging"))
            order_snapshot = cursor.execute("""
                SELECT DG.MATT, DG.MAPX, DG.TENTT, DG.TENPX
                FROM dbo.DON_HANG_ONLINE D
                JOIN dbo.vw_DiaGioiDonHang DG ON DG.MAPX=D.MAPX
                WHERE MADH = ?;
            """, order_code).fetchone()
            self.assertEqual(tuple(order_snapshot), tuple(saved[4:8]))
        finally:
            cursor.close()


    def _run_customer_cancellation_scenario(self, app):
        from fastapi.testclient import TestClient

        registration = {
            "full_name": "COD Cancellation Buyer",
            "email": "cod-cancel@example.test",
            "phone": "0912345678",
            "password": temporary_password(),
        }
        checkout_payload = {
            "receiver_name": registration["full_name"],
            "receiver_phone": registration["phone"],
            "receiver_email": registration["email"],
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "99 Nguyễn Văn Linh",
            "payment_method": "COD",
        }

        with TestClient(app) as owner:
            session = owner.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            csrf = session.json()["csrf_token"]
            customer_code = self._register_and_verify_customer(owner, registration, csrf)
            csrf = self._current_storefront_csrf(owner)
            self.assertTrue(csrf)

            def place_cod_order(idempotency_key: str, address: str) -> str:
                added = owner.post(
                    "/api/v1/storefront/cart/items",
                    json={"product_code": "CI-PROD", "quantity": 1},
                    headers={"X-CSRF-Token": csrf},
                )
                self.assertEqual(added.status_code, 200, added.text)
                payload = dict(checkout_payload)
                payload["address_detail"] = address
                payload = self._quote(owner, csrf, payload)
                placed = owner.post(
                    "/api/v1/storefront/orders",
                    json=payload,
                    headers={
                        "X-CSRF-Token": csrf,
                        "Idempotency-Key": idempotency_key,
                    },
                )
                self.assertEqual(placed.status_code, 201, placed.text)
                return placed.json()["order_code"]

            eligible_order = place_cod_order(
                "ci-customer-cancel-eligible", "99 Nguyễn Văn Linh"
            )

            no_csrf = owner.post(
                f"/api/v1/storefront/orders/{eligible_order}/cancel"
            )
            self.assertEqual(no_csrf.status_code, 403, no_csrf.text)

            cancelled = owner.post(
                f"/api/v1/storefront/orders/{eligible_order}/cancel",
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            self.assertEqual(cancelled.json()["status"], "DA_HUY")
            self.assertEqual(cancelled.json()["payment_status"], "THAT_BAI")

            replay = owner.post(
                f"/api/v1/storefront/orders/{eligible_order}/cancel",
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(replay.status_code, 409, replay.text)

            detail = owner.get(f"/api/v1/storefront/orders/{eligible_order}")
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertEqual(detail.json()["status"], "DA_HUY")

            managed = place_cod_order("ci-manager-cancel-held", "101 Nguyễn Văn Linh")
            base = f"/api/v1/online-orders/{managed}"
            reason = "Nhà sách không còn đủ số lượng."
            calls = len(self.carrier.calls)
            with (TestClient(self._staff_app("ci_manager", "Quản lý")) as manager,
                  TestClient(self._staff_app("ci_warehouse", "Nhân viên kho")) as warehouse):
                self.assertEqual(warehouse.patch(base + "/status", json={"status": "DA_XAC_NHAN"}).status_code, 200)
                self.assertEqual(warehouse.post(base + "/cancel", json={"reason": reason}).status_code, 403)
                self.assertEqual(manager.post(base + "/cancel", json={"reason": "  "}).status_code, 422)
                self.assertEqual(manager.post(base + "/cancel", json={"reason": reason}).status_code, 200)
                self.assertEqual(manager.post(base + "/cancel", json={"reason": "Khác"}).status_code, 409)
                self.assertEqual(manager.post(base + "/reconcile",
                                              json={"action": "restock", "reference": "CI-HELD"}).status_code, 409)
            self.assertEqual(len(self.carrier.calls), calls)
            state = self.database.cursor().execute("""
                SELECT G.TRANGTHAI, P.TRANGTHAI,
                    (SELECT COUNT(*) FROM dbo.LICH_SU_DON_HANG H
                     WHERE H.MADH = G.MADH AND H.TRANGTHAI_MOI = 'DA_HUY'),
                    (SELECT COUNT(*) FROM dbo.vw_BienDongKho WHERE CHUNG_TU = G.MADH)
                FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.GIAO_DICH_THANH_TOAN P ON P.MADH = G.MADH
                WHERE G.MADH = ?;
            """, managed).fetchone()
            self.assertEqual(tuple(state), ("DA_GIAI_PHONG", "THAT_BAI", 1, 0))

            prepared_order = place_cod_order(
                "ci-customer-cancel-prepared", "100 Nguyễn Văn Linh"
            )

        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI = 'DANG_CHUAN_BI'
                WHERE MADH = ? AND MAKH = ?;
            """, prepared_order, customer_code)
            prepared = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.DON_HANG_ONLINE
                WHERE MADH = ? AND MAKH = ?;
            """, prepared_order, customer_code).fetchone()
            self.assertIsNotNone(prepared)
            self.assertEqual(prepared[0], "DANG_CHUAN_BI")
            self.database.commit()
        finally:
            cursor.close()

        with TestClient(app) as owner:
            session = owner.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            login = owner.post(
                "/api/v1/storefront/auth/login",
                json={"email": registration["email"], "password": registration["password"]},
                headers={"X-CSRF-Token": session.json()["csrf_token"]},
            )
            self.assertEqual(login.status_code, 200, login.text)
            csrf = self._current_storefront_csrf(owner)
            self.assertTrue(csrf)

            prepared_cancel = owner.post(
                f"/api/v1/storefront/orders/{prepared_order}/cancel",
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(prepared_cancel.status_code, 409, prepared_cancel.text)
            self.assertIn("kho chưa bắt đầu chuẩn bị", prepared_cancel.json()["detail"])
            # A new login has a different session key. Ownership must still grant access.
            public = owner.get(f"/api/v1/storefront/orders/{managed}")
            self.assertEqual(public.json()["cancellation_reason"], reason)
            self.assertNotIn("ci_manager", public.text)

        with TestClient(app) as guest:
            headers = {"X-CSRF-Token": self._current_storefront_csrf(guest)}
            self.assertEqual(guest.get(f"/api/v1/storefront/orders/{managed}").status_code, 404)
            lookup = "/api/v1/storefront/orders/lookup"
            wrong = guest.post(lookup, headers=headers, json={"order_code": managed, "receiver_phone": "0900009999"})
            self.assertEqual(wrong.status_code, 404)
            self.assertNotIn(reason, wrong.text)
            match = guest.post(lookup, headers=headers, json={"order_code": managed, "receiver_phone": registration["phone"]})
            self.assertEqual(match.json()["item"]["cancellation_reason"], reason)
            self.assertNotIn("ci_manager", match.text)

        with TestClient(app) as another_customer:
            session = another_customer.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            self._register_and_verify_customer(
                another_customer,
                {
                    "full_name": "Cancellation Other Buyer",
                    "email": "cod-cancel-other@example.test",
                    "phone": "0912345679",
                    "password": temporary_password(),
                },
                session.json()["csrf_token"],
            )
            csrf_other = self._current_storefront_csrf(another_customer)
            self.assertEqual(another_customer.get(f"/api/v1/storefront/orders/{managed}").status_code, 404)
            wrong_owner = another_customer.post(
                f"/api/v1/storefront/orders/{prepared_order}/cancel",
                headers={"X-CSRF-Token": csrf_other},
            )
            self.assertEqual(wrong_owner.status_code, 404, wrong_owner.text)

        cursor = self.database.cursor()
        try:
            order = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
                FROM dbo.DON_HANG_ONLINE
                WHERE MADH = ? AND MAKH = ?;
            """, eligible_order, customer_code).fetchone()
            self.assertIsNotNone(order)
            self.assertEqual(order[0], "DA_HUY")
            self.assertEqual(order[1], "THAT_BAI")

            payment = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MADH = ? AND PHUONG_THUC = 'COD';
            """, eligible_order).fetchone()
            self.assertEqual(payment[0], "THAT_BAI")

            hold = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIU_HANG_DON_HANG
                WHERE MADH = ? AND MASP = 'CI-PROD';
            """, eligible_order).fetchone()
            self.assertEqual(hold[0], "DA_GIAI_PHONG")

            history = cursor.execute("""
                SELECT TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT
                FROM dbo.LICH_SU_DON_HANG
                WHERE MADH = ? AND TRANGTHAI_MOI = 'DA_HUY';
            """, eligible_order).fetchone()
            self.assertIsNotNone(history)
            self.assertEqual(history[0], "CHO_XAC_NHAN")
            self.assertEqual(history[1], "DA_HUY")
            self.assertEqual(history[2], "KHACH_HANG")
            self.assertEqual(history[3], customer_code)

            prepared_state = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
                FROM dbo.DON_HANG_ONLINE
                WHERE MADH = ? AND MAKH = ?;
            """, prepared_order, customer_code).fetchone()
            self.assertIsNotNone(prepared_state)
            self.assertEqual(prepared_state[0], "DANG_CHUAN_BI")
            self.assertEqual(prepared_state[1], "COD_CHO_THU")
        finally:
            cursor.close()

        # The cancellation test order that was prepared is cleaned up so it
        # cannot keep a reservation in the remaining CI scenarios.
        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET TRANGTHAI = 'DA_HUY',
                    TRANGTHAI_THANH_TOAN = 'THAT_BAI',
                    NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
                WHERE MADH = ? AND MAKH = ?;
            """, prepared_order, customer_code)
            cursor.execute("""
                UPDATE dbo.GIAO_DICH_THANH_TOAN
                SET TRANGTHAI = 'THAT_BAI', NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
                WHERE MADH = ? AND PHUONG_THUC = 'COD'
                  AND TRANGTHAI = 'CHO_THANH_TOAN';
            """, prepared_order)
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET TRANGTHAI = 'DA_GIAI_PHONG', NGAYCAPNHAT = DATEADD(HOUR, 7, SYSUTCDATETIME())
                WHERE MADH = ? AND TRANGTHAI = 'DANG_GIU';
            """, prepared_order)
            self.database.commit()
        finally:
            cursor.close()


    @staticmethod
    def _staff_app(username: str, display_role: str):
        from types import SimpleNamespace
        from fastapi import FastAPI

        from backend.routes.online_orders import router as online_orders_router
        from backend.routes.overview import router as overview_router

        if username not in {"ci_warehouse", "ci_manager", "ci_manager_b", "admin"}:
            raise ValueError("Unexpected SQL test user.")

        staff_app = FastAPI()
        install_chat(staff_app)
        staff_app.include_router(online_orders_router)
        staff_app.include_router(overview_router)

        def override_authenticated_context():
            connection = connect("CSDLQLNHASACH", autocommit=False)
            cursor = connection.cursor()
            try:
                cursor.execute(f"EXECUTE AS USER = N'{username}';")
            finally:
                cursor.close()
            context = AuthenticatedContext(
                session_id=f"test-{username}",
                session={},
                db=SimpleNamespace(get_connection=lambda: connection),
                principal={
                    "user": {"username": username, "role": display_role},
                    "permissions": ["home", "products", "online_orders", "chat"],
                },
            )
            try:
                yield context
            finally:
                connection.close()

        staff_app.dependency_overrides[get_authenticated_context] = override_authenticated_context
        return staff_app

    def _check_cancelled_vnpay_refund(self, client, headers, order_code, payment_id, callback, *, paid_first):
        """A signed capture before or after staff cancellation, retries and competing confirmations."""
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from fastapi.testclient import TestClient

        base = f"/api/v1/online-orders/{order_code}"
        ipn = "/api/v1/storefront/payments/vnpay/ipn"
        polling = f"/api/v1/storefront/payments/{payment_id}"
        confirmation = {"action": "confirm_refund", "reference": "CI-REFUND-PRIVATE"}
        manager_app = self._staff_app("ci_manager", "Quản lý")
        with TestClient(manager_app) as manager:
            self.assertEqual(client.get(polling).json()["payment_status"], "CHO_THANH_TOAN")
            if paid_first:
                self.assertEqual(client.get(ipn, params=callback).json()["RspCode"], "00")
                self.assertEqual(client.get(polling).json()["payment_status"], "THANH_CONG")
            self.assertEqual(manager.patch(base + "/status", json={"status": "DA_HUY", "note": "CI-INTERNAL"}).status_code, 422)
            cancelled = manager.post(base + "/cancel", json={"reason": "  Sản phẩm tạm hết hàng.  "})
            self.assertEqual(cancelled.status_code, 200, cancelled.text)
            if not paid_first:
                self.assertEqual(client.get(polling).json()["payment_status"], "THAT_BAI")
                self.assertEqual(manager.post(base + "/reconcile", json=confirmation).status_code, 409)
                first = client.get(ipn, params=callback)
                self.assertEqual(first.json()["RspCode"], "00", first.text)
            self.assertEqual(manager.post(base + "/cancel", json={"reason": "Khác"}).status_code, 409)
            self.assertEqual(manager.post(base + "/reconcile", json=dict(confirmation, reference=" ")).status_code, 422)
            self.assertEqual(client.get(ipn, params=callback).json()["RspCode"], "02")
            self.assertEqual(client.get(polling).json()["payment_status"], "CHO_HOAN_TIEN")
            overview = manager.get("/api/v1/overview/orders").json()
            self.assertNotIn("alerts", overview)
            self.assertNotIn("DA_HUY", overview["counts"])
            refund_filter = {"queue": "refund", "keyword": order_code, "status": "DA_HUY"}
            refunds = manager.get("/api/v1/online-orders", params=refund_filter).json()
            self.assertEqual(refunds["total"], 1)
            self.assertEqual(refunds["items"][0]["order_code"], order_code)
            self.assertTrue(refunds["items"][0]["waiting_since"].endswith("+07:00"))
            self.assertIsNone(refunds["items"][0]["ghn_synced_at"])
            detail = manager.get(base).json()
            self.assertEqual(detail["header"]["status"], "DA_HUY")
            self.assertEqual(detail["payments"][0]["status"], "CHO_HOAN_TIEN")
            self.assertEqual(detail["payments"][0]["gateway_transaction"], callback["vnp_TransactionNo"])

        with TestClient(self._staff_app("ci_warehouse", "Nhân viên kho")) as warehouse:
            self.assertEqual(warehouse.post(base + "/reconcile", json=confirmation).status_code, 403)

        barrier = Barrier(2, timeout=15)
        def confirm(_):
            with TestClient(manager_app) as manager:
                barrier.wait()
                return manager.post(base + "/reconcile", json=confirmation).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(confirm, range(2))), [200, 409])
        self.assertEqual(client.get(ipn, params=callback).json()["RspCode"], "02")
        final = client.get(polling).json()
        self.assertEqual((final["status"], final["payment_status"]), ("refunded", "DA_HOAN_TIEN"))
        with TestClient(manager_app) as manager:
            self.assertEqual(manager.get("/api/v1/online-orders", params=refund_filter).json()["total"], 0)
            detail = manager.get(base).json()
            self.assertEqual(detail["header"]["status"], "DA_HUY")
            self.assertEqual(len(detail["payments"]), 1)
            self.assertEqual(sum(h["updated_by"] == "VNPAY" for h in detail["history"]), 0 if paid_first else 1)
            self.assertEqual(sum(confirmation["reference"] in (h["note"] or "") for h in detail["history"]), 1)

        # Keep the complete audit trail in Admin only, including for guest order lookup.
        lookup = client.post("/api/v1/storefront/orders/lookup", headers=headers,
                             json={"order_code": order_code, "receiver_phone": "0912345678"})
        self.assertEqual(lookup.status_code, 200, lookup.text)
        for result in (lookup, client.get(f"/api/v1/storefront/orders/{order_code}")):
            self.assertEqual(result.status_code, 200, result.text)
            self.assertIn("Sản phẩm tạm hết hàng.", result.text)
            for private in ("CI-INTERNAL", confirmation["reference"], callback["vnp_TransactionNo"], "ci_manager"):
                self.assertNotIn(private, result.text)
        public = lookup.json()["item"]
        self.assertEqual(public["payment_status"], "DA_HOAN_TIEN")
        self.assertEqual(public["cancellation_reason"], "Sản phẩm tạm hết hàng.")
        self.assertEqual([x["status"] for x in public["status_history"]], ["CHO_XAC_NHAN", "DA_HUY"])
        cursor = self.database.cursor()
        try:
            self.assertEqual(cursor.execute("""
                SELECT TRANGTHAI FROM dbo.GIU_HANG_DON_HANG WHERE MADH = ?;
            """, order_code).fetchone()[0], "DA_GIAI_PHONG")
        finally:
            cursor.close()

    def _run_vnpay_ipn_scenarios(self, app, stock_before):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlparse

        from fastapi.testclient import TestClient

        from backend.vnpay import sign

        environment = payment_environment()
        hash_secret = environment["BOOKSTORE_VNPAY_HASH_SECRET"]

        def checkout_and_notify(case: str, response_code: str, transaction_status: str):
            # Stop at the merchant's 302 response; do not follow to the external
            # storefront host, which is intentionally not served by this API-only app.
            with TestClient(app, follow_redirects=False) as client:
                session_response = client.get("/api/v1/storefront/session")
                self.assertEqual(session_response.status_code, 200, session_response.text)
                csrf = session_response.json()["csrf_token"]
                headers = {"X-CSRF-Token": csrf}
                self.assertEqual(client.get("/api/v1/storefront/cart").status_code, 200)

                added = client.post(
                    "/api/v1/storefront/cart/items",
                    json={"product_code": "CI-PROD", "quantity": 1},
                    headers=headers,
                )
                self.assertEqual(added.status_code, 200, added.text)

                payload = {
                    "receiver_name": f"VNPay {case}",
                    "receiver_phone": "0912345678",
                    "receiver_email": f"vnpay-{case.lower()}@example.test",
                    "province_id": 17,
                    "ward_id": 10101,
                    "address_detail": "456 Test Street",
                    "note": f"VNPay {case} callback integration",
                    "payment_method": "VNPAY",
                }
                headers = {**headers, "Idempotency-Key": f"ci-vnpay-{case.lower()}-001"}
                payload = self._quote(client, csrf, payload)
                order_response = client.post(
                    "/api/v1/storefront/orders",
                    json=payload,
                    headers=headers,
                )
                self.assertEqual(order_response.status_code, 201, order_response.text)
                order = order_response.json()
                self.assertIn("payment_url", order)
                payment_url = order["payment_url"]
                parsed_url = urlparse(payment_url)
                self.assertEqual(parsed_url.netloc, "sandbox.vnpayment.vn")
                query = {
                    key: values[0]
                    for key, values in parse_qs(parsed_url.query).items()
                }
                self.assertEqual(query["vnp_TmnCode"], environment["BOOKSTORE_VNPAY_TMN_CODE"])
                self.assertEqual(query["vnp_Version"], "2.1.0")
                self.assertNotIn("vnp_BankCode", query)
                payment_id = int(query["vnp_TxnRef"])

                # Sign the callback fields with the CI-only merchant secret.
                callback = dict(query)
                callback.pop("vnp_SecureHash", None)
                callback.pop("vnp_SecureHashType", None)
                callback.update({
                    "vnp_ResponseCode": response_code,
                    "vnp_TransactionStatus": transaction_status,
                    "vnp_TransactionNo": "0" if case.startswith("NOREF") else f"CI-{case}-TXN",
                })
                callback["vnp_SecureHash"] = sign(callback, hash_secret)

                # Simulate the browser returning from VNPay before the server IPN
                # arrives. Return must redirect to the Shop and preserve payment ID.
                return_response = client.get(
                    "/api/v1/storefront/payments/vnpay/return",
                    params=callback,
                )
                self.assertEqual(return_response.status_code, 302, return_response.text)
                return_location = urlparse(return_response.headers["location"])
                self.assertEqual(return_location.netloc, "bookhub.example.test")
                self.assertEqual(return_location.path, "/payment-result")
                return_query = parse_qs(return_location.query)
                expected_return_status = (
                    "success"
                    if response_code == "00" and transaction_status == "00"
                    else "failed"
                )
                self.assertEqual(return_query["payment"], [expected_return_status])
                self.assertEqual(return_query["transaction"], [str(payment_id)])

                if case in ("CANCELLED", "PAID_CANCEL"):
                    self._check_cancelled_vnpay_refund(client, headers, order["order_code"], payment_id, callback,
                                                       paid_first=case == "PAID_CANCEL")
                    return order["order_code"], payment_id

                if case == "SUCCESS":
                    bad_signature = dict(callback)
                    bad_signature["vnp_Amount"] = str(int(bad_signature["vnp_Amount"]) + 100)
                    bad_signature_response = client.get(
                        "/api/v1/storefront/payments/vnpay/ipn",
                        params=bad_signature,
                    )
                    self.assertEqual(bad_signature_response.status_code, 200)
                    self.assertEqual(bad_signature_response.json()["RspCode"], "97")

                    bad_amount = dict(callback)
                    bad_amount.pop("vnp_SecureHash")
                    bad_amount["vnp_Amount"] = str(int(bad_amount["vnp_Amount"]) + 100)
                    bad_amount["vnp_SecureHash"] = sign(bad_amount, hash_secret)
                    bad_amount_response = client.get(
                        "/api/v1/storefront/payments/vnpay/ipn",
                        params=bad_amount,
                    )
                    self.assertEqual(bad_amount_response.status_code, 200)
                    self.assertEqual(bad_amount_response.json()["RspCode"], "04")

                ipn_response = client.get(
                    "/api/v1/storefront/payments/vnpay/ipn",
                    params=callback,
                )
                self.assertEqual(ipn_response.status_code, 200, ipn_response.text)
                self.assertEqual(ipn_response.json()["RspCode"], "00", ipn_response.text)

                # The customer-facing polling endpoint reads server-confirmed DB state.
                status_response = client.get(
                    f"/api/v1/storefront/payments/{payment_id}"
                )
                self.assertEqual(status_response.status_code, 200, status_response.text)
                expected_status = "success" if response_code == "00" else "failed"
                self.assertEqual(status_response.json()["status"], expected_status)
                self.assertEqual(status_response.json()["order_code"], order["order_code"])

                if case == "SUCCESS":
                    # Signing in claims this guest purchase without retaining the guest key.
                    order_path = "/api/v1/storefront/orders/" + order["order_code"]
                    payment_path = f"/api/v1/storefront/payments/{payment_id}"
                    self.assertEqual(client.get(order_path).status_code, 200)
                    registration = {"full_name": "Payment owner", "email": "claim@example.test",
                                    "phone": "0912345790", "password": temporary_password()}
                    owner = self._register_and_verify_customer(client, registration, csrf)
                    self.assertEqual(tuple(self.database.cursor().execute(
                        "SELECT MAKH, SESSION_KEY FROM dbo.DON_HANG_ONLINE WHERE MADH=?",
                        order["order_code"]).fetchone()), (owner, None))
                    self.assertEqual(client.get(order_path).status_code, 200)
                    self.assertEqual(client.get(payment_path).json(), status_response.json())
                    with TestClient(app) as other:
                        self._current_storefront_csrf(other)
                        self.assertEqual(other.get(order_path).status_code, 404)
                        self.assertEqual(other.get(payment_path).status_code, 404)

                    duplicate = client.get(
                        "/api/v1/storefront/payments/vnpay/ipn",
                        params=callback,
                    )
                    self.assertEqual(duplicate.status_code, 200)
                    self.assertEqual(duplicate.json()["RspCode"], "02")

                return order["order_code"], payment_id

        with patch.dict(os.environ, environment, clear=False):
            success_order, success_payment = checkout_and_notify("SUCCESS", "00", "00")
            failure_order, failure_payment = checkout_and_notify("FAILURE", "24", "02")
            checkout_and_notify("CANCELLED", "00", "00")
            checkout_and_notify("PAID_CANCEL", "00", "00")
            for case in ("NOREF1", "NOREF2"):
                checkout_and_notify(case, "24", "02")

        cursor = self.database.cursor()
        try:
            payment = cursor.execute("""
                SELECT TRANGTHAI, MA_GIAO_DICH_NCC
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MATT = ?;
            """, success_payment).fetchone()
            self.assertEqual(payment[0], "THANH_CONG")
            self.assertEqual(payment[1], "CI-SUCCESS-TXN")
            self.assertEqual(tuple(cursor.execute("""
                SELECT MAHD, THAM_CHIEU FROM dbo.GIAO_DICH_THANH_TOAN WHERE MATT=?
            """, success_payment).fetchone()), (None, None))
            self.assertEqual(cursor.execute("""
                SELECT D.MADH FROM dbo.DON_HANG_ONLINE D
                JOIN dbo.GIAO_DICH_THANH_TOAN G ON G.MADH=D.MADH
                WHERE G.PHUONG_THUC='VNPAY' AND G.MATT=? AND G.MA_GIAO_DICH_NCC=?;
            """, success_payment, payment[1]).fetchone()[0], success_order)

            success_state = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
                FROM dbo.DON_HANG_ONLINE WHERE MADH = ?;
            """, success_order).fetchone()
            self.assertEqual(success_state[0], "CHO_XAC_NHAN")
            self.assertEqual(success_state[1], "THANH_CONG")

            success_hold = cursor.execute("""
                SELECT G.TRANGTHAI, D.HAN_GIU
                FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                WHERE G.MADH = ? AND G.MASP = 'CI-PROD';
            """, success_order).fetchone()
            self.assertEqual(success_hold[0], "DANG_GIU")
            self.assertIsNone(success_hold[1], "Paid stock must remain held until dispatch")

            failed_payment = cursor.execute("""
                SELECT TRANGTHAI, MA_GIAO_DICH_NCC
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MATT = ?;
            """, failure_payment).fetchone()
            self.assertEqual(failed_payment[0], "THAT_BAI")
            self.assertEqual(failed_payment[1], "CI-FAILURE-TXN")

            failure_state = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
                FROM dbo.DON_HANG_ONLINE WHERE MADH = ?;
            """, failure_order).fetchone()
            self.assertEqual(failure_state[0], "DA_HUY")
            self.assertEqual(failure_state[1], "THAT_BAI")

            failure_hold = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIU_HANG_DON_HANG
                WHERE MADH = ? AND MASP = 'CI-PROD';
            """, failure_order).fetchone()
            self.assertEqual(failure_hold[0], "DA_GIAI_PHONG")

            stock_after = int(cursor.execute(
                "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-PROD';"
            ).fetchone()[0])
            self.assertEqual(stock_after, stock_before, "VNPay callbacks must not deduct stock before staff fulfilment.")
        finally:
            cursor.close()


    def _run_expired_vnpay_replay_scenario(self, app):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlparse

        from fastapi.testclient import TestClient

        from backend.vnpay import sign

        environment = payment_environment()
        hash_secret = environment["BOOKSTORE_VNPAY_HASH_SECRET"]
        payload = {
            "receiver_name": "VNPay Expired Reservation",
            "receiver_phone": "0912345678",
            "receiver_email": "vnpay-expired-reservation@example.test",
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "Expired Reservation Street",
            "note": "Late IPN after reservation expiry",
            "payment_method": "VNPAY",
        }
        idempotency_key = "ci-vnpay-expired-replay-001"

        with patch.dict(os.environ, environment, clear=False):
            with TestClient(app, follow_redirects=False) as client:
                session_response = client.get("/api/v1/storefront/session")
                self.assertEqual(session_response.status_code, 200, session_response.text)
                csrf = session_response.json()["csrf_token"]
                headers = {
                    "X-CSRF-Token": csrf,
                    "Idempotency-Key": idempotency_key,
                }
                cart_response = client.get("/api/v1/storefront/cart")
                self.assertEqual(cart_response.status_code, 200, cart_response.text)
                add_response = client.post(
                    "/api/v1/storefront/cart/items",
                    json={"product_code": "CI-PROD", "quantity": 1},
                    headers={"X-CSRF-Token": csrf},
                )
                self.assertEqual(add_response.status_code, 200, add_response.text)

                payload = self._quote(client, csrf, payload)
                order_response = client.post(
                    "/api/v1/storefront/orders",
                    json=payload,
                    headers=headers,
                )
                self.assertEqual(order_response.status_code, 201, order_response.text)
                order = order_response.json()
                self.assertIn("payment_url", order)
                query = {
                    key: values[0]
                    for key, values in parse_qs(urlparse(order["payment_url"]).query).items()
                }
                payment_id = int(query["vnp_TxnRef"])
                callback = dict(query)
                callback.pop("vnp_SecureHash", None)
                callback.pop("vnp_SecureHashType", None)
                callback.update({
                    "vnp_ResponseCode": "00",
                    "vnp_TransactionStatus": "00",
                    "vnp_TransactionNo": "CI-EXPIRED-RESERVATION-TXN",
                })
                callback["vnp_SecureHash"] = sign(callback, hash_secret)

                safe_order_code = order["order_code"].replace("'", "''")
                execute_batches(self.database, f"""
                UPDATE dbo.DON_HANG_ONLINE
                SET HAN_GIU = DATEADD(minute, -1, DATEADD(HOUR, 7, SYSUTCDATETIME()))
                WHERE MADH = '{safe_order_code}';
                """, "expire VNPay reservation before idempotent replay")

                replay_response = client.post(
                    "/api/v1/storefront/orders",
                    json=payload,
                    headers=headers,
                )
                self.assertEqual(replay_response.status_code, 409, replay_response.text)
                self.assertNotIn("payment_url", replay_response.json())

                cursor = self.database.cursor()
                try:
                    expired_state = cursor.execute("""
                        SELECT D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                               P.TRANGTHAI, H.TRANGTHAI
                        FROM dbo.DON_HANG_ONLINE D
                        INNER JOIN dbo.GIAO_DICH_THANH_TOAN P ON P.MADH = D.MADH
                        INNER JOIN dbo.GIU_HANG_DON_HANG H ON H.MADH = D.MADH
                        WHERE D.MADH = ? AND P.MATT = ? AND H.MASP = 'CI-PROD';
                    """, order["order_code"], payment_id).fetchone()
                    self.assertIsNotNone(expired_state)
                    self.assertEqual(expired_state[0], "DA_HUY")
                    self.assertEqual(expired_state[1], "HET_HAN")
                    self.assertEqual(expired_state[2], "HET_HAN")
                    self.assertEqual(expired_state[3], "HET_HAN")
                finally:
                    cursor.close()

                ipn_response = client.get(
                    "/api/v1/storefront/payments/vnpay/ipn",
                    params=callback,
                )
                self.assertEqual(ipn_response.status_code, 200, ipn_response.text)
                self.assertEqual(ipn_response.json()["RspCode"], "00", ipn_response.text)

                final_state_response = client.get(
                    f"/api/v1/storefront/payments/{payment_id}"
                )
                self.assertEqual(final_state_response.status_code, 200, final_state_response.text)
                self.assertEqual(final_state_response.json()["status"], "processing")
                self.assertEqual(final_state_response.json()["payment_status"], "CHO_HOAN_TIEN")

                cursor = self.database.cursor()
                try:
                    final_state = cursor.execute("""
                        SELECT D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                               P.TRANGTHAI, P.MA_GIAO_DICH_NCC, H.TRANGTHAI
                        FROM dbo.DON_HANG_ONLINE D
                        INNER JOIN dbo.GIAO_DICH_THANH_TOAN P ON P.MADH = D.MADH
                        INNER JOIN dbo.GIU_HANG_DON_HANG H ON H.MADH = D.MADH
                        WHERE D.MADH = ? AND P.MATT = ? AND H.MASP = 'CI-PROD';
                    """, order["order_code"], payment_id).fetchone()
                    self.assertIsNotNone(final_state)
                    self.assertEqual(final_state[0], "DA_HUY")
                    self.assertEqual(final_state[1], "CHO_HOAN_TIEN")
                    self.assertEqual(final_state[2], "CHO_HOAN_TIEN")
                    self.assertEqual(final_state[3], "CI-EXPIRED-RESERVATION-TXN")
                    self.assertEqual(final_state[4], "HET_HAN")
                finally:
                    cursor.close()


    def _run_concurrent_checkout_scenario(self, app):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from fastapi.testclient import TestClient

        # This product has three units. Two independent carts each request two;
        # only one checkout should be able to reserve stock successfully.
        execute_batches(self.database, """
        INSERT INTO dbo.SAN_PHAM (
            MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE
        )
        VALUES ('CI-RACE', N'Concurrent checkout product', N'Quyển', 50000, 3, 0, 1);
        """, "seed concurrent checkout product")

        checkout_barrier = Barrier(2, timeout=20)

        def prepare_and_checkout(worker_number: int, sku: str = "CI-RACE"):
            with TestClient(app) as client:
                session_response = client.get("/api/v1/storefront/session")
                if session_response.status_code != 200:
                    return session_response
                csrf_token = session_response.json()["csrf_token"]
                headers = {"X-CSRF-Token": csrf_token}

                cart_response = client.get("/api/v1/storefront/cart")
                if cart_response.status_code != 200:
                    return cart_response

                add_response = client.post(
                    "/api/v1/storefront/cart/items",
                    json={"product_code": sku, "quantity": 2},
                    headers=headers,
                )
                if add_response.status_code != 200:
                    return add_response

                payload = {
                    "receiver_name": f"Concurrent Guest {worker_number}",
                    "receiver_phone": "0912345678",
                    "receiver_email": "",
                    "province_id": 17,
                    "ward_id": 10101,
                    "address_detail": f"{worker_number} Race Street",
                    "note": "Concurrent checkout integration test",
                    "payment_method": "COD",
                }
                payload = self._quote(client, csrf_token, payload)
                # Both shoppers must already have a quote before racing for the final units.
                checkout_barrier.wait()
                return client.post(
                    "/api/v1/storefront/orders",
                    json=payload,
                    headers={
                        **headers,
                        "Idempotency-Key": f"ci-race-order-{worker_number}",
                    },
                )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(prepare_and_checkout, worker_number)
                for worker_number in (1, 2)
            ]
            responses = [future.result(timeout=45) for future in futures]

        statuses = sorted(response.status_code for response in responses)
        self.assertEqual(statuses, [201, 409], [response.text for response in responses])
        successful = next(response for response in responses if response.status_code == 201)
        successful_order = successful.json()["order_code"]

        cursor = self.database.cursor()
        try:
            stock = int(cursor.execute(
                "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-RACE';"
            ).fetchone()[0])
            self.assertEqual(stock, 3, "Concurrent holds must not decrement physical stock.")

            active_reserved = cursor.execute("""
                SELECT COALESCE(SUM(C.SOLUONG), 0)
                FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=G.MADH AND C.MASP=G.MASP
                WHERE G.MASP = 'CI-RACE' AND G.TRANGTHAI = 'DANG_GIU'
                  AND D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME());
            """).fetchone()[0]
            self.assertEqual(int(active_reserved), 2)

            orders = cursor.execute("""
                SELECT COUNT(*)
                FROM dbo.CHI_TIET_DON_HANG_ONLINE
                WHERE MASP = 'CI-RACE';
            """).fetchone()[0]
            self.assertEqual(orders, 1)

            winning_hold = cursor.execute("""
                SELECT C.SOLUONG, G.TRANGTHAI
                FROM dbo.GIU_HANG_DON_HANG G
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=G.MADH AND C.MASP=G.MASP
                WHERE G.MADH = ? AND G.MASP = 'CI-RACE';
            """, successful_order).fetchone()
            self.assertIsNotNone(winning_hold)
            self.assertEqual(int(winning_hold[0]), 2)
            self.assertEqual(winning_hold[1], "DANG_GIU")
        finally:
            cursor.close()


        # Same last two units, one real POS procedure and one HTTP checkout.
        execute_batches(self.database, """
            INSERT dbo.SAN_PHAM (MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE)
            VALUES ('CI-MIXED', N'POS and Shop', N'Quyển', 50000, 2, 0, 1);
        """, "seed mixed race")
        checkout_barrier = Barrier(2, timeout=20)

        def counter_sale():
            db = connect("CSDLQLNHASACH", user="admin", password=self.admin_password)
            try:
                checkout_barrier.wait()
                db.cursor().execute("""
                    EXEC dbo.sp_TaoHoaDon @MANV='admin', @TIENKHACHDUA=100000,
                      @ChiTietJson=N'[{"product_code":"CI-MIXED","quantity":2,"price":50000,"vat":0}]';
                """).fetchone()
                return True
            except pyodbc.Error as exc:
                self.assertIn("51021", str(exc))
                return False
            finally:
                db.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            pos = executor.submit(counter_sale)
            shop = executor.submit(prepare_and_checkout, 3, "CI-MIXED")
            sold = pos.result(timeout=45)
            response = shop.result(timeout=45)
        self.assertEqual(response.status_code, 409 if sold else 201, response.text)
        row = self.database.cursor().execute("""
            SELECT SLTON, SL_KHA_DUNG FROM dbo.vw_ThongTinSanPham WHERE MASP='CI-MIXED';
        """).fetchone()
        self.assertEqual(tuple(row), (0 if sold else 2, 0))

    def _run_expired_hold_checkout_scenario(self, app):
        from fastapi.testclient import TestClient

        execute_batches(self.database, """
        INSERT INTO dbo.SAN_PHAM (
            MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE
        )
        VALUES ('CI-EXP', N'Expired hold product', N'Quyển', 25000, 2, 0, 1);
        """, "seed expired reservation product")

        def place_cod_order(label: str):
            with TestClient(app) as client:
                session_response = client.get("/api/v1/storefront/session")
                self.assertEqual(session_response.status_code, 200, session_response.text)
                csrf = session_response.json()["csrf_token"]
                headers = {"X-CSRF-Token": csrf}
                self.assertEqual(client.get("/api/v1/storefront/cart").status_code, 200)

                add_response = client.post(
                    "/api/v1/storefront/cart/items",
                    json={"product_code": "CI-EXP", "quantity": 2},
                    headers=headers,
                )
                self.assertEqual(add_response.status_code, 200, add_response.text)

                response = client.post(
                    "/api/v1/storefront/orders",
                    json=self._quote(client, csrf, {
                        "receiver_name": f"Expired Hold {label}",
                        "receiver_phone": "0912345678",
                        "receiver_email": f"expired-{label}@example.test",
                    "province_id": 17,
                    "ward_id": 10101,
                        "address_detail": f"{label} Expiry Street",
                        "note": "Expired hold release integration test",
                        "payment_method": "COD",
                    }),
                    headers={**headers, "Idempotency-Key": f"ci-expired-hold-{label}"},
                )
                return response

        first_response = place_cod_order("FIRST")
        self.assertEqual(first_response.status_code, 201, first_response.text)
        first_order = first_response.json()["order_code"]

        # Expire the first hold without changing its state. The next checkout must
        # mark it HET_HAN before calculating the available quantity.
        execute_batches(self.database, """
        UPDATE dbo.DON_HANG_ONLINE
        SET HAN_GIU = DATEADD(minute, -1, DATEADD(HOUR, 7, SYSUTCDATETIME()))
        WHERE MADH = '""" + first_order.replace("'", "''") + """';
        """, "expire first reservation")

        second_response = place_cod_order("SECOND")
        self.assertEqual(second_response.status_code, 201, second_response.text)
        second_order = second_response.json()["order_code"]

        cursor = self.database.cursor()
        try:
            first_hold = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIU_HANG_DON_HANG
                WHERE MADH = ? AND MASP = 'CI-EXP';
            """, first_order).fetchone()
            self.assertIsNotNone(first_hold)
            self.assertEqual(first_hold[0], "HET_HAN")

            second_hold = cursor.execute("""
                SELECT C.SOLUONG, G.TRANGTHAI, D.HAN_GIU
                FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=G.MADH AND C.MASP=G.MASP
                WHERE G.MADH = ? AND G.MASP = 'CI-EXP';
            """, second_order).fetchone()
            self.assertIsNotNone(second_hold)
            self.assertEqual(int(second_hold[0]), 2)
            self.assertEqual(second_hold[1], "DANG_GIU")
            self.assertGreater(second_hold[2], datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None))

            physical_stock = int(cursor.execute(
                "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-EXP';"
            ).fetchone()[0])
            self.assertEqual(physical_stock, 2)

            active_holds = int(cursor.execute("""
                SELECT COALESCE(SUM(C.SOLUONG), 0)
                FROM dbo.GIU_HANG_DON_HANG G JOIN dbo.DON_HANG_ONLINE D ON D.MADH = G.MADH
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=G.MADH AND C.MASP=G.MASP
                WHERE G.MASP = 'CI-EXP' AND G.TRANGTHAI = 'DANG_GIU'
                  AND D.HAN_GIU > DATEADD(HOUR, 7, SYSUTCDATETIME());
            """).fetchone()[0])
            self.assertEqual(active_holds, 2)
        finally:
            cursor.close()


    def _run_vnpay_expiry_worker_scenario(self, app):
        from unittest.mock import patch
        from urllib.parse import parse_qs, urlparse

        from fastapi.testclient import TestClient

        from backend.online_order_expiry import expire_unpaid_vnpay_orders
        from backend.vnpay import sign

        environment = payment_environment()
        hash_secret = environment["BOOKSTORE_VNPAY_HASH_SECRET"]
        payload = {
            "receiver_name": "VNPay Expiry Worker",
            "receiver_phone": "0912345678",
            "receiver_email": "vnpay-expiry-worker@example.test",
            "province_id": 17,
            "ward_id": 10101,
            "address_detail": "Expiry Worker Street",
            "note": "Scheduled VNPay timeout integration test",
            "payment_method": "VNPAY",
        }

        with patch.dict(os.environ, environment, clear=False):
            with TestClient(app, follow_redirects=False) as client:
                session_response = client.get("/api/v1/storefront/session")
                self.assertEqual(session_response.status_code, 200, session_response.text)
                csrf = session_response.json()["csrf_token"]
                self.assertEqual(client.get("/api/v1/storefront/cart").status_code, 200)

                add_response = client.post(
                    "/api/v1/storefront/cart/items",
                    json={"product_code": "CI-PROD", "quantity": 1},
                    headers={"X-CSRF-Token": csrf},
                )
                self.assertEqual(add_response.status_code, 200, add_response.text)

                payload = self._quote(client, csrf, payload)
                order_response = client.post(
                    "/api/v1/storefront/orders",
                    json=payload,
                    headers={
                        "X-CSRF-Token": csrf,
                        "Idempotency-Key": "ci-vnpay-expiry-worker-001",
                    },
                )
                self.assertEqual(order_response.status_code, 201, order_response.text)
                order = order_response.json()
                query = {
                    key: values[0]
                    for key, values in parse_qs(urlparse(order["payment_url"]).query).items()
                }
                payment_id = int(query["vnp_TxnRef"])

                callback = dict(query)
                callback.pop("vnp_SecureHash", None)
                callback.pop("vnp_SecureHashType", None)
                callback.update({
                    "vnp_ResponseCode": "00",
                    "vnp_TransactionStatus": "00",
                    "vnp_TransactionNo": "CI-WORKER-LATE-TXN",
                })
                callback["vnp_SecureHash"] = sign(callback, hash_secret)

                safe_order_code = order["order_code"].replace("'", "''")
                execute_batches(self.database, f"""
                UPDATE dbo.DON_HANG_ONLINE
                SET HAN_GIU = DATEADD(minute, -1, DATEADD(HOUR, 7, SYSUTCDATETIME()))
                WHERE MADH = '{safe_order_code}';
                """, "expire VNPay reservation for scheduled worker")

                def connect_as_store_api():
                    connection = connect("CSDLQLNHASACH", autocommit=False)
                    cursor = connection.cursor()
                    try:
                        cursor.execute("EXECUTE AS USER = N'ci_store_api';")
                    finally:
                        cursor.close()
                    return connection

                self.assertEqual(
                    expire_unpaid_vnpay_orders(connect_as_store_api, batch_size=10),
                    1,
                )
                self.assertEqual(
                    expire_unpaid_vnpay_orders(connect_as_store_api, batch_size=10),
                    0,
                )

                cursor = self.database.cursor()
                try:
                    expired_state = cursor.execute("""
                        SELECT D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                               P.TRANGTHAI, H.TRANGTHAI
                        FROM dbo.DON_HANG_ONLINE D
                        INNER JOIN dbo.GIAO_DICH_THANH_TOAN P ON P.MADH = D.MADH
                        INNER JOIN dbo.GIU_HANG_DON_HANG H ON H.MADH = D.MADH
                        WHERE D.MADH = ? AND P.MATT = ? AND H.MASP = 'CI-PROD';
                    """, order["order_code"], payment_id).fetchone()
                    self.assertIsNotNone(expired_state)
                    self.assertEqual(expired_state[0], "DA_HUY")
                    self.assertEqual(expired_state[1], "HET_HAN")
                    self.assertEqual(expired_state[2], "HET_HAN")
                    self.assertEqual(expired_state[3], "HET_HAN")
                finally:
                    cursor.close()

                late_ipn = client.get(
                    "/api/v1/storefront/payments/vnpay/ipn",
                    params=callback,
                )
                self.assertEqual(late_ipn.status_code, 200, late_ipn.text)
                self.assertEqual(late_ipn.json()["RspCode"], "00", late_ipn.text)
                payment_status = client.get(f"/api/v1/storefront/payments/{payment_id}")
                self.assertEqual(payment_status.status_code, 200, payment_status.text)
                self.assertEqual(payment_status.json()["status"], "processing")
                self.assertEqual(payment_status.json()["payment_status"], "CHO_HOAN_TIEN")

                cursor = self.database.cursor()
                try:
                    reconciled = cursor.execute("""
                        SELECT D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN,
                               P.TRANGTHAI, P.MA_GIAO_DICH_NCC, H.TRANGTHAI
                        FROM dbo.DON_HANG_ONLINE D
                        INNER JOIN dbo.GIAO_DICH_THANH_TOAN P ON P.MADH = D.MADH
                        INNER JOIN dbo.GIU_HANG_DON_HANG H ON H.MADH = D.MADH
                        WHERE D.MADH = ? AND P.MATT = ? AND H.MASP = 'CI-PROD';
                    """, order["order_code"], payment_id).fetchone()
                    self.assertEqual(reconciled[0], "DA_HUY")
                    self.assertEqual(reconciled[1], "CHO_HOAN_TIEN")
                    self.assertEqual(reconciled[2], "CHO_HOAN_TIEN")
                    self.assertEqual(reconciled[3], "CI-WORKER-LATE-TXN")
                    self.assertEqual(reconciled[4], "HET_HAN")
                finally:
                    cursor.close()


    def _run_staff_order_api_scenario(self, storefront_app, order_code: str):
        from fastapi.testclient import TestClient

        warehouse_app = self._staff_app("ci_warehouse", "Nhân viên kho")
        manager_app = self._staff_app("ci_manager", "Quản lý")

        stock_before_fulfilment = int(self.database.cursor().execute(
            "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-PROD';"
        ).fetchone()[0])

        with TestClient(warehouse_app) as warehouse:
            listing = warehouse.get("/api/v1/online-orders")
            self.assertEqual(listing.status_code, 200, listing.text)
            detail = warehouse.get(f"/api/v1/online-orders/{order_code}")
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertEqual(detail.json()["header"]["status"], "CHO_XAC_NHAN")
            created = datetime.fromisoformat(detail.json()["header"]["created_at"].replace("Z", "+00:00"))
            self.assertEqual(created.utcoffset(), timedelta(hours=7))
            local_date = created.astimezone(timezone(timedelta(hours=7))).date()
            for day, expected in ((local_date, 1), (local_date - timedelta(days=1), 0)):
                filtered = warehouse.get("/api/v1/online-orders", params={
                    "keyword": order_code, "start_date": day.isoformat(), "end_date": day.isoformat(),
                })
                self.assertEqual(filtered.status_code, 200, filtered.text)
                self.assertEqual(filtered.json()["total"], expected)
                self.assertEqual(len(filtered.json()["items"]), expected)

            for status in ("DA_XAC_NHAN", "DANG_CHUAN_BI"):
                response = warehouse.patch(
                    f"/api/v1/online-orders/{order_code}/status",
                    json={"status": status, "note": f"CI warehouse transition {status}"},
                )
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["status"], status)

            # Warehouse may prepare and dispatch, but cannot cancel or collect COD.
            cancel_denied = warehouse.post(
                f"/api/v1/online-orders/{order_code}/cancel",
                json={"reason": "must be manager-only"},
            )
            self.assertEqual(cancel_denied.status_code, 403, cancel_denied.text)
            cod_denied = warehouse.post(f"/api/v1/online-orders/{order_code}/cod-collected")
            self.assertEqual(cod_denied.status_code, 403, cod_denied.text)

        with TestClient(warehouse_app) as warehouse:
            base = f"/api/v1/online-orders/{order_code}"
            created_shipment = response.json()["shipment"]
            shipment_id = created_shipment["shipment_id"]
            tracking_code = created_shipment["tracking_code"]
            waiting = warehouse.get(base).json()
            self.assertEqual(waiting["header"]["status"], "DANG_CHUAN_BI")
            self.assertEqual(waiting["shipments"][0]["status"], "CHO_LAY_HANG")
            self.assertTrue(waiting["ghn"]["dispatched"])
            self.assertEqual(self.carrier.calls[-1][-1]["cod_amount"], 221800)
            self.assertEqual(warehouse.post(base + "/ghn?previous_shipment_id=0").status_code, 409)
            manual = warehouse.patch(base + f"/shipments/{shipment_id}/status", json={"status":"GIAO_THANH_CONG"})
            self.assertEqual(manual.status_code, 409, manual.text)
            self.assertEqual(warehouse.patch(base + f"/shipments/{shipment_id}",
                                             json={"shipping_fee":"1"}).status_code, 404)
            for status in ("picking", "picked", "storing", "delivering", "delivered"):
                self.carrier.status = status
                sync = warehouse.post(base + f"/ghn/{shipment_id}/sync")
                self.assertEqual(sync.status_code, 200, sync.text)
                self.assertTrue(sync.json()["updated"])
                expected = "DANG_CHUAN_BI" if status == "picking" else "DA_GIAO" if status == "delivered" else "DANG_GIAO"
                self.assertEqual(warehouse.get(base).json()["header"]["status"], expected)

            tracking_detail = warehouse.get(f"/api/v1/online-orders/{order_code}")
            self.assertEqual(tracking_detail.status_code, 200, tracking_detail.text)
            tracking_json = tracking_detail.json()
            self.assertEqual(tracking_json["header"]["status"], "DA_GIAO")
            self.assertEqual(len(tracking_json["shipments"]), 1)
            self.assertEqual(
                tracking_json["shipments"][0]["tracking_code"],
                tracking_code,
            )
            self.assertEqual(tracking_json["shipments"][0]["status"], "GIAO_THANH_CONG")
            self.assertEqual(len(tracking_json["shipments"][0]["history"]), 6)

        with TestClient(manager_app) as manager:
            delivered = manager.get(f"/api/v1/online-orders/{order_code}")
            self.assertEqual(delivered.status_code, 200, delivered.text)
            self.assertEqual(delivered.json()["header"]["status"], "DA_GIAO")

            collected = manager.post(f"/api/v1/online-orders/{order_code}/cod-collected")
            self.assertEqual(collected.status_code, 200, collected.text)
            self.assertEqual(collected.json()["payment_status"], "COD_DA_THU")

            completed = manager.patch(
                f"/api/v1/online-orders/{order_code}/status",
                json={"status": "DA_HOAN_TAT", "note": "Staff completion must be rejected"},
            )
            self.assertEqual(completed.status_code, 422, completed.text)

        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.VAN_DON
                SET NGAY_GIAO_THANH_CONG = DATEADD(hour, -25, DATEADD(HOUR, 7, SYSUTCDATETIME()))
                WHERE MADH = ? AND TRANGTHAI = 'GIAO_THANH_CONG';
            """, order_code)
            self.database.commit()
        finally:
            cursor.close()

        from backend.online_order_expiry import complete_delivered_online_orders

        completed_count = complete_delivered_online_orders(
            lambda: connect("CSDLQLNHASACH", autocommit=False)
        )
        self.assertEqual(completed_count, 1)
        second_sweep = complete_delivered_online_orders(
            lambda: connect("CSDLQLNHASACH", autocommit=False)
        )
        self.assertEqual(second_sweep, 0)

        cursor = self.database.cursor()
        try:
            order = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN, MANV_XULY
                FROM dbo.DON_HANG_ONLINE WHERE MADH = ?;
            """, order_code).fetchone()
            self.assertEqual(order[0], "DA_HOAN_TAT")
            self.assertEqual(order[1], "COD_DA_THU")
            self.assertEqual(order[2], "ci_manager")

            shipment = cursor.execute("""
                SELECT DON_VI_VAN_CHUYEN, MA_VAN_DON, TRANGTHAI,
                       NGAY_GIAO_THANH_CONG, PHI_VAN_CHUYEN
                FROM dbo.VAN_DON
                WHERE MADH = ?;
            """, order_code).fetchone()
            self.assertEqual(shipment[0], "GHN")
            self.assertEqual(shipment[1], tracking_code)
            self.assertEqual(shipment[2], "GIAO_THANH_CONG")
            self.assertIsNotNone(shipment[3])
            self.assertEqual(str(shipment[4]), "22500.00")

            shipment_events = int(cursor.execute("""
                SELECT COUNT_BIG(*)
                FROM dbo.LICH_SU_VAN_DON LV
                INNER JOIN dbo.VAN_DON VD ON VD.MAVD = LV.MAVD
                WHERE VD.MADH = ?;
            """, order_code).fetchone()[0])
            self.assertEqual(shipment_events, 6)

            order_delivery_event = cursor.execute("""
                SELECT TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT
                FROM dbo.LICH_SU_DON_HANG
                WHERE MADH = ? AND TRANGTHAI_MOI = 'DA_GIAO';
            """, order_code).fetchone()
            self.assertIsNotNone(order_delivery_event)
            self.assertEqual(order_delivery_event[0], "DANG_GIAO")
            self.assertEqual(order_delivery_event[1], "DA_GIAO")
            self.assertEqual(order_delivery_event[2], "HE_THONG")

            auto_completed_event = cursor.execute("""
                SELECT TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT
                FROM dbo.LICH_SU_DON_HANG
                WHERE MADH = ? AND NGUON_CAP_NHAT = 'HE_THONG'
                  AND NGUOI_CAP_NHAT = N'BOOKHUB_AUTO_COMPLETE';
            """, order_code).fetchone()
            self.assertIsNotNone(auto_completed_event)
            self.assertEqual(auto_completed_event[0], "DA_GIAO")
            self.assertEqual(auto_completed_event[1], "DA_HOAN_TAT")
            self.assertEqual(auto_completed_event[2], "HE_THONG")
            self.assertEqual(auto_completed_event[3], "BOOKHUB_AUTO_COMPLETE")

            hold = cursor.execute("""
                SELECT C.SOLUONG, G.TRANGTHAI
                FROM dbo.GIU_HANG_DON_HANG G
                JOIN dbo.CHI_TIET_DON_HANG_ONLINE C ON C.MADH=G.MADH AND C.MASP=G.MASP
                WHERE G.MADH = ? AND G.MASP = 'CI-PROD';
            """, order_code).fetchone()
            self.assertEqual(int(hold[0]), 2)
            self.assertEqual(hold[1], "DA_XUAT")

            payment = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MADH = ? AND PHUONG_THUC = 'COD';
            """, order_code).fetchone()
            self.assertEqual(payment[0], "THANH_CONG")

            stock_after_fulfilment = int(cursor.execute(
                "SELECT SLTON FROM dbo.SAN_PHAM WHERE MASP='CI-PROD';"
            ).fetchone()[0])
            self.assertEqual(stock_after_fulfilment, stock_before_fulfilment - 2)
        finally:
            cursor.close()

        # Cancelling an unpaid COD order must release stock and close its payment record.
        with TestClient(storefront_app) as store_client:
            session = store_client.get("/api/v1/storefront/session")
            self.assertEqual(session.status_code, 200, session.text)
            csrf = session.json()["csrf_token"]
            added = store_client.post(
                "/api/v1/storefront/cart/items",
                json={"product_code": "CI-PROD", "quantity": 1},
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(added.status_code, 200, added.text)
            payload = {
                "receiver_name": "Cancelled COD Buyer", "receiver_phone": "0912345678",
                "receiver_email": "", "province_id": 17, "ward_id": 10101,
                "address_detail": "Cancellation Street", "payment_method": "COD",
            }
            headers = {"X-CSRF-Token": csrf, "Idempotency-Key": "ci-cancel-cod-order"}

            def post_cod():
                return store_client.post("/api/v1/storefront/orders", json=payload, headers=headers)

            payload = self._quote(store_client, csrf, payload)
            checkout = post_cod()
            self.assertEqual(checkout.status_code, 201, checkout.text)
            cancelled_order = checkout.json()["order_code"]

            with TestClient(manager_app) as manager:
                cancellation = manager.post(
                    f"/api/v1/online-orders/{cancelled_order}/cancel",
                    json={"reason": "CI cancellation state test"},
                )
                self.assertEqual(cancellation.status_code, 200, cancellation.text)
            self.assertEqual(post_cod().status_code, 409)

            headers["Idempotency-Key"] = "ci-expired-cod-order"
            added = store_client.post("/api/v1/storefront/cart/items", headers=headers,
                                      json={"product_code": "CI-PROD", "quantity": 1})
            self.assertEqual(added.status_code, 200, added.text)
            payload = self._quote(store_client, csrf, payload)
            expiring = post_cod()
            self.assertEqual(expiring.status_code, 201, expiring.text)
            expired_order = expiring.json()["order_code"]
            cursor = self.database.cursor()
            try:
                cursor.execute("""
                    UPDATE dbo.DON_HANG_ONLINE SET HAN_GIU=DATEADD(minute,-1,DATEADD(HOUR, 7, SYSUTCDATETIME()))
                    WHERE MADH=?;
                """, expired_order)
                self.assertEqual(post_cod().status_code, 409)
                self.assertEqual(post_cod().status_code, 409)
                state = cursor.execute("""
                    SELECT D.TRANGTHAI, D.TRANGTHAI_THANH_TOAN, P.TRANGTHAI, G.TRANGTHAI
                    FROM dbo.DON_HANG_ONLINE D
                    JOIN dbo.GIAO_DICH_THANH_TOAN P ON P.MADH=D.MADH
                    JOIN dbo.GIU_HANG_DON_HANG G ON G.MADH=D.MADH WHERE D.MADH=?;
                """, expired_order).fetchone()
                self.assertEqual(tuple(state), ("DA_HUY", "HET_HAN", "HET_HAN", "HET_HAN"))
            finally:
                cursor.close()

        cursor = self.database.cursor()
        try:
            state = cursor.execute("""
                SELECT TRANGTHAI, TRANGTHAI_THANH_TOAN
                FROM dbo.DON_HANG_ONLINE WHERE MADH = ?;
            """, cancelled_order).fetchone()
            self.assertEqual(state[0], "DA_HUY")
            self.assertEqual(state[1], "THAT_BAI")

            transaction = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIAO_DICH_THANH_TOAN
                WHERE MADH = ? AND PHUONG_THUC = 'COD';
            """, cancelled_order).fetchone()
            self.assertEqual(transaction[0], "THAT_BAI")

            released = cursor.execute("""
                SELECT TRANGTHAI
                FROM dbo.GIU_HANG_DON_HANG
                WHERE MADH = ? AND MASP = 'CI-PROD';
            """, cancelled_order).fetchone()
            self.assertEqual(released[0], "DA_GIAI_PHONG")
        finally:
            cursor.close()

        execute_batches(self.database, """
        INSERT INTO dbo.SAN_PHAM (
            MASP, TENSP, DVT, GIABAN, SLTON, VAT, HIEN_THI_ONLINE
        )
        VALUES
            ('CI-DSP-A', N'Dispatch integrity A', N'Quyển', 20000, 5, 0, 1),
            ('CI-DSP-B', N'Dispatch integrity B', N'Quyển', 25000, 5, 0, 1);
        """, "seed dispatch integrity products")

        def place_dispatch_test_order(label: str) -> str:
            with TestClient(storefront_app) as store:
                session_response = store.get("/api/v1/storefront/session")
                self.assertEqual(session_response.status_code, 200, session_response.text)
                csrf = session_response.json()["csrf_token"]
                self.assertEqual(store.get("/api/v1/storefront/cart").status_code, 200)

                for product_code in ("CI-DSP-A", "CI-DSP-B"):
                    added = store.post(
                        "/api/v1/storefront/cart/items",
                        json={"product_code": product_code, "quantity": 1},
                        headers={"X-CSRF-Token": csrf},
                    )
                    self.assertEqual(added.status_code, 200, added.text)

                checkout_response = store.post(
                    "/api/v1/storefront/orders",
                    json=self._quote(store, csrf, {
                        "receiver_name": f"Dispatch integrity {label}",
                        "receiver_phone": "0912345678",
                        "receiver_email": f"dispatch-{label.lower()}@example.test",
                    "province_id": 17,
                    "ward_id": 10101,
                        "address_detail": f"Dispatch integrity {label}",
                        "payment_method": "COD",
                    }),
                    headers={
                        "X-CSRF-Token": csrf,
                        "Idempotency-Key": f"ci-dispatch-integrity-{label.lower()}",
                    },
                )
                self.assertEqual(checkout_response.status_code, 201, checkout_response.text)
                return checkout_response.json()["order_code"]

        def prepare_for_dispatch(test_order_code: str) -> None:
            with TestClient(warehouse_app) as warehouse:
                response = warehouse.patch(
                    f"/api/v1/online-orders/{test_order_code}/status", json={"status": "DA_XAC_NHAN"},
                )
                self.assertEqual(response.status_code, 200, response.text)

        def snapshot_dispatch_stock() -> dict[str, int]:
            cursor = self.database.cursor()
            try:
                rows = cursor.execute("""
                    SELECT MASP, SLTON
                    FROM dbo.SAN_PHAM
                    WHERE MASP IN ('CI-DSP-A', 'CI-DSP-B');
                """).fetchall()
                return {str(row[0]): int(row[1]) for row in rows}
            finally:
                cursor.close()

        def assert_dispatch_rejected_without_stock_change(
            test_order_code: str,
            reason: str,
            expected_message: str,
        ) -> None:
            before = snapshot_dispatch_stock()
            with TestClient(warehouse_app) as warehouse:
                response = warehouse.patch(
                    f"/api/v1/online-orders/{test_order_code}/status",
                    json={"status": "DANG_CHUAN_BI", "note": reason},
                )
            self.assertEqual(response.status_code, 409, response.text)
            self.assertIn(expected_message, response.json()["detail"])

            cursor = self.database.cursor()
            try:
                state = cursor.execute("""
                    SELECT TRANGTHAI
                    FROM dbo.DON_HANG_ONLINE
                    WHERE MADH = ?;
                """, test_order_code).fetchone()
                self.assertIsNotNone(state)
                self.assertEqual(state[0], "DA_XAC_NHAN")

                after = snapshot_dispatch_stock()
                self.assertEqual(after, before, "A rejected dispatch must not decrement any product stock.")
            finally:
                cursor.close()

        # A failed shipment is neither a second sale nor an automatic stock return.
        returned = place_dispatch_test_order("RETURN")
        prepare_for_dispatch(returned)
        base = f"/api/v1/online-orders/{returned}"
        before = snapshot_dispatch_stock()
        with TestClient(warehouse_app) as warehouse, TestClient(manager_app) as manager:
            dispatched = warehouse.patch(base + "/status", json={"status": "DANG_CHUAN_BI"})
            self.assertEqual(dispatched.status_code, 200, dispatched.text)
            out = snapshot_dispatch_stock()
            self.assertEqual(out, {key: value - 1 for key, value in before.items()})
            shipment_id = dispatched.json()["shipment"]["shipment_id"]
            for step in ("delivery_fail", "returned"):
                self.carrier.status = step
                result = warehouse.post(base + f"/ghn/{shipment_id}/sync")
                self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(warehouse.get(base).json()["header"]["status"], "YEU_CAU_HOAN_TRA")
            def pending_inspection():
                return manager.get("/api/v1/online-orders", params={"queue": "restock", "keyword": returned}).json()

            inspection = pending_inspection()
            self.assertEqual(inspection["total"], 1)
            self.assertEqual(inspection["items"][0]["line_count"], 2)
            since = inspection["items"][0]["waiting_since"]
            self.assertEqual(snapshot_dispatch_stock(), out)
            payload = {"action": "restock", "reference": "CI-INSPECT-1"}
            self.assertEqual(manager.post(base + "/reconcile", json={**payload, "action": "redeliver"}).status_code, 422)
            self.assertEqual(manager.post(base + "/reconcile", json=payload).status_code, 409)
            self.assertTrue(manager.get(base).json()["permissions"]["can_cancel"])
            closed = manager.post(base + "/cancel", json={"reason": "Hàng đã hoàn về.", "shipment_id": shipment_id})
            self.assertEqual(closed.status_code, 200, closed.text)
            self.assertEqual(closed.json()["status"], "DA_HUY")
            self.assertEqual(pending_inspection()["items"][0]["waiting_since"], since)
            self.assertEqual(warehouse.post(base + "/ghn?previous_shipment_id=0").status_code, 409)
            self.assertEqual(warehouse.post(base + "/ghn/recover").status_code, 409)
            self.assertEqual(manager.post(base + f"/ghn/{shipment_id}/redeliver").status_code, 422)
            self.assertEqual(snapshot_dispatch_stock(), out)
            self.assertEqual(warehouse.post(base + "/reconcile", json=payload).status_code, 403)
            checked = manager.post(base + "/reconcile", json=payload)
            self.assertEqual(checked.status_code, 200, checked.text)
            self.assertEqual(pending_inspection()["total"], 0)
            self.assertEqual(manager.post(base + "/reconcile", json=payload).status_code, 409)
            self.assertEqual(snapshot_dispatch_stock(), before)
            recorded = self.database.cursor().execute("""
                SELECT NGAY_NHAP_LAI FROM dbo.DON_HANG_ONLINE WHERE MADH = ?;
            """, returned).fetchone()[0]
            self.assertIsNotNone(recorded)
        movements = self.database.cursor().execute("""
            SELECT COUNT(*), SUM(SL_NHAP), SUM(SL_XUAT) FROM dbo.vw_BienDongKho WHERE CHUNG_TU = ?;
        """, returned).fetchone()
        self.assertEqual(tuple(movements), (4, 2, 2))

        # Every order line must have a matching reservation. A missing second
        # reservation must not disappear from an INNER JOIN and allow partial dispatch.
        missing_hold_order = place_dispatch_test_order("MISSING")
        prepare_for_dispatch(missing_hold_order)
        cursor = self.database.cursor()
        try:
            cursor.execute("""
                DELETE FROM dbo.GIU_HANG_DON_HANG
                WHERE MADH = ? AND MASP = 'CI-DSP-B';
            """, missing_hold_order)
        finally:
            cursor.close()
        assert_dispatch_rejected_without_stock_change(
            missing_hold_order,
            "CI missing second reservation",
            "giữ hàng",
        )

        # One released line blocks dispatch of the entire order.
        released_line_order = place_dispatch_test_order("RELEASED")
        prepare_for_dispatch(released_line_order)
        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.GIU_HANG_DON_HANG
                SET TRANGTHAI = 'DA_GIAI_PHONG'
                WHERE MADH = ? AND MASP = 'CI-DSP-B';
            """, released_line_order)
        finally:
            cursor.close()
        assert_dispatch_rejected_without_stock_change(
            released_line_order,
            "CI released line",
            "giữ hàng",
        )

        # A stale reservation cannot be dispatched even if its row still exists.
        expired_hold_order = place_dispatch_test_order("EXPIRED")
        prepare_for_dispatch(expired_hold_order)
        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.DON_HANG_ONLINE
                SET HAN_GIU = DATEADD(minute, -1, DATEADD(HOUR, 7, SYSUTCDATETIME()))
                WHERE MADH = ?;
            """, expired_hold_order)
        finally:
            cursor.close()
        assert_dispatch_rejected_without_stock_change(
            expired_hold_order,
            "CI expired order deadline",
            "giữ hàng",
        )

        # If any product is short, no preceding product may be decremented.
        insufficient_stock_order = place_dispatch_test_order("STOCK")
        prepare_for_dispatch(insufficient_stock_order)
        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.SAN_PHAM SET SLTON = 0 WHERE MASP = 'CI-DSP-B';
            """)
        finally:
            cursor.close()
        assert_dispatch_rejected_without_stock_change(
            insufficient_stock_order,
            "CI insufficient stock on second product",
            "Tồn kho sản phẩm CI-DSP-B không đủ",
        )
        cursor = self.database.cursor()
        try:
            cursor.execute("""
                UPDATE dbo.SAN_PHAM SET SLTON = 5 WHERE MASP = 'CI-DSP-B';
            """)
        finally:
            cursor.close()


if __name__ == "__main__":
    unittest.main()
