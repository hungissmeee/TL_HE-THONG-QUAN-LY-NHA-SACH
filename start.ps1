param(
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ProjectRoot ".env"
$EnvExample = Join-Path $ProjectRoot ".env.example"

if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "Da tao .env tu .env.example. Hay mo .env, kiem tra cau hinh SQL Server roi chay lai .\start.ps1."
    exit 0
}

$WebDirectory = Join-Path $ProjectRoot "web"
if (-not $SkipInstall -and -not (Test-Path (Join-Path $WebDirectory "node_modules"))) {
    Write-Host "Dang cai dependencies frontend..."
    Push-Location $WebDirectory
    try {
        npm install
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
$FrontendCommand = "Set-Location -LiteralPath '$EscapedWeb'; npm run dev"

Write-Host "Dang mo backend va Vite trong hai cua so PowerShell rieng..."
Start-Process -FilePath "powershell.exe" -WorkingDirectory $ProjectRoot -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $BackendCommand
)
Start-Process -FilePath "powershell.exe" -WorkingDirectory $WebDirectory -ArgumentList @(
    "-NoExit", "-ExecutionPolicy", "Bypass", "-Command", $FrontendCommand
)

Write-Host "Frontend: http://qhung.ddns.net"
Write-Host "Backend noi bo: http://127.0.0.1:8000"
Write-Host "Dung tung cua so PowerShell backend/frontend bang Ctrl+C khi can."
