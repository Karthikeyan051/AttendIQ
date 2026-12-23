# AI Attendance System — Single-Command Full Stack Launcher (Laptop Edition)
param(
    [switch]$Rebuild,
    [switch]$SkipDocker,
    [switch]$SkipOllama,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Continue"
$Root = $PSScriptRoot
if (-not $Root) { $Root = Split-Path -Parent $MyInvocation.MyCommand.Path }
Set-Location $Root
$env:PYTHONUTF8 = "1"

function Test-PortOpen {
    param([string]$HostName = "127.0.0.1", [int]$Port, [int]$TimeoutMs = 300)
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $iar = $client.BeginConnect($HostName, $Port, $null, $null)
        if ($iar.AsyncWaitHandle.WaitOne($TimeoutMs, $false)) {
            $client.EndConnect($iar)
            return $true
        }
        return $false
    } catch {
        return $false
    } finally {
        $client.Close()
    }
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " AI Attendance System - Single-Command Launcher" -ForegroundColor Green
Write-Host " Dashboard : http://localhost:8000/live" -ForegroundColor White
Write-Host " API Docs  : http://localhost:8000/docs" -ForegroundColor White
Write-Host " pgAdmin   : http://localhost:5050  (when Docker is up)" -ForegroundColor White
Write-Host " Ollama AI : http://localhost:11434 (Qwen 2.5 local AI)" -ForegroundColor White
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

$PythonExe = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    Write-Host "[ERROR] Virtual environment not found at $PythonExe" -ForegroundColor Red
    exit 1
}

