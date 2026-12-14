param(
    [switch]$ValidateOnly,
    [string]$CaddyPath,
    [string]$LogFile
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$EnvFile = Join-Path $ProjectRoot ".env"
$Caddyfile = Join-Path $PSScriptRoot "Caddyfile"

if (-not (Test-Path $EnvFile)) {
    throw "Khong tim thay .env. Hay tao .env tu .env.example va dien BOOKSTORE_DOMAIN."
}

$DomainLine = Get-Content -Path $EnvFile |
    Where-Object { $_ -match '^\s*BOOKSTORE_DOMAIN\s*=' } |
    Select-Object -Last 1

if (-not $DomainLine) {
    throw "Thieu BOOKSTORE_DOMAIN trong .env."
}
$Domain = [regex]::Match($DomainLine, '^\s*BOOKSTORE_DOMAIN\s*=\s*(.*?)\s*$').Groups[1].Value
$Domain = $Domain.Trim().Trim('"').Trim("'")
if ($Domain -notmatch '^[A-Za-z0-9.-]+$' -or $Domain -eq "bookhub.example.com") {
    throw "BOOKSTORE_DOMAIN phai la hostname cong khai hop le, khong phai gia tri mau."
}

$ShopDist = Join-Path $ProjectRoot "web\dist-shop"
$AdminDist = Join-Path $ProjectRoot "web\dist-admin"
if (-not (Test-Path (Join-Path $ShopDist "storefront.html"))) {
    throw "Chua co web\dist-shop\storefront.html. Hay chay npm run build:shop trong thu muc web."
}
if (-not (Test-Path (Join-Path $AdminDist "index.html"))) {
    throw "Chua co web\dist-admin\index.html. Hay chay npm run build:admin trong thu muc web."
}

$CaddyCommand = $null
if ([string]::IsNullOrWhiteSpace($CaddyPath)) {
    $CaddyCommand = Get-Command caddy -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $CaddyCommand) {
        throw "Khong tim thay Caddy trong PATH. Cai Caddy hoac truyen -CaddyPath den caddy.exe."
    }
    $CaddyExecutable = $CaddyCommand.Source
}
else {
    if (-not (Test-Path -LiteralPath $CaddyPath -PathType Leaf)) {
        throw "Khong tim thay Caddy executable tai: $CaddyPath"
    }
    $CaddyExecutable = (Resolve-Path -LiteralPath $CaddyPath).Path
}

# Caddy reads only these non-secret process variables from this script.
$env:BOOKSTORE_DOMAIN = $Domain
$env:BOOKSTORE_SHOP_DIST = (Resolve-Path $ShopDist).Path.Replace("\", "/")
$env:BOOKSTORE_ADMIN_DIST = (Resolve-Path $AdminDist).Path.Replace("\", "/")

Write-Host "Validating Caddyfile for $Domain ..."
& $CaddyExecutable validate --config $Caddyfile --adapter caddyfile
if ($LASTEXITCODE -ne 0) {
    throw "Caddyfile validation failed."
}

if ($ValidateOnly) {
    Write-Host "Caddyfile is valid."
    return
}

Write-Host "Starting HTTPS Shop and private Admin listener ..."
Write-Host "Public Shop: https://$Domain"
Write-Host "Private Admin: http://<LAN-IP>:12345 (private IPs only)"

if ([string]::IsNullOrWhiteSpace($LogFile)) {
    & $CaddyExecutable run --config $Caddyfile --adapter caddyfile
}
else {
    $LogDirectory = Split-Path -Parent $LogFile
    if (-not [string]::IsNullOrWhiteSpace($LogDirectory)) {
        New-Item -ItemType Directory -Path $LogDirectory -Force | Out-Null
    }
    & $CaddyExecutable run --config $Caddyfile --adapter caddyfile 2>&1 |
        Tee-Object -FilePath $LogFile -Append
}

if ($LASTEXITCODE -ne 0) {
    throw "Caddy exited with code $LASTEXITCODE."
}
