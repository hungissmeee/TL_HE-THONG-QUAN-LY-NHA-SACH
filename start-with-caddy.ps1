param(
    [switch]$SkipInstall,
    [switch]$NoWatch
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ProjectRoot ".env"
$EnvExample = Join-Path $ProjectRoot ".env.example"

if (-not (Test-Path -LiteralPath $EnvFile)) {
    Copy-Item -LiteralPath $EnvExample -Destination $EnvFile
    Write-Host "Da tao .env tu .env.example. Hay kiem tra cau hinh SQL Server trong .env roi chay lai .\start.ps1."
    exit 0
}

# Read/write explicitly as UTF-8 so Windows PowerShell 5.1 does not save .env as UTF-16.
$CurrentEnv = [System.IO.File]::ReadAllText($EnvFile)
$ExampleLines = [System.IO.File]::ReadAllLines($EnvExample)
$ExistingKeys = @(
    [regex]::Matches($CurrentEnv, '(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=') |
        ForEach-Object { $_.Groups[1].Value }
)

$MissingDefaults = @()
foreach ($Line in $ExampleLines) {
    if ($Line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=') {
        $Key = $Matches[1]
        if ($ExistingKeys -notcontains $Key) {
            $MissingDefaults += $Line
            $ExistingKeys += $Key
        }
    }
}

if ($MissingDefaults.Count -gt 0) {
    $CurrentEnv = $CurrentEnv.TrimEnd([char]13, [char]10)
    $CurrentEnv += [Environment]::NewLine
    $CurrentEnv += "# Missing defaults copied from .env.example"
    $CurrentEnv += [Environment]::NewLine
    $CurrentEnv += ($MissingDefaults -join [Environment]::NewLine)
    Write-Host "Da bo sung bien moi vao .env va giu nguyen cau hinh da co."
}

# Keep local services on loopback. Caddy is the only public entry point.
$UpdatedLines = New-Object 'System.Collections.Generic.List[string]'
foreach ($Line in ($CurrentEnv -split "\r?\n")) {
    if ($Line -match '^\s*BOOKSTORE_DOMAIN\s*=') {
        continue
    }

    # Migrate only the previous default Admin port; move the default Shop listener from public port 80 to loopback 5173.
    if ($Line -match '^\s*BOOKSTORE_VITE_PORT\s*=\s*8081\s*(#.*)?$') {
        $Line = $Line.Replace('8081', '12345')
    }
    if ($Line -match '^\s*BOOKSTORE_VITE_HOST\s*=') {
        $Line = 'BOOKSTORE_VITE_HOST=127.0.0.1'
    }
    if ($Line -match '^\s*BOOKSTORE_SHOP_VITE_HOST\s*=') {
        $Line = 'BOOKSTORE_SHOP_VITE_HOST=127.0.0.1'
    }
    if ($Line -match '^\s*BOOKSTORE_SHOP_VITE_PORT\s*=\s*80\s*(#.*)?$') {
        $Line = 'BOOKSTORE_SHOP_VITE_PORT=5173'
    }

    # Migrate the existing local .env to the active public hostname and TEST gateway.
    $Line = [regex]::Replace(
        $Line,
        '(?i)\b[A-Za-z0-9-]+\.ddns\.net\b',
        'hungissmeee.ddns.net'
    )
    $Line = [regex]::Replace(
        $Line,
        '(?i)sandbox\.vnpayment\.vn',
        'sandbox.vnpaytest.vn'
    )

    if ($Line -match '^\s*BOOKSTORE_(WEB_ALLOWED_ORIGINS|STOREFRONT_URL|VNPAY_RETURN_URL|VNPAY_IPN_URL)\s*=') {
        $Line = $Line.Replace('http://hungissmeee.ddns.net', 'https://hungissmeee.ddns.net')
    }

    if ($Line -match '^\s*BOOKSTORE_API_PROXY_HEADERS\s*=') {
        $Line = 'BOOKSTORE_API_PROXY_HEADERS=true'
    }
    if ($Line -match '^\s*BOOKSTORE_API_FORWARDED_ALLOW_IPS\s*=') {
        $Line = 'BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1'
    }

    # Remove the retired fixed fee from existing installations.
    if ($Line -match '^\s*(?:export\s+)?BOOKSTORE_ONLINE_SHIPPING_FEE\s*=') {
        continue
    }

    # Cookie Secure is derived from the original request scheme (HTTPS Shop / HTTP Admin).
    if ($Line -match '^\s*BOOKSTORE_COOKIE_SECURE\s*=') {
        continue
    }

    $UpdatedLines.Add($Line)
}

# Create a stable Fernet key once and persist it in .env. Never print or commit it.
$KeyLine = $UpdatedLines | Where-Object { $_ -match '^\s*BOOKSTORE_SESSION_ENCRYPTION_KEY\s*=' } | Select-Object -First 1
$KeyValue = if ($KeyLine) { ($KeyLine -split '=', 2)[1].Trim().Trim('"').Trim("'") } else { "" }
if ([string]::IsNullOrWhiteSpace($KeyValue)) {
    $RandomBytes = New-Object byte[] 32
    $RandomGenerator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $RandomGenerator.GetBytes($RandomBytes) } finally { $RandomGenerator.Dispose() }
    $KeyValue = [Convert]::ToBase64String($RandomBytes).Replace('+', '-').Replace('/', '_')
    $UpdatedLines = @($UpdatedLines | Where-Object { $_ -notmatch '^\s*BOOKSTORE_SESSION_ENCRYPTION_KEY\s*=' })
    $UpdatedLines += "BOOKSTORE_SESSION_ENCRYPTION_KEY=$KeyValue"
    Write-Host "Da tao khoa ma hoa session va luu trong .env. Hay backup .env an toan."
}

