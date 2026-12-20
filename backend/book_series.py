"""Nhận diện bộ sách trong danh mục hiện hành, giữ nguyên mã bán của mỗi tập."""

# Chỉ tách số sau chữ "Tập" ở cuối tên. Xếp theo số để tập 2 đứng trước tập 10.
# Dùng chung cho Shop và bình chọn, trước khi tìm kiếm hay phân trang.
BOOK_SERIES = """
    NumberedBooks AS (
        SELECT P.MASP, S.MANXB, V.TEN_BO, V.TAP,
               (SELECT STRING_AGG(T.MATG, ',') WITHIN GROUP (ORDER BY T.MATG)
                FROM dbo.THUOC_TG T WHERE T.MASP = P.MASP) AS TAC_GIA
        FROM dbo.SAN_PHAM P
        JOIN dbo.SACH S ON S.MASP = P.MASP
        CROSS APPLY (VALUES (RTRIM(P.TENSP))) N(TEN)
        CROSS APPLY (VALUES (PATINDEX(N'%[^0-9]%', REVERSE(N.TEN) + N'x') - 1)) D(SO_CHU_SO)
        CROSS APPLY (VALUES (RTRIM(LEFT(N.TEN, LEN(N.TEN) - D.SO_CHU_SO)))) B(TIEN_TO)
        CROSS APPLY (VALUES (
            TRIM(N' -–—:' FROM STUFF(B.TIEN_TO, LEN(B.TIEN_TO)-2, 3, N'')) COLLATE Vietnamese_CI_AS,
            TRY_CONVERT(int, RIGHT(N.TEN, D.SO_CHU_SO))
        )) V(TEN_BO, TAP)
        WHERE P.IS_DELETED = 0 AND P.HIEN_THI_ONLINE = 1 AND P.GIABAN > 0
          AND RIGHT(B.TIEN_TO, 4) COLLATE Vietnamese_CI_AS LIKE N'[ –—:-]Tập'
          AND V.TEN_BO <> N'' AND V.TAP > 0
    ), RankedBooks AS (
        SELECT MASP, TEN_BO, TAP,
               FIRST_VALUE(MASP) OVER (PARTITION BY TEN_BO, MANXB, TAC_GIA ORDER BY TAP, MASP) AS BIA,
               COUNT(*) OVER (PARTITION BY TEN_BO, MANXB, TAC_GIA) AS SO_TAP
        FROM NumberedBooks
    ), BookSeries AS (
        SELECT MASP, TEN_BO, TAP, BIA, SO_TAP FROM RankedBooks WHERE SO_TAP > 1
    )
"""
