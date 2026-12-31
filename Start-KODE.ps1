$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$frontendIndex = Join-Path $frontend 'dist\index.html'
$website = 'http://127.0.0.1:8000'
$healthUrl = "$website/api/health"
$ollamaUrl = 'http://127.0.0.1:11434/api/version'

function Test-Http {
    param([string]$Url, [int]$TimeoutSeconds = 2)
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSeconds
        return ($response.StatusCode -eq 200)
    }
    catch { return $false }
}

function Wait-ForHttp {
    param([string]$Url, [int]$Attempts = 60)
    for ($i = 0; $i -lt $Attempts; $i++) {
        if (Test-Http -Url $Url) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Test-Port {
    param([int]$Port)
    return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

Write-Host '=== KODE LOCAL WORKSPACE ===' -ForegroundColor Yellow
if (-not (Test-Path $python)) {
    throw 'KODE Python environment missing. Create .venv and run: .\.venv\Scripts\python.exe -m pip install -e ".[runtime,web]"'
}

# Build before backend import: FastAPI discovers the packaged SPA assets at startup.
if (-not (Test-Path $frontendIndex)) {
    $npm = (Get-Command npm.cmd -ErrorAction SilentlyContinue)
    if (-not $npm) { throw 'Node.js/npm are required for the initial frontend build. Install Node 22.18+.' }
    if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
        Write-Host 'Installing local frontend dependencies...' -ForegroundColor Cyan
        & $npm.Source ci --prefix $frontend
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
    }
    Write-Host 'Building KODE production UI...' -ForegroundColor Cyan
    & $npm.Source run build --prefix $frontend
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $frontendIndex)) { throw 'Frontend production build failed.' }
}

if (-not (Test-Http -Url $ollamaUrl)) {
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue
    if ($ollama -and -not (Test-Port 11434)) {
        Write-Host 'Starting optional local Ollama...' -ForegroundColor Cyan
        Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Hidden
        if (-not (Wait-ForHttp -Url $ollamaUrl -Attempts 30)) {
            Write-Warning 'Ollama did not become ready. Non-AI features remain available.'
        }
    }
    else { Write-Warning 'Ollama unavailable. Non-AI features remain available.' }
}

if (-not (Test-Http -Url $healthUrl)) {
    if (Test-Port 8000) { throw 'Port 8000 is occupied by another application.' }
    Write-Host 'Starting local KODE backend and production frontend...' -ForegroundColor Cyan
    Start-Process -FilePath $python -ArgumentList '-m uvicorn catch.web.app:app --app-dir src --host 127.0.0.1 --port 8000' -WorkingDirectory $root -WindowStyle Hidden
    if (-not (Wait-ForHttp -Url $healthUrl)) { throw 'KODE backend failed to start. Run uvicorn in a visible terminal for details.' }
}

try {
    $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 3
    if ($health.service -ne 'kode') { throw 'Another or outdated backend is running on port 8000. Stop it and relaunch KODE.' }
}
catch { throw "Could not verify KODE backend identity: $_" }

if (-not (Test-Http -Url $website)) {
    throw 'Production frontend is unavailable. Stop any outdated backend and relaunch KODE.'
}

Start-Process $website
Write-Host "KODE ready at $website" -ForegroundColor Green
Write-Host 'Workspace data is stored under ~/.kode/data unless KODE_DATA_DIR is set.'