$CurrentEnv = @($UpdatedLines) -join [Environment]::NewLine
$Utf8NoBom = New-Object System.Text.UTF8Encoding -ArgumentList $false
[System.IO.File]::WriteAllText($EnvFile, $CurrentEnv, $Utf8NoBom)

$OnlineUserMatch = [regex]::Match($CurrentEnv, '(?im)^\s*BOOKSTORE_ONLINE_SQL_USER\s*=\s*(.*?)\s*$')
$OnlinePasswordMatch = [regex]::Match($CurrentEnv, '(?im)^\s*BOOKSTORE_ONLINE_SQL_PASSWORD\s*=\s*(.*?)\s*$')
$OnlineUser = if ($OnlineUserMatch.Success) {
    $OnlineUserMatch.Groups[1].Value.Trim().Trim('"').Trim("'")
} else {
    ""
}
$OnlinePassword = if ($OnlinePasswordMatch.Success) {
    $OnlinePasswordMatch.Groups[1].Value.Trim().Trim('"').Trim("'")
} else {
    ""
}

if ([string]::IsNullOrWhiteSpace($OnlineUser) -or [string]::IsNullOrWhiteSpace($OnlinePassword)) {
    Write-Warning "Shop chua co SQL Login dich vu. Hay lam theo docs\ONLINE_DATABASE_SETUP.md de tao bookhub_online_api va cap nhat .env."
}

$WebDirectory = Join-Path $ProjectRoot "web"
if (-not $SkipInstall -and -not (Test-Path (Join-Path $WebDirectory "node_modules/@zxing/library/package.json"))) {
    Write-Host "Dang cai dependencies frontend..."
    Push-Location $WebDirectory
    try {
        npm install
        if ($LASTEXITCODE -ne 0) {
            throw "Khong cai duoc dependencies frontend."
        }
    }
    finally {
        Pop-Location
    }
}

$CaddyCommand = Get-Command "caddy.exe" -ErrorAction SilentlyContinue
$CaddyPath = if ($CaddyCommand) {
    $CaddyCommand.Source
} elseif (Test-Path (Join-Path $ProjectRoot "caddy.exe")) {
    Join-Path $ProjectRoot "caddy.exe"
} else {
    throw "Khong tim thay caddy.exe. Hay cai Caddy va them vao PATH, hoac dat caddy.exe tai thu muc goc repository."
}
$Caddyfile = Join-Path $ProjectRoot "Caddyfile"
if (-not (Test-Path -LiteralPath $Caddyfile)) {
    throw "Khong tim thay Caddyfile tai thu muc goc repository."
}

# Do not spawn duplicate BookHub processes when a previous start is still running.
$RequiredPorts = @(80, 443, 8000, 12345)
$PortConflicts = @()
foreach ($Port in $RequiredPorts) {
    $Listeners = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue)
    foreach ($Listener in $Listeners) {
        $Owner = Get-Process -Id $Listener.OwningProcess -ErrorAction SilentlyContinue
        $ProcessName = if ($Owner) { $Owner.ProcessName } else { "unknown" }
        $PortConflicts += "Port $Port (PID $($Listener.OwningProcess), $ProcessName)"
    }
}
if ($PortConflicts.Count -gt 0) {
    throw ("Cac cong BookHub dang duoc su dung: " + ($PortConflicts -join "; ") + ". Hay dung cac cua so/dich vu cu bang Ctrl+C roi chay lai start.ps1.")
}

