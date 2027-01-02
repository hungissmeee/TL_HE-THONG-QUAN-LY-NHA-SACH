"""Đọc danh mục và tồn khả dụng trong cùng giao dịch với giỏ hàng hoặc đơn hàng."""

import hashlib
import json
from collections.abc import Iterable
from decimal import Decimal

from backend.online_time import as_vietnam_time
from backend.product_groups import SHOP_GROUPS
from backend.product_urls import build_product_url


# Chỉ ghép các đoạn SQL cố định. Tham số tìm kiếm và mã sản phẩm luôn qua ODBC.
_ACTIVE_HOLDS = """
    LEFT JOIN dbo.vw_SoLuongGiuOnline H ON H.MASP = SP.MASP
"""
_OFFER = "LEFT JOIN dbo.vw_GiaKhuyenMaiShop F ON F.MASP=SP.MASP"
_PRICE = "COALESCE(F.GIA,SP.GIABAN)"

# Chỉ đếm số lượng đã giao, đã thu tiền của đúng phiên bản và chương trình trên kệ Flash Sale.
_FLASH_SOLD = """
    , (SELECT COALESCE(SUM(CONVERT(bigint, CT.SOLUONG)), 0)
       FROM dbo.CHI_TIET_DON_HANG_ONLINE CT
       JOIN dbo.DON_HANG_ONLINE D ON D.MADH=CT.MADH
       WHERE CT.MAKM_SP=C.MAKM AND CT.MASP=C.MASP
         AND D.TRANGTHAI IN ('DA_GIAO','DA_HOAN_TAT')
         AND D.TRANGTHAI_THANH_TOAN IN ('THANH_CONG','COD_DA_THU')
         AND NOT EXISTS (SELECT 1 FROM dbo.BIEN_BAN_TRA_ONLINE B WHERE B.MADH=D.MADH)
         AND NOT EXISTS (SELECT 1 FROM dbo.HOAN_TIEN_ONLINE H WHERE H.MADH=D.MADH)
      ) AS SL_DA_BAN
"""


def _highlights(row, index):
    if len(row) <= index + 1:
        return {}
    return {"trending": bool(row[index]), "best_seller": bool(row[index + 1])}


def _offer_fields(row, index):
    if len(row) <= index or not row[index]:
        return {}
    return {"makm": row[index], "original_price": row[index+1],
            "flash_rate": row[index+2], "flash_end": as_vietnam_time(row[index+3]),
            "offer_scope": row[index+4] if len(row) > index+4 else "flash"}


_AVAILABLE = "SP.SLTON - COALESCE(H.GIU, 0)"
_PRODUCT_JOINS = """
    LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
    LEFT JOIN dbo.NHA_XUAT_BAN NXB ON NXB.MANXB = S.MANXB
    LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
    LEFT JOIN dbo.THUONG_HIEU TH ON TH.MATH = SPK.MATH
"""
_AUTHOR_NAMES = """
    (SELECT STRING_AGG(TG.TENTG, N', ') WITHIN GROUP (ORDER BY TG.TENTG)
     FROM dbo.THUOC_TG TTG
     INNER JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
     WHERE TTG.MASP = SP.MASP)
"""
_GENRE_NAMES = """
    (SELECT STRING_AGG(TL.TENTL, N', ') WITHIN GROUP (ORDER BY TL.TENTL)
     FROM dbo.THUOC_TL TTL
     INNER JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
     WHERE TTL.MASP = SP.MASP)
"""
_CATEGORIES = """
    OUTER APPLY (
        SELECT STRING_AGG(DM.TENDMS, N', ') WITHIN GROUP (ORDER BY DM.TENDMS) AS TENDMS
        FROM dbo.THUOC_DMS TD
        INNER JOIN dbo.DANH_MUC_SACH DM ON DM.MADMS = TD.MADMS
        WHERE TD.MASP = SP.MASP
    ) DMS
"""
_PRIMARY_IMAGE = """
    OUTER APPLY (
        SELECT TOP (1) URL_ANH
        FROM dbo.ANH_SAN_PHAM
        WHERE MASP = SP.MASP
        ORDER BY LA_ANH_DAI_DIEN DESC, THUTU, MAANH
    ) A
"""
_PRODUCT_TYPE = """
    CASE WHEN S.MASP IS NOT NULL THEN N'Sách'
         WHEN SPK.MASP IS NOT NULL THEN N'Sản phẩm khác'
         ELSE N'Chưa phân loại' END
"""


