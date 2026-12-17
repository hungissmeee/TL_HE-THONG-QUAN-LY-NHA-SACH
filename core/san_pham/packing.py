"""Số đo tùy chọn của từng đơn vị bán. Đọc một lần cho toàn bộ giỏ."""


def _installed(cursor):
    cursor.execute("SELECT OBJECT_ID(N'dbo.DONG_GOI_SAN_PHAM', N'U');")
    row = cursor.fetchone()
    return bool(row and row[0] is not None)


def read_packing(cursor, codes, *, lock=False):
    if not codes or not _installed(cursor):
        return {}
    placeholders = ",".join("?" for _ in codes)
    # Keep measurements, including absent rows, stable until checkout commits.
    hint = "WITH (HOLDLOCK)" if lock else ""
    cursor.execute(f"""
        SELECT MASP, KHOI_LUONG_G, DAI_MM, RONG_MM, CAO_MM
        FROM dbo.DONG_GOI_SAN_PHAM {hint}
        WHERE MASP IN ({placeholders});
    """, *codes)
    return {code: dict(weight_g=g, length_mm=length, width_mm=width, height_mm=height)
            for code, g, length, width, height in cursor.fetchall()}