Write-Host "Dang build Admin va Shop cho Caddy..."
Push-Location $WebDirectory
try {
    npm run build
    if ($LASTEXITCODE -ne 0) {
        throw "Khong build duoc frontend. Kiem tra loi Admin va Shop o tren."
    }
}
finally {
    Pop-Location
}

$AdminBuild = Join-Path $WebDirectory "dist-admin"
if (-not (Test-Path -LiteralPath (Join-Path $AdminBuild "index.html"))) {
    throw "Khong tim thay web\dist-admin\index.html sau khi build Admin."
}

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PythonCommand) {
        throw "Khong tim thay Python. Hay tao .venv hoac cai Python."
    }
    $Python = $PythonCommand.Source
}

Write-Host "Kiem tra dependencies backend..."
& $Python -c "import dotenv, fastapi, uvicorn, pyodbc, cryptography, multipart, inspect; assert 'scope' in inspect.signature(fastapi.Depends).parameters"
if ($LASTEXITCODE -ne 0) {
    $BackendRequirements = Join-Path (Join-Path $ProjectRoot "backend") "requirements.txt"
    Write-Host "Dang cai dependencies backend tu $BackendRequirements..."
    & $Python -m pip install -r $BackendRequirements
    if ($LASTEXITCODE -ne 0) {
        throw "Khong cai duoc dependencies backend."
    }
}

$EscapedRoot = $ProjectRoot.Replace("'", "''")
$EscapedWeb = $WebDirectory.Replace("'", "''")
$EscapedPython = $Python.Replace("'", "''")
$EscapedCaddy = $CaddyPath.Replace("'", "''")
$EscapedCaddyfile = $Caddyfile.Replace("'", "''")
$BackendCommand = "`$Host.UI.RawUI.WindowTitle = 'BookHub - Backend API'; Set-Location -LiteralPath '$EscapedRoot'; & '$EscapedPython' -m backend"
$AdminServerScript = Join-Path (Join-Path $ProjectRoot 'scripts') 'serve_admin.py'
if (-not (Test-Path -LiteralPath $AdminServerScript)) {
    throw "Khong tim thay scripts\serve_admin.py."
}
$EscapedAdminServer = $AdminServerScript.Replace("'", "''")
$AdminCommand = "`$Host.UI.RawUI.WindowTitle = 'BookHub - Admin'; Set-Location -LiteralPath '$EscapedRoot'; & '$EscapedPython' '$EscapedAdminServer'"
$CaddyCommandLine = "`$Host.UI.RawUI.WindowTitle = 'BookHub - Caddy HTTPS'; Set-Location -LiteralPath '$EscapedRoot'; & '$EscapedCaddy' run --config '$EscapedCaddyfile' --adapter caddyfile"

Write-Host "Kiem tra Caddyfile..."
Push-Location $ProjectRoot
try {
    & $CaddyPath validate --config $Caddyfile --adapter caddyfile
    if ($LASTEXITCODE -ne 0) {
        throw "Caddyfile khong hop le."
    }
}
finally {
    Pop-Location
}

Write-Host "Dang mo backend, Admin static server va Caddy..."
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $AdminCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $CaddyCommandLine
)

if (-not $NoWatch) {
    $WatchCommand = "`$Host.UI.RawUI.WindowTitle = 'BookHub - Auto Build'; Set-Location -LiteralPath '$EscapedWeb'; npm run watch:public"
    Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
        "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $WatchCommand
    )
    Write-Host "Giu cua so Auto Build mo de tu cap nhat Shop va Admin. Dung theo doi bang Ctrl+C."
}

Write-Host "SHOP:  https://hungissmeee.ddns.net (Caddy HTTPS)"
Write-Host "ADMIN: https://hungissmeee.ddns.net/admin/ (Caddy HTTPS; upstream 127.0.0.1:12345)"
Write-Host "API:   http://127.0.0.1:8000 (chi loopback)"
Write-Host "Giu cua so Caddy mo de HTTPS va Shop hoat dong; dung bang Ctrl+C."