def product_covers(cursor, codes, *, public):
    if not codes or len(codes) > 100 or any(not code or len(code) > 20 for code in codes):
        raise ValueError("Danh sách mã sản phẩm không hợp lệ.")
    visibility = "AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0" if public else ""
    cursor.execute(f"""
        SELECT SP.MASP, A.URL_ANH
        FROM dbo.SAN_PHAM SP
        {_PRIMARY_IMAGE}
        WHERE SP.IS_DELETED = 0 {visibility}
          AND SP.MASP IN (SELECT MASP FROM OPENJSON(?) WITH (MASP VARCHAR(20) '$'))
    """, json.dumps(codes))
    return {"items": [{"product_code": code, "image_url": url} for code, url in cursor.fetchall()]}


def available_stock(cursor, product_code: str) -> int | None:
    """Trả về None nếu sản phẩm không còn bán online."""
    cursor.execute(f"""
        SELECT {_AVAILABLE}
        FROM dbo.SAN_PHAM SP
        {_ACTIVE_HOLDS}
        WHERE SP.MASP = ? AND SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0;
    """, product_code)
    row = cursor.fetchone()
    return None if row is None else max(0, int(row[0]))


def checkout_products(cursor, product_codes: list[str]) -> dict:
    """Giữ khóa cập nhật sản phẩm trong giao dịch đặt hàng."""
    if not product_codes:
        return {}
    placeholders = ",".join("?" for _ in product_codes)
    cursor.execute(f"""
        SELECT SP.MASP, SP.TENSP, {_PRICE}, SP.VAT, {_AVAILABLE} AS SL_KHA_DUNG,
               F.MAKM, SP.GIABAN
        FROM dbo.SAN_PHAM SP WITH (UPDLOCK, HOLDLOCK)
        LEFT JOIN dbo.vw_GiaKhuyenMaiShop F WITH (HOLDLOCK) ON F.MASP=SP.MASP
        {_ACTIVE_HOLDS}
        WHERE SP.MASP IN ({placeholders})
          AND SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0
        ORDER BY SP.MASP;
    """, *product_codes)
    return {str(row[0]): row for row in cursor.fetchall()}


def cart_revision(cart_id: int, lines: Iterable[tuple[str, int, Decimal]]) -> str:
    """Identify the quoted basket independently of display order and current availability."""
    items = sorted((code, quantity, format(price, ".2f")) for code, quantity, price in lines)
    quote = json.dumps([cart_id, items], separators=(",", ":"))
    return hashlib.sha256(quote.encode("utf-8")).hexdigest()


def cart_payload(cursor, cart_id: int) -> dict:
    cursor.execute(f"""
        SELECT
            CT.MASP, SP.TENSP, {_PRICE}, SP.VAT,
            CT.SOLUONG, A.URL_ANH,
            CASE WHEN SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0
                 THEN {_AVAILABLE} ELSE 0 END AS SL_KHA_DUNG,
            S.ISBN, S.NAMXB, NXB.TENNXB,
            {_AUTHOR_NAMES} AS AUTHORS,
            {_GENRE_NAMES} AS GENRES,
            TH.TENTH, TH.XUATXU, SPK.NGAYSX,
            CASE WHEN M.MANHOM IS NULL THEN SP.MO_TA ELSE N.MO_TA END,
            F.MAKM, SP.GIABAN, F.TYLEGIAM, F.NGAYKT, F.PHAM_VI
        FROM dbo.CHI_TIET_GIO_HANG CT
        INNER JOIN dbo.SAN_PHAM SP ON SP.MASP = CT.MASP
        {_OFFER}
        LEFT JOIN dbo.THANH_VIEN_NHOM M ON M.MASP=SP.MASP
        LEFT JOIN dbo.NHOM_SAN_PHAM N ON N.MANHOM=M.MANHOM
        {_PRODUCT_JOINS}
        {_PRIMARY_IMAGE}
        {_ACTIVE_HOLDS}
        WHERE CT.MAGH = ?
        ORDER BY dbo.fn_KhoaSapXepTuNhien(SP.TENSP) COLLATE Vietnamese_CI_AS, SP.MASP;
    """, cart_id)
    items = []
    total = Decimal("0")
    for row in cursor.fetchall():
        line_total = Decimal(str(row[2])) * int(row[4])
        total += line_total
        items.append({
            "product_code": row[0],
            "name": row[1],
            "url": build_product_url(row[0], row[1]),
            "unit_price": row[2],
            "vat": row[3],
            "quantity": int(row[4]),
            "image_url": row[5],
            "available_quantity": max(0, int(row[6] or 0)),
            "line_total": line_total,
            "isbn": row[7],
            "publication_year": row[8],
            "publisher": row[9],
            "authors": row[10],
            "genre_names": row[11],
            "brand": row[12],
            "brand_origin": row[13],
            "manufactured_at": row[14],
            "description": row[15],
            **_offer_fields(row, 16),
        })
    return {
        "cart_id": cart_id, "items": items, "subtotal": total,
        "revision": cart_revision(cart_id, (
            (item["product_code"], item["quantity"], Decimal(str(item["unit_price"]))) for item in items
        )),
        # A cart has no destination. Only a signed GHN quote can provide these amounts.
        "shipping_fee": None, "total": None,
        "item_count": sum(x["quantity"] for x in items),
    }


