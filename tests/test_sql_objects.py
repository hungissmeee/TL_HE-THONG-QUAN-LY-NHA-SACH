"""Static contract tests for the SQL Server data-access migration."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
SQL_FILE = ROOT / "database" / "sql_objects.sql"
MIGRATION_FILE = (
    ROOT / "database" / "migrations" / "010_install_views_procedures_triggers.sql"
)
REPOSITORIES = (
    "core/hoa_don/repository.py",
    "core/phieu_nhap/repository.py",
    "core/doi_tra/repository.py",
    "core/ca_lam_viec/repository.py",
    "core/san_pham/repository.py",
    "core/nha_cung_cap/repository.py",
    "core/khuyen_mai/repository.py",
    "core/danh_muc/repository.py",
    "core/nhan_vien/repository.py",
    "core/bao_cao/repository.py",
)


def read_sql(path):
    return path.read_text(encoding="utf-8-sig")


class SqlServerObjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sql = read_sql(SQL_FILE)
        cls.repository_sources = {
            path: (ROOT / path).read_text(encoding="utf-8-sig")
            for path in REPOSITORIES
        }

    def test_expected_views_triggers_and_procedures_are_installed(self):
        views = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+VIEW\s+dbo\.(\w+)",
            self.sql,
            re.IGNORECASE,
        ))
        triggers = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+TRIGGER\s+dbo\.(\w+)",
            self.sql,
            re.IGNORECASE,
        ))
        procedures = set(re.findall(
            r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.(\w+)",
            self.sql,
            re.IGNORECASE,
        ))

        self.assertGreaterEqual(len(views), 7)
        self.assertEqual(len(triggers), 2)
        self.assertGreaterEqual(len(procedures), 20)
        self.assertIn("vw_ThongTinSanPham", views)
        self.assertIn("vw_DanhSachHoaDon", views)
        self.assertIn("vw_DanhSachPhieuNhap", views)
        self.assertIn("trg_CTHD_TruTonKho", triggers)
        self.assertIn("trg_CTDT_KiemTraSoLuongTra", triggers)
        self.assertIn("sp_TaoHoaDon", procedures)
        self.assertIn("sp_TaoPhieuNhap", procedures)
        self.assertIn("sp_TaoPhieuDoiTra", procedures)
        self.assertIn("sp_ThongKeDoanhThu", procedures)

    def test_every_repository_procedure_call_has_a_definition(self):
        procedures = {
            name.lower()
            for name in re.findall(
                r"CREATE\s+OR\s+ALTER\s+PROCEDURE\s+dbo\.(\w+)",
                self.sql,
                re.IGNORECASE,
            )
        }
        called = set()
        for source in self.repository_sources.values():
            called.update(
                name.lower()
                for name in re.findall(r"\bEXEC\s+dbo\.(\w+)", source, re.IGNORECASE)
            )
        self.assertTrue(called)
        self.assertEqual(called - procedures, set())

    def test_core_repositories_do_not_write_directly_to_business_tables(self):
        direct_dml = re.compile(
            r"\b(?:INSERT\s+INTO\s+dbo\.|UPDATE\s+dbo\.|"
            r"DELETE\s+FROM\s+dbo\.)",
            re.IGNORECASE,
        )
        for path, source in self.repository_sources.items():
            with self.subTest(path=path):
                self.assertIsNone(direct_dml.search(source))

    def test_inventory_triggers_enforce_stock_and_return_limits(self):
        stock_trigger = self.sql.split(
            "CREATE OR ALTER TRIGGER dbo.trg_CTHD_TruTonKho", 1
        )[1].split("\nGO", 1)[0]
        return_trigger = self.sql.split(
            "CREATE OR ALTER TRIGGER dbo.trg_CTDT_KiemTraSoLuongTra", 1
        )[1].split("\nGO", 1)[0]
        self.assertIn("SUM(SOLUONG)", stock_trigger)
        self.assertIn("SP.SLTON >= CT.SOLUONG", stock_trigger)
        self.assertIn("THROW", stock_trigger)
        self.assertIn("SOLUONG_DA_XU_LY", return_trigger)
        self.assertIn("R.SOLUONG_DA_XU_LY > HD.SOLUONG", return_trigger)
        self.assertIn("THROW", return_trigger)

    def test_procedure_only_write_permissions_are_enforced(self):
        self.assertIn(
            "REVOKE INSERT ON OBJECT::dbo.HOA_DON FROM rl_ThuNgan",
            self.sql,
        )
        self.assertIn(
            "REVOKE UPDATE ON OBJECT::dbo.SAN_PHAM (SLTON) FROM rl_ThuNgan",
            self.sql,
        )
        self.assertIn(
            "GRANT EXECUTE ON dbo.sp_TaoHoaDon TO rl_ThuNgan",
            self.sql,
        )
        self.assertIn(
            "GRANT EXECUTE ON dbo.sp_TaoPhieuNhap TO rl_NhanVienKho",
            self.sql,
        )

    def test_installation_script_and_migration_stay_identical(self):
        self.assertEqual(read_sql(SQL_FILE), read_sql(MIGRATION_FILE))


    @staticmethod
    def _procedure(sql, name):
        start = sql.index(f"CREATE OR ALTER PROCEDURE dbo.{name}")
        end = sql.index("\nGO", start)
        return sql[start:end]

    def test_document_codes_use_transaction_scoped_locks_before_row_locks(self):
        cases = {
            "sp_TaoHoaDon": "WITH (UPDLOCK, HOLDLOCK)",
            "sp_TaoPhieuNhap": "WITH (UPDLOCK, HOLDLOCK)",
            "sp_TaoPhieuDoiTra": "WITH (UPDLOCK, HOLDLOCK)",
        }
        for name, row_lock in cases.items():
            with self.subTest(procedure=name):
                source = self._procedure(self.sql, name)
                self.assertIn("sys.sp_getapplock", source)
                self.assertLess(source.index("sys.sp_getapplock"), source.index(row_lock))
                self.assertNotIn("TABLOCKX", source)
                self.assertIn("@LockOwner = 'Transaction'", source)

    def test_product_code_generation_does_not_take_a_table_exclusive_lock(self):
        source = self._procedure(self.sql, "sp_LuuSanPham")
        self.assertIn("sys.sp_getapplock", source)
        self.assertNotIn("TABLOCKX", source)
        self.assertLess(
            source.index("sys.sp_getapplock"),
            source.index("WHERE BARCODE = @BARCODE"),
        )

    def test_purchase_mutations_share_a_lock_before_the_import_header_lock(self):
        names = (
            "sp_TaoPhieuNhap",
            "sp_HuyPhieuNhap",
            "sp_SuaThongTinPhieuNhap",
            "sp_SuaChiTietPhieuNhap",
        )
        for name in names:
            with self.subTest(procedure=name):
                source = self._procedure(self.sql, name)
                self.assertIn("@Resource = N'CSDLQLNHASACH:PhieuNhap'", source)
                lock_pos = source.index("sys.sp_getapplock")
                row_pos = source.find("FROM dbo.PHIEU_NHAP WITH (UPDLOCK, HOLDLOCK)")
                self.assertGreaterEqual(row_pos, 0)
                self.assertLess(lock_pos, row_pos)

    def test_return_create_and_delete_share_one_lock(self):
        for name in ("sp_TaoPhieuDoiTra", "sp_XoaPhieuDoiTra"):
            with self.subTest(procedure=name):
                source = self._procedure(self.sql, name)
                self.assertIn("@Resource = N'CSDLQLNHASACH:PhieuDoiTra'", source)
                self.assertLess(
                    source.index("sys.sp_getapplock"),
                    source.find("FROM dbo.PHIEU_DOI_TRA WITH (UPDLOCK, HOLDLOCK)")
                    if "FROM dbo.PHIEU_DOI_TRA WITH (UPDLOCK, HOLDLOCK)" in source
                    else source.find("FROM dbo.HOA_DON HD WITH (UPDLOCK, HOLDLOCK)"),
                )

    def test_return_flags_are_validated_before_bit_conversion(self):
        source = self._procedure(self.sql, "sp_TaoPhieuDoiTra")
        validation = source.index("FROM OPENJSON(@ChiTietJson) AS Item")
        insert_items = source.index("INSERT INTO @Items", validation)
        validation_source = source[validation:insert_items]

        self.assertIn("[type] = 2", validation_source)
        self.assertIn("[value] IN (N'0', N'1')", validation_source)
        self.assertIn("CONDITION_COUNT", validation_source)
        self.assertIn("ACTION_COUNT", validation_source)
        self.assertLess(validation, insert_items)

    def test_shift_creation_allows_custom_and_overnight_hours(self):
        source = self._procedure(self.sql, "sp_TaoCa")
        self.assertIn("@SOCA IS NULL OR @SOCA NOT IN (1, 2, 3)", source)
        self.assertIn("@TGMO = @TGDONG", source)
        self.assertNotIn("@TGMO >= @TGDONG", source)

    def test_return_deletion_rejects_invalid_same_product_exchange_data(self):
        source = self._procedure(self.sql, "sp_XoaPhieuDoiTra")
        validation = source.index("HINH_THUC_XU_LY = 1")
        stock_reversal = source.index("UPDATE SP", validation)
        validation_source = source[validation:stock_reversal]
        self.assertIn("TINHTRANGHANG <> 0", validation_source)
        self.assertIn("THROW 51908", validation_source)

    def test_flexible_shift_time_migration_replaces_the_old_check_constraint(self):
        migration = ROOT / "database" / "migrations" / "011_allow_flexible_shift_times.sql"
        source = migration.read_text(encoding="utf-8-sig")
        self.assertIn("DROP CONSTRAINT CK_CA_LAM_VIEC_KHUNG_GIO_HOP_LE", source)
        self.assertIn("CHECK (TGMO <> TGDONG)", source)
        self.assertIn("DROP CONSTRAINT CK_CA_LAM_VIEC_SOCA_DUONG", source)
        self.assertIn("CHECK (SOCA BETWEEN 1 AND 3)", source)

    def test_product_save_serializes_new_and_existing_product_writes(self):
        source = self._procedure(self.sql, "sp_LuuSanPham")
        self.assertIn("@Resource = N'CSDLQLNHASACH:SanPham'", source)
        self.assertLess(
            source.index("sys.sp_getapplock"),
            source.index("IF @BARCODE IS NOT NULL AND EXISTS"),
        )
        self.assertNotIn("TABLOCKX", source)

    def test_sql_procedures_enforce_service_level_business_validation(self):
        invoice = self._procedure(self.sql, "sp_TaoHoaDon")
        purchase = self._procedure(self.sql, "sp_TaoPhieuNhap")
        product = self._procedure(self.sql, "sp_LuuSanPham")

        self.assertRegex(invoice, r"DONGIA\s*<=\s*0")
        self.assertIn(
            "NULLIF(LTRIM(RTRIM(@LOAIPHIEUNHAP)), N'') IS NULL",
            purchase,
        )
        self.assertIn("ISNULL(NXB.IS_DELETED, 0) = 0", product)
        self.assertIn("ISNULL(T.IS_DELETED, 0) = 1", product)
        self.assertIn("TTG.MASP = @MASP AND TTG.MATG = A.MATG", product)
        self.assertIn("TTL.MASP = @MASP AND TTL.MATL = G.MATL", product)
        self.assertIn("SPK.MASP = @MASP AND SPK.MATH = @MATH", product)

if __name__ == "__main__":
    unittest.main()
