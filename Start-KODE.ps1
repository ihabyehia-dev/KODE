
$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$frontend = Join-Path $root 'frontend'
$website = 'http://127.0.0.1:5173'
$backendUrl = 'http://127.0.0.1:8000/openapi.json'
$ollamaUrl = 'http://127.0.0.1:11434/api/version'

function Test-Http {
    param(
        [string]$Url,
        [int]$TimeoutSeconds = 2
    )

    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec $TimeoutSeconds
        return ($response.StatusCode -eq 200)
    }
    catch {
        return $false
    }
}

function Wait-ForHttp {
    param(
        [string]$Url,
        [int]$Attempts = 60
    )

    for ($i = 0; $i -lt $Attempts; $i++) {
        if (Test-Http -Url $Url) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }

    return $false
}

function Test-Port {
    param([int]$Port)

    return [bool](
        Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    )
}

Write-Host ''
Write-Host '========================================' -ForegroundColor Yellow
Write-Host '             KODE LAUNCHER' -ForegroundColor Yellow
Write-Host '========================================' -ForegroundColor Yellow
Write-Host ''

if (-not (Test-Path $python)) {
    throw 'KODE Python environment is missing. Create .venv and install the project dependencies first.'
}

if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    throw 'Frontend dependencies are missing. Run npm.cmd ci inside the frontend directory.'
}

Write-Host '[1/4] Checking Ollama...' -ForegroundColor Cyan

if (-not (Test-Http -Url $ollamaUrl)) {
    $ollama = Get-Command ollama -ErrorAction SilentlyContinue

    if (-not $ollama) {
        Write-Warning 'Ollama is not installed. KODE will start without AI chat.'
    }
    elseif (Test-Port 11434) {
        Write-Warning 'Port 11434 is occupied but Ollama is not responding. AI chat will be unavailable.'
    }
    else {
        Start-Process -FilePath $ollama.Source -ArgumentList 'serve' -WindowStyle Hidden
        if (-not (Wait-ForHttp -Url $ollamaUrl -Attempts 30)) {
            Write-Warning 'Ollama did not become ready. AI chat will be unavailable.'
        }
    }
}

Write-Host '[2/4] Checking KODE backend...' -ForegroundColor Cyan

if (-not (Test-Http -Url $backendUrl)) {
    if (Test-Port 8000) {
        throw 'Port 8000 is occupied by another process. Close it before launching KODE.'
    }

    Start-Process `
        -FilePath $python `
        -ArgumentList '-m uvicorn catch.web.app:app --app-dir src --host 127.0.0.1 --port 8000' `
        -WorkingDirectory $root `
        -WindowStyle Hidden

    if (-not (Wait-ForHttp -Url $backendUrl)) {
        throw 'KODE backend did not become ready.'
    }
}

Write-Host '[3/4] Checking KODE frontend...' -ForegroundColor Cyan

if (-not (Test-Http -Url $website)) {
    if (Test-Port 5173) {
        throw 'Port 5173 is occupied by another process. Close it before launching KODE.'
    }

    $npm = (Get-Command npm.cmd -ErrorAction Stop).Source

    Start-Process `
        -FilePath $npm `
        -ArgumentList 'run dev -- --host 127.0.0.1 --port 5173 --strictPort' `
        -WorkingDirectory $frontend `
        -WindowStyle Hidden

    if (-not (Wait-ForHttp -Url $website)) {
        throw 'KODE frontend did not become ready.'
    }
}

Write-Host '[4/4] Opening KODE...' -ForegroundColor Cyan

Start-Process $website

Write-Host ''
Write-Host 'KODE launched successfully!' -ForegroundColor Green
Write-Host "Website: $website" -ForegroundColor Green
Write-Host ''
