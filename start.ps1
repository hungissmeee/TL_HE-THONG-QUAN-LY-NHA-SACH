param(
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ProjectRoot ".env"
$EnvExample = Join-Path $ProjectRoot ".env.example"

if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "Da tao .env tu .env.example. Hay kiem tra cau hinh SQL Server trong .env roi chay lai .\start.ps1."
    exit 0
}

# Preserve existing SQL settings and append only missing defaults from .env.example.
$CurrentEnv = Get-Content -Path $EnvFile -Raw
$ExistingKeys = @(
    [regex]::Matches($CurrentEnv, '(?m)^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=') |
        ForEach-Object { $_.Groups[1].Value }
)
$MissingDefaults = @()
foreach ($Line in Get-Content -Path $EnvExample) {
    if ($Line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=') {
        $Key = $Matches[1]
        if ($ExistingKeys -notcontains $Key) {
            $MissingDefaults += $Line
            $ExistingKeys += $Key
        }
    }
}
if ($MissingDefaults.Count -gt 0) {
    $Addition = [Environment]::NewLine + "# Missing defaults copied from .env.example" + [Environment]::NewLine + ($MissingDefaults -join [Environment]::NewLine)
    Add-Content -Path $EnvFile -Value $Addition
    $CurrentEnv = Get-Content -Path $EnvFile -Raw
    Write-Host "Da bo sung bien moi vao .env va giu nguyen cau hinh da co."
}

# Migrate the previous Admin default only; leave custom BOOKSTORE_VITE_PORT values untouched.
$CurrentEnv = [regex]::Replace(
    $CurrentEnv,
    '(?im)^(\s*BOOKSTORE_VITE_PORT\s*=\s*)8081(\s*(?:#.*)?)$',
    '${1}12345$2'
)
$CurrentEnv = $CurrentEnv.Replace('http://localhost:8081', 'http://localhost:12345')
$CurrentEnv = $CurrentEnv.Replace('http://127.0.0.1:8081', 'http://127.0.0.1:12345')

# HTTP-only mode: remove old HTTPS/proxy settings left by a previous deployment.
$CurrentEnv = [regex]::Replace($CurrentEnv, '(?im)^\s*BOOKSTORE_DOMAIN\s*=.*$', '')
$CurrentEnv = [regex]::Replace(
    $CurrentEnv,
    '(?im)^(\s*BOOKSTORE_(?:WEB_ALLOWED_ORIGINS|STOREFRONT_URL|VNPAY_RETURN_URL|VNPAY_IPN_URL)\s*=\s*)https://',
    '$1http://'
)
$CurrentEnv = [regex]::Replace($CurrentEnv, '(?im)^\s*BOOKSTORE_API_PROXY_HEADERS\s*=\s*(true|1|yes|on)\s*(#.*)?$', 'BOOKSTORE_API_PROXY_HEADERS=false')

# HTTP mode requires non-Secure cookies.
$CurrentEnv = [regex]::Replace($CurrentEnv, '(?im)^\s*BOOKSTORE_COOKIE_SECURE\s*=\s*(true|1|yes|on)\s*(#.*)?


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

$EscapedRoot = $ProjectRoot.Replace("'", "''")
$EscapedWeb = $WebDirectory.Replace("'", "''")
$EscapedPython = $Python.Replace("'", "''")
$BackendCommand = "Set-Location -LiteralPath '$EscapedRoot'; & '$EscapedPython' -m backend"
$AdminCommand = "Set-Location -LiteralPath '$EscapedWeb'; npm run dev:admin"
$ShopCommand = "Set-Location -LiteralPath '$EscapedWeb'; npm run dev:shop"

Write-Host "Dang mo backend, Admin va Shop trong ba cua so PowerShell rieng..."
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $AdminCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $ShopCommand
)

Write-Host "SHOP:  http://localhost:80 (BOOKSTORE_SHOP_VITE_PORT)"
Write-Host "ADMIN: http://localhost:12345 (BOOKSTORE_VITE_PORT)"
Write-Host "API:   http://127.0.0.1:8000"
Write-Host "Dung tung cua so PowerShell bang Ctrl+C khi can."
, 'BOOKSTORE_COOKIE_SECURE=false')

# Keep .env readable by python-dotenv under Windows PowerShell 5.1.
$Utf8NoBom = New-Object System.Text.UTF8Encoding -ArgumentList $false
[System.IO.File]::WriteAllText($EnvFile, $CurrentEnv, $Utf8NoBom)
Set-Content -Path $EnvFile -Value $CurrentEnv -NoNewline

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

$EscapedRoot = $ProjectRoot.Replace("'", "''")
$EscapedWeb = $WebDirectory.Replace("'", "''")
$EscapedPython = $Python.Replace("'", "''")
$BackendCommand = "Set-Location -LiteralPath '$EscapedRoot'; & '$EscapedPython' -m backend"
$AdminCommand = "Set-Location -LiteralPath '$EscapedWeb'; npm run dev:admin"
$ShopCommand = "Set-Location -LiteralPath '$EscapedWeb'; npm run dev:shop"

Write-Host "Dang mo backend, Admin va Shop trong ba cua so PowerShell rieng..."
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $AdminCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $ShopCommand
)

Write-Host "SHOP:  http://localhost:80 (BOOKSTORE_SHOP_VITE_PORT)"
Write-Host "ADMIN: http://localhost:12345 (BOOKSTORE_VITE_PORT)"
Write-Host "API:   http://127.0.0.1:8000"
Write-Host "Dung tung cua so PowerShell bang Ctrl+C khi can."