def _counts(rows) -> list[dict]:
    return [
        {"code": code, "name": name, "product_count": int(count)}
        for code, name, count in rows
    ]


def list_genres(cursor) -> dict:
    cursor.execute(f"""
        WITH {SHOP_GROUPS}
        SELECT
            TL.MATL,
            TL.TENTL,
            COUNT(DISTINCT COALESCE(B.DAI_DIEN, SP.MASP)) AS PRODUCT_COUNT
        FROM dbo.THE_LOAI TL
        LEFT JOIN dbo.THUOC_TL TTL
            ON TTL.MATL = TL.MATL
        LEFT JOIN dbo.SAN_PHAM SP
            ON SP.MASP = TTL.MASP
           AND SP.IS_DELETED = 0
           AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0
        LEFT JOIN ProductGroups B ON B.MASP = SP.MASP
        WHERE ISNULL(TL.IS_DELETED, 0) = 0
        GROUP BY TL.MATL, TL.TENTL
        ORDER BY TL.TENTL, TL.MATL;
    """)
    genres = _counts(cursor.fetchall())

    cursor.execute(f"""
        WITH {SHOP_GROUPS}
        SELECT
            CASE WHEN S.MASP IS NOT NULL THEN 'book' ELSE 'other' END AS PRODUCT_TYPE,
            CASE WHEN S.MASP IS NOT NULL THEN N'Sách' ELSE N'Sản phẩm khác' END AS TYPE_NAME,
            COUNT_BIG(DISTINCT COALESCE(B.DAI_DIEN, SP.MASP)) AS PRODUCT_COUNT
        FROM dbo.SAN_PHAM SP
        LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
        LEFT JOIN dbo.SAN_PHAM_KHAC SPK ON SPK.MASP = SP.MASP
        LEFT JOIN ProductGroups B ON B.MASP = SP.MASP
        WHERE SP.IS_DELETED = 0
          AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0
          AND (S.MASP IS NOT NULL OR SPK.MASP IS NOT NULL)
        GROUP BY
            CASE WHEN S.MASP IS NOT NULL THEN 'book' ELSE 'other' END,
            CASE WHEN S.MASP IS NOT NULL THEN N'Sách' ELSE N'Sản phẩm khác' END
        ORDER BY PRODUCT_TYPE;
    """)
    product_types = _counts(cursor.fetchall())

    # Chỉ cung cấp các lựa chọn gắn với sản phẩm trên Shop, độc lập với trang hiện tại.
    cursor.execute("""
        WITH Visible AS (
            SELECT MASP FROM dbo.SAN_PHAM
            WHERE IS_DELETED = 0 AND HIEN_THI_ONLINE = 1 AND GIABAN > 0
        )
        SELECT DISTINCT 'categories' AS KIND, D.MADMS AS CODE, D.TENDMS AS LABEL
        FROM Visible V JOIN dbo.THUOC_DMS T ON T.MASP = V.MASP
        JOIN dbo.DANH_MUC_SACH D ON D.MADMS = T.MADMS
        UNION ALL
        SELECT DISTINCT 'publishers', N.MANXB, N.TENNXB
        FROM Visible V JOIN dbo.SACH S ON S.MASP = V.MASP
        JOIN dbo.NHA_XUAT_BAN N ON N.MANXB = S.MANXB AND N.IS_DELETED = 0
        UNION ALL
        SELECT DISTINCT 'brands', H.MATH, H.TENTH
        FROM Visible V JOIN dbo.SAN_PHAM_KHAC K ON K.MASP = V.MASP
        JOIN dbo.THUONG_HIEU H ON H.MATH = K.MATH AND H.IS_DELETED = 0
        UNION ALL
        SELECT DISTINCT 'origins', TRIM(H.XUATXU), TRIM(H.XUATXU)
        FROM Visible V JOIN dbo.SAN_PHAM_KHAC K ON K.MASP = V.MASP
        JOIN dbo.THUONG_HIEU H ON H.MATH = K.MATH AND H.IS_DELETED = 0
        WHERE NULLIF(TRIM(H.XUATXU), N'') IS NOT NULL
        ORDER BY KIND, LABEL, CODE;
    """)
    choices = {"categories": [], "publishers": [], "brands": [], "origins": []}
    for kind, code, name in cursor.fetchall():
        choices[kind].append({"code": code, "name": name})
    return {"items": genres, "product_types": product_types, **choices}


