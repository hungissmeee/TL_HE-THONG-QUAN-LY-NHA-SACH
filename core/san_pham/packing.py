"""Số đo tùy chọn của từng đơn vị bán. Đọc một lần cho toàn bộ giỏ."""


def packing_spec(weight, length, width, height):
    if all(value is None for value in (weight, length, width, height)):
        return None
    return dict(weight_g=weight, length_mm=length, width_mm=width, height_mm=height)


def _installed(cursor):
    cursor.execute("""
        SELECT COUNT(*) FROM sys.columns WHERE object_id = OBJECT_ID(N'dbo.SAN_PHAM')
          AND name IN (N'KHOI_LUONG_G', N'DAI_MM', N'RONG_MM', N'CAO_MM');
    """)
    row = cursor.fetchone()
    return bool(row and row[0] == 4)


def read_packing(cursor, codes, *, lock=False):
    if not codes or not _installed(cursor):
        return {}
    placeholders = ",".join("?" for _ in codes)
    # Keep the product measurements stable until checkout commits.
    hint = "WITH (HOLDLOCK)" if lock else ""
    cursor.execute(f"""
        SELECT MASP, KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM
        FROM dbo.SAN_PHAM {hint}
        WHERE MASP IN ({placeholders});
    """, *codes)
    return {code: spec for code, *values in cursor.fetchall()
            if (spec := packing_spec(*values)) is not None}
