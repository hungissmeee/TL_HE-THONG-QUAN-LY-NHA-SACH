"""Exercise the legacy P1.3A layouts on fresh, isolated CI databases."""
from contextlib import closing


def check_upgrade(case, already_copied):
    from tests.sqlserver_integration import connect, execute_batches, execute_file

    name = "CSDLQLNHASACH_CI_SUPPORT_" + str(int(already_copied))
    rename = {"CSDLQLNHASACH": name}
    with closing(connect()) as db:
        def run(sql):
            return execute_batches(db, sql, name)

        def upgrade():
            return execute_file(db, "scripts/upgrade_p13a.sql", rename)

        execute_file(db, "database/script.sql", rename)
        # Reconstruct the two old foreign keys and the old per-order client key.
        run("""
            ALTER TABLE dbo.CHI_TIET_TRA_HANG_ONLINE DROP CONSTRAINT FK_CTTH_YC, FK_CTTH_SP, PK_CTTH_ONLINE;
            ALTER TABLE dbo.YEU_CAU_TRA_HANG_ONLINE DROP CONSTRAINT PK_YCTH_ONLINE;
            ALTER TABLE dbo.YEU_CAU_TRA_HANG_ONLINE ADD CONSTRAINT PK_YCTH_ONLINE PRIMARY KEY (MADH, MAYC);
            ALTER TABLE dbo.CHI_TIET_TRA_HANG_ONLINE ADD MADH VARCHAR(24) NOT NULL;
            GO
            ALTER TABLE dbo.CHI_TIET_TRA_HANG_ONLINE ADD
                CONSTRAINT PK_CTTH_ONLINE PRIMARY KEY (MADH, MAYC, MASP),
                CONSTRAINT FK_CTTH_YC FOREIGN KEY (MADH, MAYC) REFERENCES dbo.YEU_CAU_TRA_HANG_ONLINE(MADH, MAYC),
                CONSTRAINT FK_CTTH_DONG FOREIGN KEY (MADH, MASP) REFERENCES dbo.CHI_TIET_DON_HANG_ONLINE(MADH, MASP);
            CREATE TABLE dbo.TIN_NHAN_DON_ONLINE (
                MADH VARCHAR(24) NOT NULL REFERENCES dbo.DON_HANG_ONLINE(MADH),
                MATIN INT IDENTITY(1,1) NOT NULL, MANV VARCHAR(20) NULL REFERENCES dbo.NHAN_VIEN(MANV),
                KHOA_GUI CHAR(32) NOT NULL, NOI_DUNG NVARCHAR(1000) NOT NULL, NGAY_GUI DATETIME2(3) NOT NULL,
                PRIMARY KEY (MADH, MATIN), UNIQUE (MADH, KHOA_GUI)
            );
            INSERT dbo.KHACH_HANG (MAKH,HOTEN) VALUES ('KH1',N'An');
            INSERT dbo.PHIEN_BAN_TINH (MOI_TRUONG,PROVINCE_ID,TEN_TINH) VALUES ('staging',1,N'Tỉnh');
            INSERT dbo.PHIEN_BAN_PHUONG (PB_TINH_ID,WARD_ID,TEN_PHUONG) VALUES (1,2,N'Phường');
            INSERT dbo.DON_HANG_ONLINE (MADH,MAKH,TEN_NGUOI_NHAN,SDT_NGUOI_NHAN,PB_PHUONG_ID,DIA_CHI_GIAO_HANG)
                VALUES ('D1','KH1',N'An','0900000001',1,N'A'), ('D2','KH1',N'An','0900000001',1,N'B');
            INSERT dbo.TIN_NHAN_DON_ONLINE (MADH,MANV,KHOA_GUI,NOI_DUNG,NGAY_GUI)
                VALUES ('D1',NULL,'a',N'Hỏi  ','2026-01-01'), ('D2','admin','a',N'Đáp','2026-01-02');
            INSERT dbo.SAN_PHAM (MASP,TENSP,DVT,GIABAN,VAT) VALUES ('A',N'A',N'Cái',1,0), ('B',N'B',N'Cái',2,0);
            INSERT dbo.CHI_TIET_DON_HANG_ONLINE (MADH,MASP,TENSP_TAI_THOI_DIEM_DAT,DONGIA,VAT,SOLUONG)
                VALUES ('D1','A',N'A',1,0,3), ('D2','B',N'B',2,0,1);
            INSERT dbo.YEU_CAU_TRA_HANG_ONLINE (MADH,MANV_LAP,KENH,LY_DO,KHOA_GUI,DAU_VAN_TAY)
                VALUES ('D1','admin','CHAT',N'Lỗi','key','hash');
            INSERT dbo.CHI_TIET_TRA_HANG_ONLINE (MADH, MAYC, MASP, SOLUONG) VALUES ('D1',1,'A',2);
        """)
        if already_copied:
            run("""
                DROP INDEX UX_TIN_NHAN_HO_TRO_GUI ON dbo.TIN_NHAN_HO_TRO;
                DROP INDEX IX_TIN_NHAN_HO_TRO_KH ON dbo.TIN_NHAN_HO_TRO;
                ALTER TABLE dbo.TIN_NHAN_HO_TRO DROP CONSTRAINT PK_TIN_NHAN_HO_TRO;
                ALTER TABLE dbo.TIN_NHAN_HO_TRO ADD CONSTRAINT PK_TIN_NHAN_HO_TRO PRIMARY KEY (MAKH, MATIN);
                ALTER TABLE dbo.TIN_NHAN_HO_TRO ALTER COLUMN KHOA_GUI CHAR(32) NOT NULL;
                ALTER TABLE dbo.TIN_NHAN_HO_TRO ADD MADH_CU VARCHAR(24) NULL;
                GO
                CREATE UNIQUE INDEX UX_TIN_NHAN_HO_TRO_GUI ON dbo.TIN_NHAN_HO_TRO(MAKH,KHOA_GUI) WHERE MADH_CU IS NULL;
                INSERT dbo.TIN_NHAN_HO_TRO (MAKH,MANV,KHOA_GUI,NOI_DUNG,NGAY_GUI,MADH_CU)
                    SELECT 'KH1',MANV,KHOA_GUI,NOI_DUNG,NGAY_GUI,MADH FROM dbo.TIN_NHAN_DON_ONLINE ORDER BY MATIN;
                INSERT dbo.TIN_NHAN_HO_TRO (MAKH,KHOA_GUI,NOI_DUNG) VALUES ('KH1','a',N'Mới');
                UPDATE dbo.TIN_NHAN_HO_TRO SET NOI_DUNG=N'Hỏi' WHERE MATIN=1;
            """)
            with case.assertRaisesRegex(RuntimeError, "53538"):
                upgrade()
            case.assertEqual(run("SELECT MADH_CU FROM dbo.TIN_NHAN_HO_TRO WHERE MATIN=1")[0][0], "D1")
            run("UPDATE dbo.TIN_NHAN_HO_TRO SET NOI_DUNG=N'Hỏi  ' WHERE MATIN=1;")
        else:
            run("DROP TABLE dbo.TIN_NHAN_HO_TRO; UPDATE dbo.DON_HANG_ONLINE SET MAKH=NULL WHERE MADH='D1';")
            with case.assertRaisesRegex(RuntimeError, "53535"):
                upgrade()
            run("UPDATE dbo.DON_HANG_ONLINE SET MAKH='KH1' WHERE MADH='D1';")
        # A late failure must also roll back removal of the original table.
        run("""
            SET IDENTITY_INSERT dbo.YEU_CAU_TRA_HANG_ONLINE ON;
            INSERT dbo.YEU_CAU_TRA_HANG_ONLINE (MADH,MAYC,MANV_LAP,KENH,LY_DO,KHOA_GUI,DAU_VAN_TAY)
                VALUES ('D2',1,'admin','CHAT',N'Lỗi','other','hash');
            SET IDENTITY_INSERT dbo.YEU_CAU_TRA_HANG_ONLINE OFF;
        """)
        with case.assertRaisesRegex(RuntimeError, "53539"):
            upgrade()
        case.assertEqual(run("SELECT COUNT(*) FROM dbo.TIN_NHAN_DON_ONLINE")[0][0], 2)
        run("DELETE dbo.YEU_CAU_TRA_HANG_ONLINE WHERE MADH='D2';")
        case.assertEqual(tuple(upgrade()[0])[:2], (2, 1))
        execute_file(db, "database/sql_objects.sql", rename)
        case.assertEqual(tuple(upgrade()[0])[:2], (0, 0))
        case.assertEqual(tuple(run("""
            SELECT OBJECT_ID('dbo.TIN_NHAN_DON_ONLINE'), COL_LENGTH('dbo.TIN_NHAN_HO_TRO','MADH_CU'),
                COL_LENGTH('dbo.CHI_TIET_TRA_HANG_ONLINE','MADH')
        """)[0]), (None, None, None))
        rows = run("SELECT MAKH,MATIN,MANV,NOI_DUNG,RTRIM(KHOA_GUI) FROM dbo.TIN_NHAN_HO_TRO ORDER BY MATIN")
        expected = [('KH1', 1, None, 'Hỏi  ', None), ('KH1', 2, 'admin', 'Đáp', None)]
        if already_copied:
            expected.append(('KH1', 3, None, 'Mới', 'a'))
        case.assertEqual([tuple(r) for r in rows], expected)
        case.assertEqual(tuple(run("""
            SELECT Y.MADH,T.MAYC,T.MASP,T.SOLUONG FROM dbo.CHI_TIET_TRA_HANG_ONLINE T
            JOIN dbo.YEU_CAU_TRA_HANG_ONLINE Y ON T.MAYC=Y.MAYC
        """)[0]), ('D1', 1, 'A', 2))
        for number, statement in [
            ("51025", "INSERT dbo.CHI_TIET_TRA_HANG_ONLINE (MAYC,MASP,SOLUONG) VALUES (1,'B',1)"),
            ("51026", "UPDATE dbo.YEU_CAU_TRA_HANG_ONLINE SET MADH='D2' WHERE MAYC=1"),
            ("51027", "DELETE dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH='D1'"),
        ]:
            with case.assertRaisesRegex(RuntimeError, number):
                run(statement)