def list_products(cursor, *, keyword, genre, product_type, sort, limit, offset,
                  min_price=None, max_price=None, in_stock=False, flash_only=False,
                  trending=False, best_seller=False, author="", publisher="", brand="", year=None,
                  category="", publisher_code="", brand_code="", origin="", min_discount=None, year_from=None) -> dict:
    conditions, params = [], []
    # F only contains active offers with a lower selling price. Zero means any discount.
    for column, value in ((f"{_PRICE} >= ?", min_price), (f"{_PRICE} <= ?", max_price),
                          ("S.NAMXB = ?", year), ("S.NAMXB >= ?", year_from), ("F.TYLEGIAM >= ?", min_discount)):
        if value is not None:
            conditions.append(column)
            params.append(value)
    if in_stock:
        conditions.append(f"{_AVAILABLE}>0")
    if flash_only:
        conditions.append("F.PHAM_VI='flash'")
    if origin.strip():
        conditions.append("TH.IS_DELETED=0 AND TRIM(TH.XUATXU) = ?")
        params.append(origin.strip())
    if category.strip():
        conditions.append("EXISTS (SELECT 1 FROM dbo.THUOC_DMS TD WHERE TD.MASP=SP.MASP AND TD.MADMS=?)")
        params.append(category.strip())
    for column, code in (("S.MANXB", publisher_code), ("SPK.MATH", brand_code)):
        if code.strip():
            conditions.append(f"{column} = ?")
            params.append(code.strip())
    for column, term in (("NXB.TENNXB", publisher), ("TH.TENTH", brand), (_AUTHOR_NAMES, author)):
        if term.strip():
            conditions.append(f"CHARINDEX(?, {column})>0")
            params.append(term.strip())
    extra = "".join(f" AND {test}" for test in conditions)
    # Nhãn áp dụng cho cả nhóm, không thay đổi phiên bản hiển thị hay khoảng giá.
    tag_filter = " AND T.XU_HUONG=1" if trending else ""
    if best_seller:
        tag_filter += " AND T.PHO_BIEN=1"
    # Sắp xếp toàn danh mục trước OFFSET. MASP phân định các tên có cùng khóa số.
    name_order = "dbo.fn_KhoaSapXepTuNhien(COALESCE(C.TENNHOM, SP.TENSP)) COLLATE Vietnamese_CI_AS, SP.MASP"
    # Khi chỉ lọc Phổ biến, cả sản phẩm có hai nhãn cũng xếp theo số bán.
    label_order = ("T.THU_TU_BAN" if best_seller and not trending else
                   "T.XU_HUONG DESC, T.THU_TU_NHAP, T.PHO_BIEN DESC, T.THU_TU_BAN")
    order_by = {
        "newest": (
            f"C.CO_FLASH DESC, {label_order}, "
            "C.CAP_NHAT DESC, dbo.fn_KhoaSapXepTuNhien(SP.MASP), SP.MASP"
        ),
        "ending": "C.NGAYKT, C.TYLEGIAM DESC, SP.MASP",
        "price_asc": f"C.GIA ASC, {name_order}",
        "price_desc": f"C.GIA DESC, {name_order}",
        "discount_desc": f"C.TYLEGIAM DESC, C.GIA, {name_order}",
        "name": name_order,
    }[sort]
    search_term = keyword.strip()
    # Giữ đại diện do quản lý chọn và phạm vi giá cả nhóm khi tìm kiếm thông thường.
    # Bộ lọc chi tiết cần cùng khớp một phiên bản, mở đúng phiên bản có giá hiển thị.
    include = "WHERE KHOP=1" if conditions else ""
    display_code = "C.MASP" if conditions else "CASE WHEN C.MAKM IS NULL THEN C.DAI_DIEN ELSE C.MASP END"
    offer_order = "TYLEGIAM DESC, " if sort == "discount_desc" else ""
    featured = flash_only and sort == "ending"
    stock = "MAX(CASE WHEN RN=1 THEN SL_KHA_DUNG END)" if featured else "SUM(CONVERT(bigint, SL_KHA_DUNG))"
    # Tìm theo nhóm hoặc thành viên. Khi mua, giá và tồn vẫn theo đúng mã sản phẩm.
    cursor.execute(f"""
        WITH {SHOP_GROUPS}, Inventory AS (
            SELECT COALESCE(B.DAI_DIEN, SP.MASP) AS DAI_DIEN, B.TENNHOM, B.SO_SP,
                   SP.MASP, {_PRICE} AS GIABAN, SP.GIABAN AS GOC, F.MAKM, F.TYLEGIAM, F.NGAYKT, F.PHAM_VI, SP.NGAY_CAP_NHAT_WEB,
                   CASE WHEN {_AVAILABLE} > 0 THEN {_AVAILABLE} ELSE 0 END AS SL_KHA_DUNG,
                   CASE WHEN (? = N'' OR CONCAT(SP.TENSP, N' ', B.TENNHOM) LIKE N'%' + ? + N'%'
                       OR SP.MASP LIKE N'%' + ? + N'%'
                       OR S.ISBN LIKE N'%' + ? + N'%'
                       OR EXISTS (
                           SELECT 1 FROM dbo.THUOC_TG TTG
                           JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
                           WHERE TTG.MASP = SP.MASP AND TG.TENTG LIKE N'%' + ? + N'%'
                       )
                       OR TH.TENTH LIKE N'%' + ? + N'%'
                       OR TH.XUATXU LIKE N'%' + ? + N'%')
                  AND (? IS NULL
                       OR (? = 'book' AND S.MASP IS NOT NULL)
                       OR (? = 'other' AND SPK.MASP IS NOT NULL))
                  AND (? IS NULL OR EXISTS (
                      SELECT 1 FROM dbo.THUOC_TL TTL
                      WHERE TTL.MASP = SP.MASP AND TTL.MATL = ?
                  ))
                  {extra}
                   THEN 1 ELSE 0 END AS KHOP
            FROM dbo.SAN_PHAM SP
            {_PRODUCT_JOINS}
            {_OFFER}
            {_ACTIVE_HOLDS}
            LEFT JOIN ProductGroups B ON B.MASP = SP.MASP
            WHERE SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0
        ), Ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY DAI_DIEN ORDER BY {offer_order}GIABAN,
                         CASE WHEN MASP=DAI_DIEN THEN 0 ELSE 1 END, MASP) AS RN
            FROM Inventory {include}
        ), Cards AS (
            -- Một dòng mỗi nhóm. Giá và khuyến mãi phải đến từ cùng phiên bản.
            SELECT DAI_DIEN, MAX(TENNHOM) AS TENNHOM, MAX(SO_SP) AS SO_SP,
                   MAX(CASE WHEN RN=1 THEN MASP END) AS MASP,
                   MAX(CASE WHEN RN=1 THEN MAKM END) AS MAKM,
                   MAX(CASE WHEN RN=1 THEN GOC END) AS GOC,
                   MAX(CASE WHEN RN=1 THEN TYLEGIAM END) AS TYLEGIAM,
                   MAX(CASE WHEN RN=1 THEN NGAYKT END) AS NGAYKT,
                   MAX(CASE WHEN RN=1 THEN PHAM_VI END) AS PHAM_VI,
                   MAX(CASE WHEN RN=1 THEN GIABAN END) AS GIA,
                   MAX(CASE WHEN PHAM_VI='flash' THEN 1 ELSE 0 END) AS CO_FLASH,
                   MAX(NGAY_CAP_NHAT_WEB) AS CAP_NHAT, MAX(GIABAN) AS GIA_CAO_NHAT,
                   {stock} AS SL_KHA_DUNG
            FROM Ranked GROUP BY DAI_DIEN HAVING MAX(KHOP)=1
        ), PageCards AS (
            SELECT C.*, SP.MASP AS DISPLAY_CODE, T.XU_HUONG, T.PHO_BIEN,
                   ROW_NUMBER() OVER (ORDER BY {order_by}) AS POSITION_NO
            FROM Cards C JOIN dbo.SAN_PHAM SP ON SP.MASP = {display_code}
            JOIN dbo.vw_NhanShop T ON T.MASP=SP.MASP{tag_filter}
            ORDER BY {order_by}
            OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        )
        SELECT
            SP.MASP, COALESCE(C.TENNHOM, SP.TENSP), CASE WHEN C.SO_SP IS NULL THEN LEFT(SP.MO_TA, 500) END,
            C.GIA, SP.VAT,
            C.SL_KHA_DUNG,
            A.URL_ANH, NXB.TENNXB,
            {_AUTHOR_NAMES} AS TAC_GIA,
            SP.DVT,
            {_PRODUCT_TYPE} AS LOAI_SAN_PHAM,
            TH.TENTH AS THUONG_HIEU,
            TH.XUATXU,
            SPK.NGAYSX,
            S.ISBN,
            S.NAMXB,
            {_GENRE_NAMES} AS THE_LOAI,
            DMS.TENDMS AS DANH_MUC_SACH, C.SO_SP, C.GIA_CAO_NHAT,
            C.MAKM, C.GOC, C.TYLEGIAM, C.NGAYKT, C.PHAM_VI, C.CO_FLASH, C.XU_HUONG, C.PHO_BIEN
            {_FLASH_SOLD if featured else ""}
        FROM PageCards C JOIN dbo.SAN_PHAM SP ON SP.MASP=C.DISPLAY_CODE
        {_PRODUCT_JOINS}
        {_CATEGORIES}
        {_PRIMARY_IMAGE}
        ORDER BY C.POSITION_NO;
    """, *([search_term] * 7), product_type, product_type, product_type, genre, genre, *params, offset, limit)
    items = [{
        "product_code": row[0],
        "name": row[1],
        "url": build_product_url(row[0], row[1]),
        "description": _product_summary(
            row[2], row[17] if len(row) > 17 else None, row[16] if len(row) > 16 else None,
            row[8], row[7] or row[11],
        ),
        "price": row[3],
        **_offer_fields(row, 20),
        **_highlights(row, 26),
        **({"flash_sold": int(row[28])} if featured else {}),
        **({"group_flash": True} if len(row) > 25 and row[25] and row[24] != "flash" else {}),
        "vat": row[4],
        "stock_quantity": max(0, int(row[5])),
        "image_url": row[6],
        "publisher": row[7],
        "authors": row[8],
        "unit": row[9],
        "product_type": row[10],
        "brand": row[11],
        "brand_origin": row[12],
        "manufactured_at": row[13],
        "isbn": row[14] if len(row) > 14 else None,
        "publication_year": row[15] if len(row) > 15 else None,
        "genre_names": row[16] if len(row) > 16 else None,
        "category_name": row[17] if len(row) > 17 else None,
        **({"group_size": row[18], "max_price": row[19]} if len(row) > 19 and row[18] is not None else {}),
    } for row in cursor.fetchall()]
    return {
        "items": items,
        "limit": limit,
        "offset": offset,
        "keyword": keyword,
        "product_type": product_type,
    }


