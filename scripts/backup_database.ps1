param(
    [string]$SqlServer = "localhost",
    [string]$Database = "CSDLQLNHASACH",
    [string]$BackupDirectory = "C:\SQLBackups\BookHub",
    [int]$RetentionDays = 14
)

$ErrorActionPreference = "Stop"

if ($RetentionDays -lt 1) {
    throw "RetentionDays phai lon hon 0."
}

$sqlcmd = Get-Command "sqlcmd.exe" -ErrorAction SilentlyContinue
if (-not $sqlcmd) {
    $sqlcmd = Get-Command "sqlcmd" -ErrorAction SilentlyContinue
}
if (-not $sqlcmd) {
    throw "Khong tim thay sqlcmd. Cai Microsoft SQL Server Command Line Utilities."
}

New-Item -ItemType Directory -Path $BackupDirectory -Force | Out-Null
$timestamp = [DateTimeOffset]::UtcNow.ToOffset([TimeSpan]::FromHours(7)).ToString("yyyyMMdd-HHmmss")
$backupPath = Join-Path $BackupDirectory "$Database-$timestamp.bak"
$sqlPath = $backupPath.Replace("'", "''")
$sqlDatabase = $Database.Replace("]", "]]")

$query = @"
BACKUP DATABASE [$sqlDatabase]
TO DISK = N'$sqlPath'
WITH COPY_ONLY, INIT, CHECKSUM, COMPRESSION, STATS = 10;

RESTORE VERIFYONLY
FROM DISK = N'$sqlPath'
WITH CHECKSUM;
"@

Write-Host "Dang backup $Database tren $SqlServer..."
& $sqlcmd.Source -S $SqlServer -E -b -r 1 -Q $query
if ($LASTEXITCODE -ne 0) {
    throw "Backup/RESTORE VERIFYONLY that bai. Khong xoa cac ban backup cu."
}

$cutoff = [DateTime]::UtcNow.AddDays(-$RetentionDays)
Get-ChildItem -LiteralPath $BackupDirectory -Filter "$Database-*.bak" -File |
    Where-Object { $_.LastWriteTimeUtc -lt $cutoff } |
    Remove-Item -Force

Write-Host "Backup da duoc xac minh: $backupPath"
Write-Host "Luu y: RESTORE VERIFYONLY khong thay the buoi dien tap restore vao database rieng."
