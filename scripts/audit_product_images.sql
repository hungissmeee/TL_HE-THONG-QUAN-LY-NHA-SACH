-- Chỉ đọc. Trong SSMS chọn CSDLQLNHASACH rồi chạy toàn bộ tệp.
IF DB_NAME() <> N'CSDLQLNHASACH' OR OBJECT_ID(N'dbo.ANH_SAN_PHAM', N'U') IS NULL
    THROW 53543, N'Hãy chọn đúng cơ sở dữ liệu BookHub.', 1;

-- 1. Khóa ngoại từ ANH_SAN_PHAM.MASP đến SAN_PHAM.MASP phải đang hoạt động.
SELECT F.name AS KHOA_NGOAI, OBJECT_NAME(C.parent_object_id) AS BANG_CON,
       COL_NAME(C.parent_object_id,C.parent_column_id) AS COT_CON,
       OBJECT_NAME(C.referenced_object_id) AS BANG_CHA,
       COL_NAME(C.referenced_object_id,C.referenced_column_id) AS COT_CHA,
       F.is_disabled AS DA_TAT, F.is_not_trusted AS CHUA_KIEM_TRA
FROM sys.foreign_key_columns C
JOIN sys.foreign_keys F ON F.object_id=C.constraint_object_id
WHERE C.parent_object_id=OBJECT_ID(N'dbo.ANH_SAN_PHAM')
  AND C.referenced_object_id=OBJECT_ID(N'dbo.SAN_PHAM');

-- 2. Khóa chính là MAANH. Không nên có UNIQUE trên riêng MASP áp dụng cho mọi dòng.
SELECT I.name AS CHI_MUC, K.COT_KHOA, I.is_primary_key AS KHOA_CHINH,
       I.is_unique AS DUY_NHAT, I.filter_definition AS DIEU_KIEN, I.is_disabled AS DA_TAT,
       CASE WHEN I.is_unique=1 AND K.COT_KHOA='MASP' AND I.has_filter=0 AND I.is_disabled=0
            THEN N'Chặn nhiều ảnh cùng MASP' END AS CANH_BAO
FROM sys.indexes I
CROSS APPLY (
    SELECT STRING_AGG(C.name, ', ') WITHIN GROUP (ORDER BY IC.key_ordinal) AS COT_KHOA
    FROM sys.index_columns IC
    JOIN sys.columns C ON C.object_id=IC.object_id AND C.column_id=IC.column_id
    WHERE IC.object_id=I.object_id AND IC.index_id=I.index_id AND IC.key_ordinal>0
) K
WHERE I.object_id=OBJECT_ID(N'dbo.ANH_SAN_PHAM') AND I.index_id>0
ORDER BY I.index_id;

-- 3. Ví dụ sản phẩm hiện có nhiều ảnh. Tập rỗng chỉ có nghĩa là chưa có ví dụ.
SELECT TOP (20) MASP, COUNT_BIG(*) AS SO_ANH, SUM(CONVERT(int,LA_ANH_DAI_DIEN)) AS SO_ANH_DAI_DIEN
FROM dbo.ANH_SAN_PHAM
GROUP BY MASP HAVING COUNT_BIG(*)>1
ORDER BY SO_ANH DESC, MASP;
GO
