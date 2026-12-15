<#
.SYNOPSIS
One-command launcher for Tour of Egypt (C-AI 311 Project 07).
Verifies ports 8000 and 5173 are free, starts FastAPI (uvicorn) and Vite
directly via node (no npm.cmd wrapper), probes /api/health, and terminates
both process trees cleanly on exit.
#>

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$UvicornExe = Join-Path $BackendDir ".venv\Scripts\uvicorn.exe"
$ViteEntry = Join-Path $FrontendDir "node_modules\vite\bin\vite.js"
$BackendPort = 8000
$FrontendPort = 5173
$HealthUrl = "http://127.0.0.1:${BackendPort}/api/health"
$FrontendUrl = "http://127.0.0.1:${FrontendPort}"
$ApiDocsUrl = "http://127.0.0.1:${BackendPort}/docs"

function Test-PortInUse {
    param([int]$Port)
    $tcp = [System.Net.Sockets.TcpClient]::new()
    try {
        $iar = $tcp.BeginConnect("127.0.0.1", $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne(200, $false)) {
            $tcp.EndConnect($iar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $tcp.Dispose()
    }
}

if (-not (Test-Path $UvicornExe)) {
    throw "Backend virtualenv uvicorn not found at $UvicornExe. Run 'uv sync' or install backend dependencies first."
}
if (-not (Test-Path $ViteEntry)) {
    throw "Vite entrypoint not found at $ViteEntry. Run 'npm install' inside frontend/ first."
}
if (-not (Get-Command "node" -ErrorAction SilentlyContinue)) {
    throw "Node.js ('node') was not found on PATH."
}

foreach ($port in @($BackendPort, $FrontendPort)) {
    if (Test-PortInUse -Port $port) {
        throw "Port $port is already in use on 127.0.0.1. Stop the existing process listening on port $port before running this launcher."
    }
}

$BackendProc = $null
$FrontendProc = $null

function Stop-ProjectTree {
    param([System.Diagnostics.Process]$Process, [string]$Label)
    if ($null -eq $Process) {
        return
    }
    try {
        if (-not $Process.HasExited) {
            Write-Host "Stopping $Label (PID $($Process.Id))..." -ForegroundColor Yellow
            & taskkill /PID $Process.Id /T /F 2>$null | Out-Null
            $Process.WaitForExit(2000) | Out-Null
        }
    } catch {
        # Best-effort cleanup; ignore already-exited race.
    }
}

try {
    Write-Host "Starting Tour of Egypt FastAPI backend on http://127.0.0.1:${BackendPort} ..." -ForegroundColor Cyan
    $BackendProc = Start-Process -FilePath $UvicornExe `
        -ArgumentList "app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort" `
        -WorkingDirectory $BackendDir `
        -NoNewWindow `
        -PassThru

    Write-Host "Starting Tour of Egypt Vite frontend on $FrontendUrl ..." -ForegroundColor Cyan
    $FrontendProc = Start-Process -FilePath "node" `
        -ArgumentList "node_modules/vite/bin/vite.js", "--host", "127.0.0.1", "--port", "$FrontendPort", "--strictPort" `
        -WorkingDirectory $FrontendDir `
        -NoNewWindow `
        -PassThru

    $Healthy = $false
    for ($i = 0; $i -lt 30; $i++) {
        if ($BackendProc.HasExited) {
            throw "Backend exited prematurely with code $($BackendProc.ExitCode)."
        }
        if ($FrontendProc.HasExited) {
            throw "Frontend exited prematurely with code $($FrontendProc.ExitCode)."
        }
        try {
            $resp = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 2
            if ($resp.status -eq "ok") {
                $Healthy = $true
                Write-Host ""
                Write-Host "Tour of Egypt is ready (loaded $($resp.governorate_count) governorates)." -ForegroundColor Green
                break
            }
        } catch {
            Start-Sleep -Milliseconds 500
        }
    }

    if (-not $Healthy) {
        throw "Backend health probe failed at $HealthUrl after 15 seconds."
    }

    Write-Host "  Frontend UI : $FrontendUrl" -ForegroundColor White
    Write-Host "  API Docs    : $ApiDocsUrl" -ForegroundColor White
    Write-Host "  Health Probe: $HealthUrl" -ForegroundColor White
    Write-Host ""
    Write-Host "Press Ctrl+C to stop both servers cleanly." -ForegroundColor DarkGray

    while (-not $BackendProc.HasExited -and -not $FrontendProc.HasExited) {
        Start-Sleep -Milliseconds 500
    }
}
finally {
    Stop-ProjectTree -Process $FrontendProc -Label "Vite frontend"
    Stop-ProjectTree -Process $BackendProc -Label "FastAPI backend"
}
