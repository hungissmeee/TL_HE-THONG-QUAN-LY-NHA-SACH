/*
    BOOKHUB - DU LIEU NGHIỆP VỤ DEMO (100 giao dịch mẫu)

    YÊU CẦU CHẠY THEO THỨ TỰ:
      1. database/script.sql
      2. database/sql_objects.sql
      3. database/seed_demo_books_100.sql
      4. database/seed_demo_business_100.sql (file này)

    MỤC ĐÍCH:
      - Dùng danh mục 101 đầu sách đã có trong seed_demo_books_100.sql.
      - Bổ sung 100 khách hàng demo và 100 địa chỉ giao hàng.
      - Bổ sung 100 giỏ hàng + dòng giỏ hàng.
      - Bổ sung 100 đơn hàng online COD đã giao, dòng hàng, lịch sử,
        giữ hàng, giao dịch COD và vận đơn/tracking.
      - Bổ sung 10 nhân viên demo, 102 ca làm trong 34 ngày và 100 hóa đơn
        bán tại quầy; 10 hóa đơn đầu có dữ liệu đổi trả demo.
      - Dữ liệu có thể chạy lại: dùng mã DEMO cố định và NOT EXISTS,
        không xóa dữ liệu đang có.

    TÍNH CHÍNH XÁC / AN TOÀN:
      - Tên sách và GIABAN lấy từ seed danh mục sách; GIABAN là giá bìa/
        giá niêm yết đã ghi chú nguồn trong seed_demo_books_100.sql.
      - Không tự tạo giá nhập. GIAVON giữ bằng GIANHAP hiện có (seed sách
        hiện đặt bằng 0 vì chưa có giá nhập/chiết khấu sỉ được xác minh).
      - KHACH_HANG, NHAN_VIEN, đơn hàng, hóa đơn, vận đơn và đổi trả ở đây
        là DỮ LIỆU GIẢ LẬP ĐỂ KIỂM THỬ, không phải người/giao dịch thật.
      - Email dùng miền .invalid và số điện thoại dùng dải 000... để tránh
        gửi email/gọi nhầm người thật. Khách demo không có MATKHAU_HASH,
        do đó không thể đăng nhập.
      - Đơn online dùng COD đã thu; KHÔNG tạo giao dịch VNPay giả hoặc mã
        giao dịch ngân hàng giả.
      - Không thêm dữ liệu vào bảng session, auth token, rate limit vì đây
        là dữ liệu bảo mật/phiên tạm thời, không phải dữ liệu mẫu.
      - Không tạo phiếu nhập giả vì chưa có hóa đơn đầu vào/giá mua sỉ được
        xác minh. Không dùng GIABAN làm giá nhập.
      - Địa chỉ hành chính lấy từ DON_VI_HANH_CHINH_TINH/XA đã được seed trong
        database/script.sql; phần số nhà/đường có chữ "Demo BookHub".

    Chạy trên database CSDLQLNHASACH (SQL Server).
*/
USE CSDLQLNHASACH;
GO
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO

IF DB_NAME() <> N'CSDLQLNHASACH'
    THROW 54200, N'Hay chay script trong database CSDLQLNHASACH.', 1;

IF OBJECT_ID(N'dbo.SAN_PHAM', N'U') IS NULL
   OR OBJECT_ID(N'dbo.SACH', N'U') IS NULL
   OR OBJECT_ID(N'dbo.KHACH_HANG', N'U') IS NULL
   OR OBJECT_ID(N'dbo.DON_VI_HANH_CHINH_XA', N'U') IS NULL
   OR COL_LENGTH(N'dbo.SAN_PHAM', N'SLUG') IS NULL
   OR COL_LENGTH(N'dbo.SAN_PHAM', N'HIEN_THI_ONLINE') IS NULL
    THROW 54201, N'Schema/danh muc chua day du. Hay chay 3 script tien de truoc.', 1;
GO

