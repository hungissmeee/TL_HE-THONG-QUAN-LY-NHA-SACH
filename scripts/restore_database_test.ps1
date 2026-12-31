param(
    [Parameter(Mandatory = $true)]
    [ValidateNotNullOrEmpty()]
    [string]$BackupFile,
    [string]$SqlServer = "localhost",
    [string]$RestoreDirectory = "C:\SQLRestoreTests\BookHub",
    [switch]$KeepRestoredDatabase
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path -LiteralPath $BackupFile -PathType Leaf)) {
    throw "Khong tim thay file backup: $BackupFile"
}

$sqlcmd = Get-Command "sqlcmd.exe" -ErrorAction SilentlyContinue
if (-not $sqlcmd) {
    $sqlcmd = Get-Command "sqlcmd" -ErrorAction SilentlyContinue
}
if (-not $sqlcmd) {
    throw "Khong tim thay sqlcmd. Cai Microsoft SQL Server Command Line Utilities."
}

$BackupFile = [System.IO.Path]::GetFullPath($BackupFile)
$RestoreDirectory = [System.IO.Path]::GetFullPath($RestoreDirectory).TrimEnd('\')
$runId = [System.Guid]::NewGuid().ToString("N").Substring(0, 8)
$timestamp = [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(7)).ToString("yyyyMMdd_HHmmss")
$targetDatabase = "BookHub_RestoreVerify_${timestamp}_$($PID)_$runId"
$restoreDatabaseDirectory = Join-Path $RestoreDirectory $targetDatabase

New-Item -ItemType Directory -Path $restoreDatabaseDirectory -Force | Out-Null

$sqlBackupFile = $BackupFile.Replace("'", "''")
$sqlRestoreDirectory = $restoreDatabaseDirectory.Replace("'", "''")
$sqlTargetDatabase = $targetDatabase.Replace("'", "''")
$keepDatabase = if ($KeepRestoredDatabase) { 1 } else { 0 }

$query = @"
SET NOCOUNT ON;
DECLARE @BackupFile nvarchar(4000) = N'$sqlBackupFile';
DECLARE @RestoreDirectory nvarchar(4000) = N'$sqlRestoreDirectory';
DECLARE @TargetDatabase sysname = N'$sqlTargetDatabase';
DECLARE @KeepDatabase bit = $keepDatabase;
DECLARE @FileListSql nvarchar(max);
DECLARE @Moves nvarchar(max);
DECLARE @RestoreSql nvarchar(max);
DECLARE @CheckDbSql nvarchar(max);
DECLARE @CleanupSql nvarchar(max);
DECLARE @RestoredHere bit = 0;

BEGIN TRY
    IF DB_ID(@TargetDatabase) IS NOT NULL
    BEGIN
        ;THROW 51000, N'Database thu nghiem da ton tai; tu choi ghi de.', 1;
    END;

    CREATE TABLE #BackupFiles
    (
        LogicalName nvarchar(128) NULL,
        PhysicalName nvarchar(260) NULL,
        [Type] char(1) NULL,
        FileGroupName nvarchar(128) NULL,
        Size numeric(20, 0) NULL,
        MaxSize numeric(20, 0) NULL,
        FileId bigint NULL,
        CreateLSN numeric(25, 0) NULL,
        DropLSN numeric(25, 0) NULL,
        UniqueId uniqueidentifier NULL,
        ReadOnlyLSN numeric(25, 0) NULL,
        ReadWriteLSN numeric(25, 0) NULL,
        BackupSizeInBytes bigint NULL,
        SourceBlockSize int NULL,
        FileGroupId int NULL,
        LogGroupGUID uniqueidentifier NULL,
        DifferentialBaseLSN numeric(25, 0) NULL,
        DifferentialBaseGUID uniqueidentifier NULL,
        IsReadOnly bit NULL,
        IsPresent bit NULL,
        TDEThumbprint varbinary(32) NULL,
        SnapshotURL nvarchar(360) NULL
    );

    SET @FileListSql =
        N'RESTORE FILELISTONLY FROM DISK = N''' +
        REPLACE(@BackupFile, N'''', N'''''') + N''';';
    INSERT INTO #BackupFiles
        EXEC sys.sp_executesql @FileListSql;

    IF NOT EXISTS (
        SELECT 1
        FROM #BackupFiles
        WHERE ISNULL(IsPresent, 1) = 1
          AND [Type] IN ('D', 'L')
    )
    BEGIN
        ;THROW 51001, N'Backup khong co tep data/log hop le.', 1;
    END;

    IF EXISTS (
        SELECT 1
        FROM #BackupFiles
        WHERE ISNULL(IsPresent, 1) = 1
          AND [Type] NOT IN ('D', 'L')
    )
    BEGIN
        ;THROW 51002, N'Backup co FILESTREAM/full-text hoac tep dac biet; script nay chi ho tro tep data/log thong thuong.', 1;
    END;

    SELECT @Moves = (
        SELECT
            N', MOVE N''' + REPLACE(LogicalName, N'''', N'''''') +
            N''' TO N''' + REPLACE(
                @RestoreDirectory + N'\' +
                @TargetDatabase + N'_' +
                CONVERT(nvarchar(20), FileId) +
                CASE
                    WHEN [Type] = 'L' THEN N'.ldf'
                    WHEN FileId = 1 THEN N'.mdf'
                    ELSE N'.ndf'
                END,
                N'''', N''''''
            ) + N''''
        FROM #BackupFiles
        WHERE ISNULL(IsPresent, 1) = 1
          AND [Type] IN ('D', 'L')
        ORDER BY FileId
        FOR XML PATH(''), TYPE
    ).value('.', 'nvarchar(max)');

    IF @Moves IS NULL OR LEN(@Moves) = 0
    BEGIN
        ;THROW 51003, N'Khong tao duoc danh sach MOVE cho tep backup.', 1;
    END;

    SET @RestoreSql =
        N'RESTORE DATABASE ' + QUOTENAME(@TargetDatabase) +
        N' FROM DISK = N''' + REPLACE(@BackupFile, N'''', N'''''') +
        N''' WITH ' + STUFF(@Moves, 1, 2, N'') +
        N', CHECKSUM, RECOVERY, STATS = 5;';
    EXEC sys.sp_executesql @RestoreSql;
    SET @RestoredHere = 1;

    SET @CheckDbSql =
        N'DBCC CHECKDB (' + QUOTENAME(@TargetDatabase, N'''') +
        N') WITH NO_INFOMSGS, ALL_ERRORMSGS;';
    EXEC sys.sp_executesql @CheckDbSql;

    IF @KeepDatabase = 0
    BEGIN
        SET @CleanupSql =
            N'ALTER DATABASE ' + QUOTENAME(@TargetDatabase) +
            N' SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE ' +
            QUOTENAME(@TargetDatabase) + N';';
        EXEC sys.sp_executesql @CleanupSql;
        PRINT N'RESTORE_TEST_SUCCESS: DBCC CHECKDB passed; temporary database was dropped.';
    END
    ELSE
    BEGIN
        PRINT N'RESTORE_TEST_SUCCESS: DBCC CHECKDB passed. Kept database: ' +
            QUOTENAME(@TargetDatabase);
    END
END TRY
BEGIN CATCH
    IF @RestoredHere = 1 AND DB_ID(@TargetDatabase) IS NOT NULL
    BEGIN
        BEGIN TRY
            SET @CleanupSql =
                N'ALTER DATABASE ' + QUOTENAME(@TargetDatabase) +
                N' SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE ' +
                QUOTENAME(@TargetDatabase) + N';';
            EXEC sys.sp_executesql @CleanupSql;
        END TRY
        BEGIN CATCH
            PRINT N'Canh bao: khong the tu dong xoa database thu nghiem sau loi. Hay kiem tra: ' +
                QUOTENAME(@TargetDatabase);
        END CATCH
    END;

    ;THROW;
END CATCH;
"@

Write-Host "Dang restore backup vao database tam $targetDatabase..."
Write-Host "SQL Server service account phai co quyen doc backup va ghi vao $restoreDatabaseDirectory."
& $sqlcmd.Source -S $SqlServer -E -b -r 1 -d master -Q $query

if ($LASTEXITCODE -ne 0) {
    throw "Restore test that bai. Kiem tra SQL Server error va thu muc $restoreDatabaseDirectory."
}

if (-not $KeepRestoredDatabase) {
    Remove-Item -LiteralPath $restoreDatabaseDirectory -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Restore test thanh cong; database tam da duoc xoa."
}
else {
    Write-Host "Database thu nghiem duoc giu lai: $targetDatabase"
}