# ── 1. PostgreSQL + pgvector & pgAdmin (Docker) ───────────────────────────────
if (-not $SkipDocker) {
    Write-Host "[1/5] Checking PostgreSQL + pgvector (port 5432)..." -ForegroundColor Cyan
    if (Test-PortOpen -Port 5432) {
        Write-Host "      PostgreSQL is already running." -ForegroundColor Green
    } else {
        $dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
        if ($dockerCmd) {
            docker info *> $null
            if ($LASTEXITCODE -eq 0) {
                $composeFile = Join-Path $Root "docker\docker-compose.yml"
                Write-Host "      Starting Docker containers (postgres, pgadmin)..." -ForegroundColor Yellow
                docker compose -f $composeFile up -d postgres pgadmin
                $pgReady = $false
                for ($i = 0; $i -lt 20; $i++) {
                    if (Test-PortOpen -Port 5432) { $pgReady = $true; break }
                    Start-Sleep -Seconds 1
                }
                if ($pgReady) {
                    Write-Host "      PostgreSQL is up. Verifying schema..." -ForegroundColor Green
                    & $PythonExe -c "from brain.db.connection import init_db; init_db()"
                } else {
                    Write-Host "      [WARN] PostgreSQL did not respond in time; falling back to JSON store." -ForegroundColor Yellow
                }
            } else {
                Write-Host "      [WARN] Docker Desktop is not running; using local JSON store fallback." -ForegroundColor Yellow
            }
        } else {
            Write-Host "      [WARN] Docker not installed; using local JSON store fallback." -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[1/5] Skipping Docker/PostgreSQL (-SkipDocker)." -ForegroundColor DarkGray
}

# ── 2. Ollama (Qwen 2.5 local AI) ─────────────────────────────────────────────
if (-not $SkipOllama) {
    Write-Host "[2/5] Checking Ollama local AI (port 11434)..." -ForegroundColor Cyan
    if (Test-PortOpen -Port 11434) {
        Write-Host "      Ollama is already running." -ForegroundColor Green
    } else {
        $ollamaExe = $null
        $ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
        if ($ollamaCmd) {
            $ollamaExe = $ollamaCmd.Source
        } elseif (Test-Path "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe") {
            $ollamaExe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
        }

        if ($ollamaExe) {
            Write-Host "      Starting Ollama in the background..." -ForegroundColor Yellow
            Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Hidden
            $ollamaReady = $false
            for ($i = 0; $i -lt 10; $i++) {
                if (Test-PortOpen -Port 11434) { $ollamaReady = $true; break }
                Start-Sleep -Seconds 1
            }
            if ($ollamaReady) {
                Write-Host "      Ollama is ready." -ForegroundColor Green
            } else {
                Write-Host "      [WARN] Ollama is still warming up in the background." -ForegroundColor Yellow
            }
        } else {
            Write-Host "      [WARN] Ollama not found; Qwen AI chat will be unavailable." -ForegroundColor Yellow
        }
    }
} else {
    Write-Host "[2/5] Skipping Ollama (-SkipOllama)." -ForegroundColor DarkGray
}

# ── 3. Frontend Production Build (auto-build if missing or outdated) ──────────
Write-Host "[3/5] Checking frontend build (frontend\dist)..." -ForegroundColor Cyan
$FrontendDir = Join-Path $Root "frontend"
$DistIndex   = Join-Path $FrontendDir "dist\index.html"
$needsBuild  = $Rebuild.IsPresent -or (-not (Test-Path $DistIndex))

if (-not $needsBuild) {
    $distTime = (Get-Item $DistIndex).LastWriteTimeUtc
    $watchItems = @(
        (Join-Path $FrontendDir "index.html"),
        (Join-Path $FrontendDir "package.json"),
        (Join-Path $FrontendDir "vite.config.ts"),
        (Join-Path $FrontendDir "tailwind.config.js")
    ) | Where-Object { Test-Path $_ }
    $srcLatest = Get-ChildItem (Join-Path $FrontendDir "src") -Recurse -File -ErrorAction SilentlyContinue |
                 Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    $cfgLatest = $watchItems | ForEach-Object { Get-Item $_ } |
                 Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    if (($srcLatest -and $srcLatest.LastWriteTimeUtc -gt $distTime) -or
        ($cfgLatest -and $cfgLatest.LastWriteTimeUtc -gt $distTime)) {
        $needsBuild = $true
    }
}

if ($needsBuild) {
    Write-Host "      Building frontend bundle..." -ForegroundColor Yellow
    Push-Location $FrontendDir
    try {
        npm run build
        if ($LASTEXITCODE -ne 0) {
            Write-Host "      [ERROR] Frontend build failed." -ForegroundColor Red
            exit $LASTEXITCODE
        }
        Write-Host "      Frontend build complete." -ForegroundColor Green
    } finally {
        Pop-Location
    }
} else {
    Write-Host "      Frontend bundle is up to date." -ForegroundColor Green
}

# ── 4. Free port 8000 if occupied by a stale process ──────────────────────────
Write-Host "[4/5] Checking port 8000..." -ForegroundColor Cyan
$stalePids = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
             Select-Object -ExpandProperty OwningProcess -Unique
if ($stalePids) {
    foreach ($p in $stalePids) {
        if ($p -and $p -ne $PID) {
            Write-Host "      Freeing port 8000 from stale process PID $p..." -ForegroundColor Yellow
            Stop-Process -Id $p -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 800
} else {
    Write-Host "      Port 8000 is free." -ForegroundColor Green
}

# ── 5. Auto-open browser once backend is healthy & start uvicorn ──────────────
if (-not $NoBrowser) {
    $browserCmd = "for (`$i = 0; `$i -lt 45; `$i++) { try { if ((Invoke-WebRequest -Uri 'http://127.0.0.1:8000/api/health' -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200) { Start-Process 'http://localhost:8000/live'; break } } catch {} Start-Sleep -Seconds 1 }"
    Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoProfile", "-WindowStyle", "Hidden", "-Command", $browserCmd) | Out-Null
}

Write-Host "[5/5] Starting FastAPI backend + GPU vision pipeline..." -ForegroundColor Green
Write-Host "      Press Ctrl+C to stop the server." -ForegroundColor DarkGray
Write-Host ""

& $PythonExe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --log-level info
