param(
    [switch]$SkipInstall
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

# Keep Admin on LAN HTTP while the public Shop is served by Caddy over HTTPS.
$UpdatedLines = New-Object 'System.Collections.Generic.List[string]'
foreach ($Line in ($CurrentEnv -split "\r?\n")) {
    if ($Line -match '^\s*BOOKSTORE_DOMAIN\s*=') {
        continue
    }

    # Migrate only the previous default Admin port; move the default Shop listener from public port 80 to loopback 5173.
    if ($Line -match '^\s*BOOKSTORE_VITE_PORT\s*=\s*8081\s*(#.*)?$') {
        $Line = $Line.Replace('8081', '12345')
    }
    if ($Line -match '^\s*BOOKSTORE_SHOP_VITE_HOST\s*=') {
        $Line = 'BOOKSTORE_SHOP_VITE_HOST=127.0.0.1'
    }
    if ($Line -match '^\s*BOOKSTORE_SHOP_VITE_PORT\s*=\s*80\s*(#.*)?$') {
        $Line = 'BOOKSTORE_SHOP_VITE_PORT=5173'
    }

    if ($Line -match '^\s*BOOKSTORE_WEB_ALLOWED_ORIGINS\s*=') {
        $Line = 'BOOKSTORE_WEB_ALLOWED_ORIGINS=http://qhung.ddns.net,http://localhost:12345,http://127.0.0.1:12345,http://localhost:80,http://127.0.0.1:80,http://localhost:5173,http://127.0.0.1:5173'
    }
    if ($Line -match '^\s*BOOKSTORE_STOREFRONT_URL\s*=') {
        $Line = 'BOOKSTORE_STOREFRONT_URL=http://qhung.ddns.net'
    }
    if ($Line -match '^\s*BOOKSTORE_VNPAY_RETURN_URL\s*=') {
        $Line = 'BOOKSTORE_VNPAY_RETURN_URL=http://qhung.ddns.net/api/v1/storefront/payments/vnpay/return'
    }
    if ($Line -match '^\s*BOOKSTORE_SHOP_SERVER_HOST\s*=') {
        $Line = 'BOOKSTORE_SHOP_SERVER_HOST=0.0.0.0'
    }
    if ($Line -match '^\s*BOOKSTORE_SHOP_SERVER_PORT\s*=') {
        $Line = 'BOOKSTORE_SHOP_SERVER_PORT=80'
    }

    if ($Line -match '^\s*BOOKSTORE_API_PROXY_HEADERS\s*=') {
        $Line = 'BOOKSTORE_API_PROXY_HEADERS=true'
    }
    if ($Line -match '^\s*BOOKSTORE_API_FORWARDED_ALLOW_IPS\s*=') {
        $Line = 'BOOKSTORE_API_FORWARDED_ALLOW_IPS=127.0.0.1'
    }

    # Cookie Secure is derived from the original request scheme (HTTPS Shop / HTTP Admin).
    if ($Line -match '^\s*BOOKSTORE_COOKIE_SECURE\s*=') {
        continue
    }

    $UpdatedLines.Add($Line)
}

$CurrentEnv = [string]::Join([Environment]::NewLine, $UpdatedLines.ToArray())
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
if (-not $SkipInstall -and -not (Test-Path (Join-Path $WebDirectory "node_modules"))) {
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

$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $PythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (-not $PythonCommand) {
        throw "Khong tim thay Python. Hay tao .venv hoac cai Python."
    }
    $Python = $PythonCommand.Source
}

Write-Host "Kiem tra dependencies backend..."
& $Python -c "import dotenv, fastapi, uvicorn, pyodbc"
if ($LASTEXITCODE -ne 0) {
    $BackendRequirements = Join-Path (Join-Path $ProjectRoot "backend") "requirements.txt"
    Write-Host "Dang cai dependencies backend tu $BackendRequirements..."
    & $Python -m pip install -r $BackendRequirements
    if ($LASTEXITCODE -ne 0) {
        throw "Khong cai duoc dependencies backend."
    }
}

$NodeCommand = Get-Command "node.exe" -ErrorAction SilentlyContinue
if (-not $NodeCommand) { $NodeCommand = Get-Command "node" -ErrorAction SilentlyContinue }
if (-not $NodeCommand) { throw "Khong tim thay Node.js. Hay cai Node.js 20+ va mo lai PowerShell." }

Write-Host "Dang build Shop..."
Push-Location $WebDirectory
try {
    npm run build:shop
    if ($LASTEXITCODE -ne 0) { throw "Khong build duoc Shop frontend." }
    & $NodeCommand.Source --check (Join-Path $WebDirectory "shop-server.mjs")
    if ($LASTEXITCODE -ne 0) { throw "Shop HTTP server co loi cu phap." }
}
finally { Pop-Location }

# Port 80 is the public HTTP entry point. Stop the old Caddy/Shop process manually first.
$Port80Listener = @()
try {
    $Port80Listener = Get-NetTCPConnection -State Listen -LocalPort 80 -ErrorAction Stop |
        Select-Object -First 1
} catch {
    # Older Windows installations may not expose Get-NetTCPConnection.
}
if ($Port80Listener) {
    throw "Cong 80 dang duoc PID $($Port80Listener.OwningProcess) su dung. Hay dung Caddy/Shop cu roi chay lai .\start.ps1."
}

$EscapedRoot = $ProjectRoot.Replace("'", "''")
$EscapedWeb = $WebDirectory.Replace("'", "''")
$EscapedPython = $Python.Replace("'", "''")
$EscapedNode = $NodeCommand.Source.Replace("'", "''")
$BackendCommand = "Set-Location -LiteralPath '$EscapedRoot'; & '$EscapedPython' -m backend"
$AdminCommand = "Set-Location -LiteralPath '$EscapedWeb'; npm run dev:admin"
$ShopCommand = "Set-Location -LiteralPath '$EscapedWeb'; & '$EscapedNode' 'shop-server.mjs'"

$env:BOOKSTORE_SHOP_SERVER_HOST = "0.0.0.0"
$env:BOOKSTORE_SHOP_SERVER_PORT = "80"
$env:BOOKSTORE_API_TARGET = "http://127.0.0.1:8000"

Write-Host "Dang mo backend, Admin va Shop HTTP trong ba cua so PowerShell rieng..."
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $AdminCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $ShopCommand
)

Write-Host "SHOP:  http://qhung.ddns.net (HTTP port 80)"
Write-Host "ADMIN: http://localhost:12345 (BOOKSTORE_VITE_PORT) - chi truy cap trong LAN"
Write-Host "API:   http://127.0.0.1:8000 (chi loopback, Shop proxy /api/*)"
Write-Host "Giu cua so Shop HTTP mo de phuc vu website; dung bang Ctrl+C."