def _product_summary(description, *fields):
    """Prefer editorial copy. Resolve fallback labels from the current catalog."""
    if description and description.strip():
        return description
    return " · ".join(value for value in fields if value) or None


def _group(cursor, product_code, description):
    cursor.execute(f"""
        WITH {SHOP_GROUPS}
        SELECT B.TENNHOM, SP.MASP, SP.TENSP, {_PRICE}, {_AVAILABLE} AS SL_KHA_DUNG,
               A.URL_ANH, S.MASP, F.MAKM, SP.GIABAN, F.TYLEGIAM, F.NGAYKT, F.PHAM_VI
        FROM ProductGroups B
        JOIN dbo.SAN_PHAM SP ON SP.MASP = B.MASP
        {_OFFER}
        LEFT JOIN dbo.SACH S ON S.MASP = SP.MASP
        {_ACTIVE_HOLDS}
        {_PRIMARY_IMAGE}
        WHERE B.DAI_DIEN = (SELECT DAI_DIEN FROM ProductGroups WHERE MASP = ?)
        ORDER BY B.THUTU;
    """, product_code)
    rows = cursor.fetchall()
    if not rows:
        return None
    return {"name": rows[0][0], "description": description, "items": [
        {"name": name, "product_code": code, "url": build_product_url(code, name),
         "price": price, "stock_quantity": max(0, int(stock)), "image_url": image, "is_book": book is not None,
         **_offer_fields(flash, 0)}
        for _, code, name, price, stock, image, book, *flash in rows
    ]}