BEGIN TRY
    BEGIN TRANSACTION;

    DECLARE @Today DATE = CONVERT(DATE, SYSDATETIME());
    DECLARE @StartDate DATE = DATEADD(DAY, -33, @Today);
    DECLARE @ShippingFee DECIMAL(15,2) = 30000.00;

    /* ---------------------------------------------------------
       1. Sản phẩm: lấy đúng 100 sách đã có giá niêm yết.
       --------------------------------------------------------- */
    ;WITH Catalog AS
    (
        SELECT
            ROW_NUMBER() OVER (ORDER BY P.MASP) AS RN,
            P.MASP, P.TENSP, P.GIABAN, P.GIANHAP, P.VAT
        FROM dbo.SAN_PHAM P
        INNER JOIN dbo.SACH S ON S.MASP = P.MASP
        WHERE P.SLUG LIKE 'bookhub-demo-%'
          AND P.IS_DELETED = 0
          AND P.HIEN_THI_ONLINE = 1
          AND P.GIABAN > 0
    )
    SELECT RN, MASP, TENSP, GIABAN, GIANHAP, VAT
    INTO #Products
    FROM Catalog
    WHERE RN <= 100;

    IF (SELECT COUNT(*) FROM #Products) <> 100
        THROW 54202, N'Khong tim thay du 100 sach demo co gia niem yet. Hay chay seed_demo_books_100.sql truoc.', 1;

    /* ---------------------------------------------------------
       2. Nhân viên demo: dùng cho phân ca, bán hàng và xử lý đơn.
       --------------------------------------------------------- */
    DECLARE @EmployeeSeed TABLE
    (
        RN INT NOT NULL PRIMARY KEY,
        MANV VARCHAR(20) NOT NULL UNIQUE,
        TENNV NVARCHAR(100) NOT NULL,
        VAITRO NVARCHAR(50) NOT NULL,
        SDT VARCHAR(15) NOT NULL
    );

    INSERT INTO @EmployeeSeed (RN, MANV, TENNV, VAITRO, SDT)
    VALUES
      (1,  'NV001', N'Nguyễn Minh Anh',  N'Thu ngân',       '0000001001'),
      (2,  'NV002', N'Trần Quốc Bảo',    N'Nhân viên kho',  '0000001002'),
      (3,  'NV003', N'Lê Thu Hà',        N'Kế toán',        '0000001003'),
      (4,  'NV004', N'Phạm Gia Hân',     N'Thu ngân',       '0000001004'),
      (5,  'NV005', N'Hoàng Đức Anh',    N'Nhân viên kho',  '0000001005'),
      (6,  'NV006', N'Phan Phương Linh', N'Quản lý',        '0000001006'),
      (7,  'NV007', N'Vũ Thanh Tùng',    N'Thu ngân',       '0000001007'),
      (8,  'NV008', N'Võ Bảo Ngọc',      N'Kế toán',        '0000001008'),
      (9,  'NV009', N'Đặng Hải Nam',     N'Nhân viên kho',  '0000001009'),
      (10, 'NV010', N'Bùi Khánh Vy',     N'Thu ngân',       '0000001010');

    IF EXISTS
    (
        SELECT 1
        FROM @EmployeeSeed E
        INNER JOIN dbo.NHAN_VIEN N ON N.MANV = E.MANV
        WHERE N.TENNV <> E.TENNV
    )
        THROW 54203, N'Ma nhan vien DEMO da ton tai voi ten khac.', 1;

    INSERT INTO dbo.NHAN_VIEN (MANV, TENNV, VAITRO, SDT)
    SELECT E.MANV, E.TENNV, E.VAITRO, E.SDT
    FROM @EmployeeSeed E
    WHERE NOT EXISTS
    (
        SELECT 1 FROM dbo.NHAN_VIEN N WHERE N.MANV = E.MANV
    );

    /* ---------------------------------------------------------
       3. Ca làm: 3 ca/ngày trong 34 ngày (102 ca).
       --------------------------------------------------------- */
    ;WITH DayNumbers AS
    (
        SELECT TOP (34)
            ROW_NUMBER() OVER (ORDER BY RN) - 1 AS DayOffset
        FROM
        (
            SELECT ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS RN
            FROM sys.all_objects A
            CROSS JOIN sys.all_objects B
        ) N
        ORDER BY RN
    ),
    ShiftDefinitions AS
    (
        SELECT *
        FROM (VALUES
            (1, CONVERT(TIME(0), '08:00:00'), CONVERT(TIME(0), '12:00:00')),
            (2, CONVERT(TIME(0), '13:00:00'), CONVERT(TIME(0), '17:00:00')),
            (3, CONVERT(TIME(0), '18:00:00'), CONVERT(TIME(0), '22:00:00'))
        ) V(SOCA, TGMO, TGDONG)
    )
    INSERT INTO dbo.CA_LAM_VIEC
        (SOCA, TGMO, TGDONG, NGAYLAM, TMDAUCA, TMCUOICA)
    SELECT
        D.SOCA, D.TGMO, D.TGDONG,
        DATEADD(DAY, D.DayOffset, @StartDate),
        500000.00,
        NULL
    FROM DayNumbers N
    CROSS JOIN ShiftDefinitions D
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.CA_LAM_VIEC C
        WHERE CONVERT(DATE, C.NGAYLAM) = DATEADD(DAY, N.DayOffset, @StartDate)
          AND C.SOCA = D.SOCA
    );

    SELECT
        ROW_NUMBER() OVER (ORDER BY C.NGAYLAM, C.SOCA) AS RN,
        C.MACA, C.SOCA, CONVERT(DATE, C.NGAYLAM) AS NGAYLAM,
        C.TGMO, C.TGDONG
    INTO #Shifts
    FROM dbo.CA_LAM_VIEC C
    WHERE CONVERT(DATE, C.NGAYLAM) BETWEEN @StartDate AND @Today
      AND C.SOCA IN (1, 2, 3)
      AND C.TGMO IN (CONVERT(TIME(0), '08:00:00'), CONVERT(TIME(0), '13:00:00'), CONVERT(TIME(0), '18:00:00'));

    IF (SELECT COUNT(*) FROM #Shifts) < 102
        THROW 54204, N'Khong tao du 102 ca lam demo.', 1;

    INSERT INTO dbo.LAMCA (MANV, MACA)
    SELECT
        E.MANV, S.MACA
    FROM #Shifts S
    INNER JOIN @EmployeeSeed E
        ON E.RN = ((S.RN - 1) % 10) + 1
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.LAMCA L
        WHERE L.MANV = E.MANV AND L.MACA = S.MACA
    );

    /* ---------------------------------------------------------
       4. Tạo 100 khách hàng demo với email/điện thoại không liên lạc được.
       --------------------------------------------------------- */
    DECLARE @Surname TABLE (RN INT PRIMARY KEY, VALUE NVARCHAR(30));
    DECLARE @GivenName TABLE (RN INT PRIMARY KEY, VALUE NVARCHAR(40));

    INSERT INTO @Surname (RN, VALUE) VALUES
      (1,N'Nguyễn'),(2,N'Trần'),(3,N'Lê'),(4,N'Phạm'),(5,N'Hoàng'),
      (6,N'Phan'),(7,N'Vũ'),(8,N'Võ'),(9,N'Đặng'),(10,N'Bùi');

    INSERT INTO @GivenName (RN, VALUE) VALUES
      (1,N'Minh Anh'),(2,N'Thu Hà'),(3,N'Gia Hân'),(4,N'Đức Anh'),(5,N'Ngọc Anh'),
      (6,N'Quốc Bảo'),(7,N'Phương Linh'),(8,N'Thanh Tùng'),(9,N'Bảo Ngọc'),(10,N'Hải Nam');

    SELECT
        ROW_NUMBER() OVER (ORDER BY S.RN, G.RN) AS RN,
        'KH' + RIGHT('000' + CONVERT(VARCHAR(3), ROW_NUMBER() OVER (ORDER BY S.RN, G.RN)), 3) AS MAKH,
        S.VALUE + N' ' + G.VALUE AS HOTEN,
        'khach' + RIGHT('000' + CONVERT(VARCHAR(3), ROW_NUMBER() OVER (ORDER BY S.RN, G.RN)), 3)
            + '@demo.bookhub.invalid' AS EMAIL,
        '000000' + RIGHT('0000' + CONVERT(VARCHAR(4), ROW_NUMBER() OVER (ORDER BY S.RN, G.RN)), 4) AS SDT
    INTO #CustomerSeed
    FROM @Surname S
    CROSS JOIN @GivenName G;

    IF EXISTS
    (
        SELECT 1
        FROM #CustomerSeed C
        INNER JOIN dbo.KHACH_HANG K ON K.MAKH = C.MAKH
        WHERE K.HOTEN <> C.HOTEN OR ISNULL(K.EMAIL, '') <> C.EMAIL
    )
        THROW 54205, N'Ma khach hang KH001-KH100 da ton tai voi thong tin khac.', 1;

    IF EXISTS
    (
        SELECT 1
        FROM #CustomerSeed C
        INNER JOIN dbo.KHACH_HANG K ON K.EMAIL = C.EMAIL
        WHERE K.MAKH <> C.MAKH
    )
        THROW 54209, N'Email demo da duoc su dung boi ma khach hang khac.', 1;

    INSERT INTO dbo.KHACH_HANG
        (MAKH, HOTEN, EMAIL, SDT, MATKHAU_HASH,
         EMAIL_DA_XAC_THUC, YEU_CAU_XAC_THUC_EMAIL, TRANGTHAI, NGAYTAO)
    SELECT
        C.MAKH, C.HOTEN, C.EMAIL, C.SDT, NULL,
        0, 0, 'HOAT_DONG', DATEADD(DAY, -C.RN, SYSUTCDATETIME())
    FROM #CustomerSeed C
    WHERE NOT EXISTS
    (
        SELECT 1 FROM dbo.KHACH_HANG K WHERE K.MAKH = C.MAKH
    );

    /* ---------------------------------------------------------
       5. Chọn 100 xã/phường đang sử dụng từ danh mục hành chính chính thức
          đã nạp trong script.sql; trải đều theo tỉnh/thành.
       --------------------------------------------------------- */
    ;WITH WardSource AS
    (
        SELECT
            X.MA_XA, X.MA_TINH, X.TEN_XA, X.MA_BUU_CHINH,
            T.TEN_TINH,
            ROW_NUMBER() OVER
                (PARTITION BY X.MA_TINH ORDER BY X.MA_XA) AS WardInProvince
        FROM dbo.DON_VI_HANH_CHINH_XA X
        INNER JOIN dbo.DON_VI_HANH_CHINH_TINH T ON T.MA_TINH = X.MA_TINH
        WHERE X.DANG_SU_DUNG = 1
          AND T.DANG_SU_DUNG = 1
    ),
    WardRanked AS
    (
        SELECT
            ROW_NUMBER() OVER
                (ORDER BY W.WardInProvince, W.MA_TINH, W.MA_XA) AS RN,
            W.MA_XA, W.MA_TINH, W.TEN_XA, W.MA_BUU_CHINH, W.TEN_TINH
        FROM WardSource W
    )
    SELECT RN, MA_XA, MA_TINH, TEN_XA, MA_BUU_CHINH, TEN_TINH
    INTO #Wards
    FROM WardRanked
    WHERE RN <= 100;

    IF (SELECT COUNT(*) FROM #Wards) <> 100
        THROW 54206, N'Danh muc xa/phuong dang su dung khong du 100 dong.', 1;

    SELECT
        C.RN, C.MAKH, C.HOTEN, C.EMAIL, C.SDT,
        W.MA_XA, W.MA_TINH, W.TEN_XA, W.MA_BUU_CHINH, W.TEN_TINH,
        N'Số ' + CONVERT(NVARCHAR(10), C.RN) + N', Đường Demo BookHub' AS DIACHI_CHI_TIET
    INTO #CustomerAddress
    FROM #CustomerSeed C
    INNER JOIN #Wards W ON W.RN = C.RN;

    INSERT INTO dbo.DIA_CHI_KHACH_HANG
        (MAKH, TENNGUOINHAN, SDT_NGUOINHAN, MA_XA,
         DIACHI_CHI_TIET, MACDINH, GHICHU, NGAYTAO)
    SELECT
        A.MAKH, A.HOTEN, A.SDT, A.MA_XA,
        A.DIACHI_CHI_TIET, 1, N'Địa chỉ minh họa trong bộ dữ liệu demo.',
        SYSUTCDATETIME()
    FROM #CustomerAddress A
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.DIA_CHI_KHACH_HANG D
        WHERE D.MAKH = A.MAKH AND D.MACDINH = 1
    );

    /* ---------------------------------------------------------
       6. Một giỏ hàng đang hoạt động cho mỗi khách hàng demo.
       --------------------------------------------------------- */
    INSERT INTO dbo.GIO_HANG (MAKH, SESSION_KEY, TRANGTHAI, NGAYTAO, NGAYCAPNHAT)
    SELECT
        C.MAKH, NULL, 'DANG_HOAT_DONG',
        SYSUTCDATETIME(), SYSUTCDATETIME()
    FROM #CustomerSeed C
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.GIO_HANG G
        WHERE G.MAKH = C.MAKH AND G.TRANGTHAI = 'DANG_HOAT_DONG'
    );

    SELECT
        C.RN, C.MAKH, G.MAGH
    INTO #CartMap
    FROM #CustomerSeed C
    CROSS APPLY
    (
        SELECT TOP (1) G0.MAGH
        FROM dbo.GIO_HANG G0
        WHERE G0.MAKH = C.MAKH
          AND G0.TRANGTHAI = 'DANG_HOAT_DONG'
        ORDER BY G0.NGAYCAPNHAT DESC, G0.MAGH DESC
    ) G;

    INSERT INTO dbo.CHI_TIET_GIO_HANG (MAGH, MASP, SOLUONG, NGAYCAPNHAT)
    SELECT
        C.MAGH, P.MASP, 1 + (C.RN % 2), SYSUTCDATETIME()
    FROM #CartMap C
    INNER JOIN #Products P ON P.RN = ((C.RN % 100) + 1)
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.CHI_TIET_GIO_HANG D
        WHERE D.MAGH = C.MAGH AND D.MASP = P.MASP
    );

    /* ---------------------------------------------------------
       7. Hóa đơn bán tại quầy: 100 hóa đơn trong ngày chạy script.
          Mỗi hóa đơn gắn với ca và nhân viên đã phân công ở trên.
       --------------------------------------------------------- */
    SELECT
        N.RN,
        'HD' + RIGHT('000000' + CONVERT(VARCHAR(6), N.RN), 6) AS MAHD,
        P.MASP, P.GIABAN, P.GIANHAP, P.VAT,
        S.MACA,
        E.MANV,
        DATEADD(SECOND, N.RN * 10,
            DATEADD(MINUTE, 30,
                DATEADD(SECOND,
                    DATEDIFF(SECOND, CONVERT(TIME(0), '00:00:00'), S.TGMO),
                    CONVERT(DATETIME, S.NGAYLAM)
                )
            )
        ) AS NGAYLAP,
        CONVERT(INT, 1 + (N.RN % 2)) AS SOLUONG
    INTO #PosSeed
    FROM
    (
        SELECT TOP (100) RN FROM #Products ORDER BY RN
    ) N
    INNER JOIN #Products P ON P.RN = N.RN
    INNER JOIN #Shifts S ON S.NGAYLAM = @Today
        AND S.SOCA = ((N.RN - 1) % 3) + 1
    INNER JOIN @EmployeeSeed E ON E.RN = ((N.RN - 1) % 10) + 1;

    IF (SELECT COUNT(*) FROM #PosSeed) <> 100
        THROW 54207, N'Khong tao du 100 hoa don ban tai quay.', 1;

    INSERT INTO dbo.HOA_DON
        (MAHD, NGAYLAP, TIENKHACHDUA, TRANGTHAI, MANV, MAKM, MACA)
    SELECT
        P.MAHD,
        P.NGAYLAP,
        CEILING((P.GIABAN * P.SOLUONG * (1 + P.VAT / 100.0)) / 10000.0) * 10000.0,
        1, P.MANV, NULL, P.MACA
    FROM #PosSeed P
    WHERE NOT EXISTS
    (
        SELECT 1 FROM dbo.HOA_DON H WHERE H.MAHD = P.MAHD
    );

    INSERT INTO dbo.CHI_TIET_HOA_DON
        (MAHD, MASP, DONGIA, SOLUONG, VAT, GIAVON)
    SELECT
        P.MAHD, P.MASP, P.GIABAN, P.SOLUONG, P.VAT, ISNULL(P.GIANHAP, 0)
    FROM #PosSeed P
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.CHI_TIET_HOA_DON D
        WHERE D.MAHD = P.MAHD AND D.MASP = P.MASP
    );

    /* ---------------------------------------------------------
       8. Phiếu đổi trả demo: 10 mặt hàng hỏng, hoàn tiền.
          Hóa đơn được tạo hôm nay để thỏa điều kiện nghiệp vụ đổi trả
          của ứng dụng (hóa đơn còn hiệu lực trong ngày).
          condition=0: hàng hỏng; action=0: hoàn tiền, không nhập lại kho.
       --------------------------------------------------------- */
    SELECT TOP (10)
        P.RN,
        'PDT' + RIGHT('000000' + CONVERT(VARCHAR(6), P.RN), 6) AS MAPDT,
        P.MAHD, P.MANV, P.NGAYLAP, P.MASP, P.GIABAN
    INTO #ReturnSeed
    FROM #PosSeed P
    ORDER BY P.RN;

    INSERT INTO dbo.PHIEU_DOI_TRA
        (MAPDT, NGAY_DOI_TRA, LY_DO, TONG_TIEN_HOAN, MAHD, MANV)
    SELECT
        R.MAPDT, DATEADD(MINUTE, 5, R.NGAYLAP),
        N'Dữ liệu demo: sản phẩm bị hỏng, khách yêu cầu hoàn tiền.',
        R.GIABAN, R.MAHD, R.MANV
    FROM #ReturnSeed R
    WHERE NOT EXISTS
    (
        SELECT 1 FROM dbo.PHIEU_DOI_TRA D WHERE D.MAPDT = R.MAPDT
    );

    INSERT INTO dbo.CHI_TIET_DOI_TRA
        (MASP, MAPDT, SOLUONG, TINHTRANGHANG, HINH_THUC_XU_LY)
    SELECT
        R.MASP, R.MAPDT, 1, 0, 0
    FROM #ReturnSeed R
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.CHI_TIET_DOI_TRA D
        WHERE D.MASP = R.MASP AND D.MAPDT = R.MAPDT
    );

    /* ---------------------------------------------------------
       9. 100 đơn hàng online đã giao và COD đã thu.
          Dữ liệu thời gian trải đều trong 60 ngày gần nhất.
          Không tạo kết quả thanh toán VNPay giả.
       --------------------------------------------------------- */
    SELECT
        C.RN,
        'DH' + RIGHT('000000' + CONVERT(VARCHAR(6), C.RN), 6) AS MADH,
        C.MAKH, C.HOTEN, C.EMAIL, C.SDT,
        C.MA_XA, C.MA_TINH, C.TEN_XA, C.MA_BUU_CHINH, C.TEN_TINH,
        C.DIACHI_CHI_TIET,
        P.MASP, P.TENSP, P.GIABAN, P.VAT,
        CONVERT(INT, 1 + (C.RN % 2)) AS SOLUONG,
        DATEADD(DAY, -(C.RN % 60 + 4), SYSUTCDATETIME()) AS NGAYDAT,
        'NV' + RIGHT('000' + CONVERT(VARCHAR(3), ((C.RN - 1) % 10) + 1), 3) AS MANV_XULY,
        CASE (C.RN - 1) % 5
            WHEN 0 THEN N'Giao Hàng Nhanh'
            WHEN 1 THEN N'Giao Hàng Tiết Kiệm'
            WHEN 2 THEN N'J&T Express'
            WHEN 3 THEN N'Viettel Post'
            ELSE N'Vietnam Post'
        END AS DON_VI_VAN_CHUYEN
    INTO #OrderSeed
    FROM #CustomerAddress C
    INNER JOIN #Products P ON P.RN = C.RN;

    DECLARE @NewOrders TABLE (MADH VARCHAR(24) NOT NULL PRIMARY KEY);

    INSERT INTO dbo.DON_HANG_ONLINE
        (MADH, MAKH, MAKM, NGAYDAT, TRANGTHAI, TRANGTHAI_THANH_TOAN,
         TEN_NGUOI_NHAN, SDT_NGUOI_NHAN, EMAIL_NGUOI_NHAN,
         TINH_THANH, PHUONG_XA, MA_BUU_CHINH, DIA_CHI_GIAO_HANG, GHICHU,
         PHI_VAN_CHUYEN, MANV_XULY, NGAYCAPNHAT)
    OUTPUT inserted.MADH INTO @NewOrders (MADH)
    SELECT
        O.MADH, O.MAKH, NULL, O.NGAYDAT,
        'DA_GIAO', 'COD_DA_THU',
        O.HOTEN, O.SDT, O.EMAIL,
        O.TEN_TINH, O.TEN_XA, O.MA_BUU_CHINH,
        O.DIACHI_CHI_TIET, N'Dữ liệu demo COD; không phải đơn hàng thực tế.',
        @ShippingFee, O.MANV_XULY, DATEADD(DAY, 2, O.NGAYDAT)
    FROM #OrderSeed O
    WHERE NOT EXISTS
    (
        SELECT 1 FROM dbo.DON_HANG_ONLINE D WHERE D.MADH = O.MADH
    );

    /* Đơn demo ở trạng thái đã giao: trừ tồn đúng một lần khi tạo đơn mới.
       OUTPUT giúp lần chạy lại không trừ tồn kho lần thứ hai. */
    UPDATE P
       SET P.SLTON = P.SLTON - O.SOLUONG
    FROM dbo.SAN_PHAM P
    INNER JOIN #OrderSeed O ON O.MASP = P.MASP
    INNER JOIN @NewOrders N ON N.MADH = O.MADH
    WHERE P.SLTON >= O.SOLUONG;

    IF @@ROWCOUNT <> (SELECT COUNT(*) FROM @NewOrders)
        THROW 54208, N'Khong du ton kho de tao du 100 don online demo.', 1;

    INSERT INTO dbo.CHI_TIET_DON_HANG_ONLINE
        (MADH, MASP, TENSP_TAI_THOI_DIEM_DAT, DONGIA, VAT, SOLUONG, TIEN_GIAM)
    SELECT
        O.MADH, O.MASP, O.TENSP, O.GIABAN, O.VAT, O.SOLUONG, 0
    FROM #OrderSeed O
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.CHI_TIET_DON_HANG_ONLINE D
        WHERE D.MADH = O.MADH AND D.MASP = O.MASP
    );

    /* Mỗi đơn có 3 mốc trạng thái: chờ xác nhận -> đang giao -> đã giao. */
    INSERT INTO dbo.LICH_SU_DON_HANG
        (MADH, TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT,
         NGUOI_CAP_NHAT, GHICHU, NGAYCAPNHAT)
    SELECT O.MADH, H.TRANGTHAI_CU, H.TRANGTHAI_MOI, H.NGUON_CAP_NHAT,
           H.NGUOI_CAP_NHAT, N'Lịch sử đơn hàng demo.', H.NGAYCAPNHAT
    FROM #OrderSeed O
    CROSS APPLY
    (
        VALUES
          (CAST(NULL AS VARCHAR(30)), 'CHO_XAC_NHAN', 'HE_THONG',
           CAST(N'Hệ thống' AS NVARCHAR(100)), O.NGAYDAT),
          ('CHO_XAC_NHAN', 'DANG_GIAO', 'NHAN_VIEN',
           CAST(N'Nhân viên BookHub demo' AS NVARCHAR(100)), DATEADD(DAY, 1, O.NGAYDAT)),
          ('DANG_GIAO', 'DA_GIAO', 'NHAN_VIEN',
           CAST(N'Nhân viên BookHub demo' AS NVARCHAR(100)), DATEADD(DAY, 2, O.NGAYDAT))
    ) H(TRANGTHAI_CU, TRANGTHAI_MOI, NGUON_CAP_NHAT, NGUOI_CAP_NHAT, NGAYCAPNHAT)
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.LICH_SU_DON_HANG L
        WHERE L.MADH = O.MADH AND L.TRANGTHAI_MOI = H.TRANGTHAI_MOI
    );

    /* Giữ hàng đã được xuất kho khi giao COD thành công. */
    INSERT INTO dbo.GIU_HANG_DON_HANG
        (MADH, MASP, SOLUONG_GIU, HAN_GIU, TRANGTHAI, NGAYTAO, NGAYCAPNHAT)
    SELECT
        O.MADH, O.MASP, O.SOLUONG,
        DATEADD(MINUTE, 30, O.NGAYDAT),
        'DA_XUAT', O.NGAYDAT, DATEADD(DAY, 1, O.NGAYDAT)
    FROM #OrderSeed O
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.GIU_HANG_DON_HANG G
        WHERE G.MADH = O.MADH AND G.MASP = O.MASP
    );

    /* COD đã thu tiền mặt khi giao; không có mã giao dịch cổng thanh toán. */
    INSERT INTO dbo.GIAO_DICH_THANH_TOAN
        (MADH, PHUONG_THUC, CONG_THANH_TOAN, MA_GIAO_DICH_NCC,
         SOTIEN, TRANGTHAI, NGAYTAO, NGAYCAPNHAT)
    SELECT
        O.MADH, 'COD', NULL, NULL,
        CONVERT(DECIMAL(15,2),
            ROUND(O.GIABAN * O.SOLUONG + @ShippingFee, 0)),
        'THANH_CONG', DATEADD(DAY, 2, O.NGAYDAT), DATEADD(DAY, 2, O.NGAYDAT)
    FROM #OrderSeed O
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.GIAO_DICH_THANH_TOAN G
        WHERE G.MADH = O.MADH AND G.PHUONG_THUC = 'COD'
    );

    INSERT INTO dbo.VAN_DON
        (MADH, DON_VI_VAN_CHUYEN, MA_VAN_DON, URL_TRA_CUU,
         PHI_VAN_CHUYEN, TRANGTHAI, NGAYTAO, NGAY_GIAO_THANH_CONG)
    SELECT
        O.MADH, O.DON_VI_VAN_CHUYEN, NULL, NULL,
        @ShippingFee, 'GIAO_THANH_CONG',
        DATEADD(HOUR, 1, O.NGAYDAT), DATEADD(DAY, 2, O.NGAYDAT)
    FROM #OrderSeed O
    WHERE NOT EXISTS
    (
        SELECT 1 FROM dbo.VAN_DON V WHERE V.MADH = O.MADH
    );

    SELECT
        O.RN, O.MADH, V.MAVD, O.NGAYDAT
    INTO #ShipmentMap
    FROM #OrderSeed O
    INNER JOIN dbo.VAN_DON V ON V.MADH = O.MADH;

    /* Ba mốc tracking cho mỗi vận đơn. Không bịa mã vận đơn/tracking URL. */
    INSERT INTO dbo.LICH_SU_VAN_DON
        (MAVD, TRANGTHAI, MO_TA, DIEM_CAP_NHAT, NGAYCAPNHAT)
    SELECT S.MAVD, H.TRANGTHAI, H.MO_TA, H.DIEM_CAP_NHAT, H.NGAYCAPNHAT
    FROM #ShipmentMap S
    CROSS APPLY
    (
        VALUES
          ('DA_LAY_HANG', CAST(N'Đơn vị vận chuyển đã nhận kiện hàng demo.' AS NVARCHAR(500)),
           CAST(N'Kho BookHub' AS NVARCHAR(255)), DATEADD(HOUR, 1, S.NGAYDAT)),
          ('DANG_GIAO', CAST(N'Kiện hàng đang trên đường giao.' AS NVARCHAR(500)),
           CAST(N'Trung tâm khai thác' AS NVARCHAR(255)), DATEADD(DAY, 1, S.NGAYDAT)),
          ('GIAO_THANH_CONG', CAST(N'Đơn hàng COD đã giao cho người nhận.' AS NVARCHAR(500)),
           CAST(N'Địa chỉ người nhận' AS NVARCHAR(255)), DATEADD(DAY, 2, S.NGAYDAT))
    ) H(TRANGTHAI, MO_TA, DIEM_CAP_NHAT, NGAYCAPNHAT)
    WHERE NOT EXISTS
    (
        SELECT 1
        FROM dbo.LICH_SU_VAN_DON L
        WHERE L.MAVD = S.MAVD AND L.TRANGTHAI = H.TRANGTHAI
    );

    COMMIT TRANSACTION;

    /* ---------------------------------------------------------
       10. Báo cáo số dòng thuộc bộ dữ liệu DEMO.
       --------------------------------------------------------- */
    SELECT N'NHAN_VIEN' AS BANG, COUNT(*) AS SO_DONG
    FROM dbo.NHAN_VIEN WHERE MANV BETWEEN 'NV001' AND 'NV010'
    UNION ALL
    SELECT N'CA_LAM_VIEC', COUNT(*)
    FROM dbo.CA_LAM_VIEC
    WHERE CONVERT(DATE, NGAYLAM) BETWEEN @StartDate AND @Today
      AND SOCA IN (1,2,3)
      AND TGMO IN (CONVERT(TIME(0),'08:00:00'), CONVERT(TIME(0),'13:00:00'), CONVERT(TIME(0),'18:00:00'))
    UNION ALL
    SELECT N'LAMCA', COUNT(*)
    FROM dbo.LAMCA L INNER JOIN dbo.NHAN_VIEN N ON N.MANV = L.MANV
    WHERE N.MANV BETWEEN 'NV001' AND 'NV010'
    UNION ALL
    SELECT N'KHACH_HANG', COUNT(*)
    FROM dbo.KHACH_HANG WHERE MAKH BETWEEN 'KH001' AND 'KH100'
    UNION ALL
    SELECT N'DIA_CHI_KHACH_HANG', COUNT(*)
    FROM dbo.DIA_CHI_KHACH_HANG WHERE MAKH BETWEEN 'KH001' AND 'KH100'
    UNION ALL
    SELECT N'GIO_HANG', COUNT(*)
    FROM dbo.GIO_HANG WHERE MAKH BETWEEN 'KH001' AND 'KH100'
    UNION ALL
    SELECT N'CHI_TIET_GIO_HANG', COUNT(*)
    FROM dbo.CHI_TIET_GIO_HANG D
    INNER JOIN dbo.GIO_HANG G ON G.MAGH = D.MAGH
    WHERE G.MAKH BETWEEN 'KH001' AND 'KH100'
    UNION ALL
    SELECT N'HOA_DON', COUNT(*)
    FROM dbo.HOA_DON WHERE MAHD BETWEEN 'HD000001' AND 'HD000100'
    UNION ALL
    SELECT N'CHI_TIET_HOA_DON', COUNT(*)
    FROM dbo.CHI_TIET_HOA_DON WHERE MAHD BETWEEN 'HD000001' AND 'HD000100'
    UNION ALL
    SELECT N'PHIEU_DOI_TRA', COUNT(*)
    FROM dbo.PHIEU_DOI_TRA WHERE MAPDT BETWEEN 'PDT000001' AND 'PDT000010'
    UNION ALL
    SELECT N'CHI_TIET_DOI_TRA', COUNT(*)
    FROM dbo.CHI_TIET_DOI_TRA WHERE MAPDT BETWEEN 'PDT000001' AND 'PDT000010'
    UNION ALL
    SELECT N'DON_HANG_ONLINE', COUNT(*)
    FROM dbo.DON_HANG_ONLINE WHERE MADH BETWEEN 'DH000001' AND 'DH000100'
    UNION ALL
    SELECT N'CHI_TIET_DON_HANG_ONLINE', COUNT(*)
    FROM dbo.CHI_TIET_DON_HANG_ONLINE WHERE MADH BETWEEN 'DH000001' AND 'DH000100'
    UNION ALL
    SELECT N'LICH_SU_DON_HANG', COUNT(*)
    FROM dbo.LICH_SU_DON_HANG WHERE MADH BETWEEN 'DH000001' AND 'DH000100'
    UNION ALL
    SELECT N'GIU_HANG_DON_HANG', COUNT(*)
    FROM dbo.GIU_HANG_DON_HANG WHERE MADH BETWEEN 'DH000001' AND 'DH000100'
    UNION ALL
    SELECT N'GIAO_DICH_THANH_TOAN', COUNT(*)
    FROM dbo.GIAO_DICH_THANH_TOAN WHERE MADH BETWEEN 'DH000001' AND 'DH000100'
    UNION ALL
    SELECT N'VAN_DON', COUNT(*)
    FROM dbo.VAN_DON WHERE MADH BETWEEN 'DH000001' AND 'DH000100'
    UNION ALL
    SELECT N'LICH_SU_VAN_DON', COUNT(*)
    FROM dbo.LICH_SU_VAN_DON L
    INNER JOIN dbo.VAN_DON V ON V.MAVD = L.MAVD
    WHERE V.MADH BETWEEN 'DH000001' AND 'DH000100'
    ORDER BY BANG;

END TRY
BEGIN CATCH
    IF XACT_STATE() <> 0
        ROLLBACK TRANSACTION;
    THROW;
END CATCH;
GO