def get_product(cursor, product_code: str) -> dict | None:
    cursor.execute(f"""
        SELECT
            SP.MASP, SP.TENSP,
            CASE WHEN M.MANHOM IS NULL THEN SP.MO_TA ELSE N.MO_TA END,
            SP.DVT, {_PRICE}, SP.VAT,
            {_AVAILABLE} AS SL_KHA_DUNG,
            S.ISBN, S.NAMXB, NXB.TENNXB,
            SPK.NGAYSX, TH.TENTH, TH.XUATXU,
            {_PRODUCT_TYPE} AS LOAI_SAN_PHAM,
            DMS.TENDMS AS DANH_MUC_SACH, M.MANHOM,
            F.MAKM, SP.GIABAN, F.TYLEGIAM, F.NGAYKT, F.PHAM_VI, T.XU_HUONG, T.PHO_BIEN
        FROM dbo.SAN_PHAM SP
        JOIN dbo.vw_NhanShop T ON T.MASP=SP.MASP
        {_OFFER}
        LEFT JOIN dbo.THANH_VIEN_NHOM M ON M.MASP=SP.MASP
        LEFT JOIN dbo.NHOM_SAN_PHAM N ON N.MANHOM=M.MANHOM
        {_PRODUCT_JOINS}
        {_CATEGORIES}
        {_ACTIVE_HOLDS}
        WHERE SP.IS_DELETED = 0 AND SP.HIEN_THI_ONLINE = 1 AND SP.GIABAN > 0
          AND SP.MASP = ?;
    """, product_code)
    row = cursor.fetchone()
    if row is None:
        return None
    cursor.execute("""
        SELECT A.URL_ANH, A.ALT, A.LA_ANH_DAI_DIEN
        FROM dbo.ANH_SAN_PHAM A
        WHERE A.MASP = ?
        ORDER BY A.LA_ANH_DAI_DIEN DESC, A.THUTU, A.MAANH;
    """, row[0])
    images = [{"url": x[0], "alt": x[1], "is_primary": bool(x[2])} for x in cursor.fetchall()]
    cursor.execute("""
        SELECT TG.TENTG
        FROM dbo.THUOC_TG TTG JOIN dbo.TAC_GIA TG ON TG.MATG = TTG.MATG
        WHERE TTG.MASP = ? ORDER BY TG.TENTG;
    """, row[0])
    authors = [x[0] for x in cursor.fetchall()]
    cursor.execute("""
        SELECT TL.TENTL
        FROM dbo.THUOC_TL TTL JOIN dbo.THE_LOAI TL ON TL.MATL = TTL.MATL
        WHERE TTL.MASP = ? ORDER BY TL.TENTL;
    """, row[0])
    genres = [x[0] for x in cursor.fetchall()]
    grouped = len(row) > 15 and row[15] is not None
    return {
        "product_code": row[0], "name": row[1],
        "url": build_product_url(row[0], row[1]),
        "description": None if grouped else _product_summary(
            row[2], row[14] if len(row) > 14 else None, ", ".join(genres), ", ".join(authors), row[9] or row[11],
        ),
        **_offer_fields(row, 16),
        **_highlights(row, 21),
        "unit": row[3], "price": row[4], "vat": row[5],
        "stock_quantity": max(0, int(row[6])), "isbn": row[7], "publication_year": row[8],
        "publisher": row[9], "manufactured_at": row[10],
        "brand": row[11], "brand_origin": row[12],
        "product_type": row[13], "category_name": row[14] if len(row) > 14 else None,
        "authors": authors, "genres": genres, "images": images,
        "group": _group(cursor, row[0], row[2]) if grouped else None,
    }
