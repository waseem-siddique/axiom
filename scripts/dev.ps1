# AXIOM native local development launcher for Windows PowerShell 5.1
#
# Runs the FastAPI API, Vite web UI, and a native PostgreSQL instance without
# Docker. By default it creates an isolated PostgreSQL data directory under
# backend\.pgdata on port 5434 using the PostgreSQL binaries already installed
# on Windows. The existing Windows PostgreSQL service (port 5432) is never
# modified.
#
# Usage:
#   .\scripts\dev.ps1                 # setup (if needed) and start API + web
#   .\scripts\dev.ps1 -DemoMode       # start API + web in offline DEMO_MODE=true
#   .\scripts\dev.ps1 -Mode Setup     # prepare venv, frontend deps, DB, migrations
#   .\scripts\dev.ps1 -Mode DemoData  # fill missing quiz attempts on existing quizzes
#   .\scripts\dev.ps1 -Mode ResetDemo # reset only backend\.pgdata and local uploads
#   .\scripts\dev.ps1 -Mode Status
#   .\scripts\dev.ps1 -Mode Stop
#   .\scripts\dev.ps1 -Restart
#   .\scripts\dev.ps1 -Reload
#   .\scripts\dev.ps1 -DatabaseUrl "postgresql+psycopg://user:pass@127.0.0.1:5432/axiom_flow"
#   $env:AXIOM_NATIVE_DATABASE_URL = "postgresql+psycopg://..."
param(
    [ValidateSet("Start", "Stop", "Status", "Setup", "DemoData", "ResetDemo")]
    [string]$Mode = "Start",
    [string]$DatabaseUrl = "",
    [int]$Port = 0,
    [switch]$Restart,
    [switch]$Reload,
    [switch]$DemoMode
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$RunDir = Join-Path $Root ".run"
$StatePath = Join-Path $RunDir "dev-state.json"
$VenvDir = Join-Path $Backend ".venv"
$VenvPy = Join-Path $VenvDir "Scripts\python.exe"
$PgData = Join-Path $Backend ".pgdata"
$PgMarker = Join-Path $PgData ".axiom-dev-cluster"
$PgLog = Join-Path $PgData "server.log"
$EnvFile = Join-Path $Backend ".env"
$EnvExample = Join-Path $Backend ".env.example"

function Write-Step([string]$Message) {
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Invoke-Native {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory = "",
        [string]$InputText = ""
    )
    $oldEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if ($WorkingDirectory) { Push-Location -LiteralPath $WorkingDirectory }
        try {
            if ($InputText) {
                $lines = $InputText | & $FilePath @Arguments 2>&1
            } else {
                $lines = & $FilePath @Arguments 2>&1
            }
            $code = $LASTEXITCODE
        } finally {
            if ($WorkingDirectory) { Pop-Location }
        }
        $text = (($lines | ForEach-Object { "$_" }) -join "`n")
        return @{ Output = $text; ExitCode = $code }
    } finally {
        $ErrorActionPreference = $oldEap
    }
}

function Invoke-Streamed {
    param(
        [Parameter(Mandatory = $true)][string]$FilePath,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory = "",
        [string]$Label = ""
    )
    $oldEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        if ($WorkingDirectory) { Push-Location -LiteralPath $WorkingDirectory }
        try {
            & $FilePath @Arguments
            $code = $LASTEXITCODE
        } finally {
            if ($WorkingDirectory) { Pop-Location }
        }
    } finally {
        $ErrorActionPreference = $oldEap
    }
    if ($code -ne 0) {
        if (-not $Label) { $Label = $FilePath }
        throw "$Label failed (exit code $code)."
    }
}

function Get-EnvValue {
    param([string]$Path, [string]$Key)
    if (-not (Test-Path -LiteralPath $Path)) { return "" }
    foreach ($line in Get-Content -LiteralPath $Path) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
        $index = $trimmed.IndexOf("=")
        if ($index -lt 1) { continue }
        if ($trimmed.Substring(0, $index).Trim() -eq $Key) {
            return $trimmed.Substring($index + 1).Trim().Trim('"').Trim("'")
        }
    }
    return ""
}

function Find-PgTool {
    param([string]$Name)
    $cmd = Get-Command "$Name.exe" -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $roots = @(
        "C:\Program Files\PostgreSQL",
        "C:\Program Files (x86)\PostgreSQL"
    )
    foreach ($root in $roots) {
        if (-not (Test-Path -LiteralPath $root)) { continue }
        $dirs = Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
            Sort-Object -Property @{ Expression = { try { [double]($_.Name -replace "[^0-9.]", "") } catch { 0 } } } -Descending
        foreach ($dir in $dirs) {
            $candidate = Join-Path (Join-Path $dir.FullName "bin") "$Name.exe"
            if (Test-Path -LiteralPath $candidate) { return $candidate }
        }
    }
    return $null
}

function Test-TcpPort {
    param([string]$DbHost, [int]$TcpPort, [int]$TimeoutMs = 800)
    $client = $null
    try {
        $client = New-Object System.Net.Sockets.TcpClient
        $async = $client.BeginConnect($DbHost, $TcpPort, $null, $null)
        if (-not $async.AsyncWaitHandle.WaitOne($TimeoutMs)) { return $false }
        $client.EndConnect($async)
        return $true
    } catch {
        return $false
    } finally {
        if ($client) { try { $client.Close() } catch { } }
    }
}

function Parse-DatabaseUrl {
    param([string]$Url)
    $pattern = '^postgres(?:ql)?(?:\+[a-z0-9]+)?://([^:/@]+)(?::([^@]*))?@([^:/?]+)(?::(\d+))?/([^?]+)'
    $match = [regex]::Match($Url, $pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    if (-not $match.Success) {
        throw "Unsupported DATABASE_URL format: '$Url'. Expected postgresql+psycopg://user:password@host:port/database."
    }
    $dbPort = 5432
    if ($match.Groups[4].Success) { $dbPort = [int]$match.Groups[4].Value }
    return @{
        User = [System.Uri]::UnescapeDataString($match.Groups[1].Value)
        Password = if ($match.Groups[2].Success) { [System.Uri]::UnescapeDataString($match.Groups[2].Value) } else { "" }
        Host = $match.Groups[3].Value
        Port = $dbPort
        Database = $match.Groups[5].Value
    }
}

function Test-DatabaseConnection {
    param([string]$Url)
    $env:DATABASE_URL = $Url
    $probe = "from sqlalchemy import text; from app.db.session import engine; c = engine.connect(); c.execute(text('SELECT 1')); c.close(); print('ok')"
    $result = Invoke-Native -FilePath $VenvPy -Arguments @("-c", $probe) -WorkingDirectory $Backend
    return ($result.ExitCode -eq 0)
}

function Invoke-Psql {
    param(
        [string]$Psql,
        [string]$DbHost,
        [int]$DbPort,
        [string]$User,
        [string]$Password,
        [string]$Database,
        [string]$Sql
    )
    $oldPassword = $env:PGPASSWORD
    try {
        if ($Password) { $env:PGPASSWORD = $Password }
        else { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
        $arguments = @(
            "-h", $DbHost, "-p", "$DbPort", "-U", $User, "-d", $Database,
            "-w", "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1"
        )
        return Invoke-Native -FilePath $Psql -Arguments $arguments -InputText $Sql
    } finally {
        if ($null -eq $oldPassword) { Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue }
        else { $env:PGPASSWORD = $oldPassword }
    }
}

function Ensure-BackendEnvironment {
    if (-not (Test-Path -LiteralPath $EnvFile)) {
        if (-not (Test-Path -LiteralPath $EnvExample)) {
            throw "Missing backend\.env.example; cannot create backend\.env."
        }
        Copy-Item -LiteralPath $EnvExample -Destination $EnvFile
        Write-Host "Created backend\.env from backend\.env.example."
    }

    if (-not (Test-Path -LiteralPath $VenvPy)) {
        Write-Step "Creating backend virtual environment..."
        $pythonLauncher = Get-Command "py.exe" -ErrorAction SilentlyContinue
        $python = Get-Command "python.exe" -ErrorAction SilentlyContinue
        if ($pythonLauncher) {
            Invoke-Streamed -FilePath $pythonLauncher.Source -Arguments @("-3", "-m", "venv", $VenvDir) -Label "Python venv creation"
        } elseif ($python) {
            Invoke-Streamed -FilePath $python.Source -Arguments @("-m", "venv", $VenvDir) -Label "Python venv creation"
        } else {
            throw "Python 3 was not found. Install Python 3.11+ and rerun .\scripts\dev.ps1."
        }
    }

    $importCheck = Invoke-Native -FilePath $VenvPy -Arguments @("-c", "import fastapi, uvicorn, alembic, psycopg, sqlalchemy") -WorkingDirectory $Backend
    if ($importCheck.ExitCode -ne 0) {
        Write-Step "Installing backend dependencies..."
        Invoke-Streamed -FilePath $VenvPy -Arguments @("-m", "pip", "install", "-r", "requirements.txt") -WorkingDirectory $Backend -Label "pip install"
    }
}

function Ensure-FrontendDependencies {
    $vite = Join-Path $Frontend "node_modules\vite\package.json"
    if (Test-Path -LiteralPath $vite) { return }
    $npm = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
    if (-not $npm) { $npm = Get-Command "npm" -ErrorAction SilentlyContinue }
    if (-not $npm) {
        throw "npm was not found. Install Node.js 18+ and rerun .\scripts\dev.ps1."
    }
    Write-Step "Installing frontend dependencies..."
    Invoke-Streamed -FilePath $npm.Source -Arguments @("install") -WorkingDirectory $Frontend -Label "npm install"
}

function Start-LocalCluster {
    param([int]$ClusterPort)
    $initdb = Find-PgTool "initdb"
    $pgctl = Find-PgTool "pg_ctl"
    $psql = Find-PgTool "psql"
    if (-not $initdb -or -not $pgctl -or -not $psql) {
        throw ("PostgreSQL native tools were not found. Install PostgreSQL 16 or newer for Windows " +
            "(the installer provides initdb, pg_ctl, and psql), or set AXIOM_NATIVE_DATABASE_URL " +
            "to an existing native PostgreSQL connection URL.")
    }

    if (-not (Test-Path -LiteralPath $PgData)) {
        New-Item -ItemType Directory -Path $PgData | Out-Null
    }
    if (-not (Test-Path -LiteralPath (Join-Path $PgData "PG_VERSION"))) {
        $existing = Get-ChildItem -LiteralPath $PgData -Force -ErrorAction SilentlyContinue
        if ($existing) {
            throw "backend\.pgdata exists but is not a PostgreSQL cluster. Move or remove it before retrying."
        }
        Write-Step "Initializing native PostgreSQL cluster in backend\.pgdata..."
        $init = Invoke-Native -FilePath $initdb -Arguments @(
            "-D", $PgData, "-U", "axiom_flow", "--auth=trust", "--encoding=UTF8", "--no-locale"
        )
        if ($init.ExitCode -ne 0) {
            throw "initdb failed:`n$($init.Output)"
        }
        $config = "`n# AXIOM native development cluster (localhost only)`nlisten_addresses = '127.0.0.1'`nport = $ClusterPort`n"
        Add-Content -LiteralPath (Join-Path $PgData "postgresql.conf") -Value $config -Encoding ASCII
        Set-Content -LiteralPath $PgMarker -Value "axiom-native-dev-cluster" -Encoding ASCII
    } else {
        # Keep the configured port aligned with the launcher if the cluster was created earlier.
        $confPath = Join-Path $PgData "postgresql.conf"
        $confText = Get-Content -LiteralPath $confPath -Raw -ErrorAction SilentlyContinue
        if ($confText -notmatch "(?m)^\s*port\s*=\s*$ClusterPort\s*$") {
            if ($confText -match "(?m)^\s*port\s*=\s*\d+\s*$") {
                $confText = $confText -replace "(?m)^\s*port\s*=\s*\d+\s*$", "port = $ClusterPort"
            } else {
                $confText = $confText + "`nport = $ClusterPort`n"
            }
            if ($confText -notmatch "(?m)^\s*listen_addresses\s*=") {
                $confText = $confText + "`nlisten_addresses = '127.0.0.1'`n"
            }
            Set-Content -LiteralPath $confPath -Value $confText -Encoding ASCII
        }
    }

    $pidFile = Join-Path $PgData "postmaster.pid"
    $isRunning = $false
    if (Test-Path -LiteralPath $pidFile) {
        $pidLine = Get-Content -LiteralPath $pidFile -TotalCount 1 -ErrorAction SilentlyContinue
        $pidNumber = 0
        if ($pidLine -and [int]::TryParse($pidLine.Trim(), [ref]$pidNumber)) {
            $proc = Get-Process -Id $pidNumber -ErrorAction SilentlyContinue
            if ($proc -and (Test-TcpPort "127.0.0.1" $ClusterPort)) { $isRunning = $true }
        }
        if (-not $isRunning) {
            Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
        }
    }
    if (-not $isRunning) {
        if (Test-TcpPort "127.0.0.1" $ClusterPort) {
            throw "Port $ClusterPort is already in use. Pass -Port with a free port for AXIOM's native PostgreSQL cluster."
        }
        Write-Step "Starting native PostgreSQL cluster on 127.0.0.1:$ClusterPort..."
        $arguments = "-D `"$PgData`" -l `"$PgLog`" -w -t 60 start"
        $startProc = Start-Process -FilePath $pgctl -ArgumentList $arguments -WindowStyle Hidden -PassThru
        if (-not $startProc.WaitForExit(65000)) {
            try { $startProc.Kill() } catch { }
            throw "Timed out starting PostgreSQL. See $PgLog."
        }
        if ($startProc.ExitCode -ne 0) {
            $logTail = ""
            if (Test-Path -LiteralPath $PgLog) {
                $logTail = (Get-Content -LiteralPath $PgLog -ErrorAction SilentlyContinue | Select-Object -Last 15) -join "`n"
            }
            throw "PostgreSQL failed to start (exit $($startProc.ExitCode)).`n$logTail"
        }
        $ready = $false
        for ($i = 0; $i -lt 40; $i++) {
            if (Test-TcpPort "127.0.0.1" $ClusterPort) { $ready = $true; break }
            Start-Sleep -Milliseconds 250
        }
        if (-not $ready) { throw "PostgreSQL did not open port $ClusterPort. See $PgLog." }
    }

    $dbCheck = Invoke-Psql -Psql $psql -DbHost "127.0.0.1" -DbPort $ClusterPort -User "axiom_flow" -Password "" -Database "postgres" -Sql "SELECT 1 FROM pg_database WHERE datname = 'axiom_flow';"
    if ($dbCheck.ExitCode -ne 0) {
        throw "Could not query the AXIOM native PostgreSQL cluster:`n$($dbCheck.Output)"
    }
    if (-not $dbCheck.Output.Trim().StartsWith("1")) {
        Write-Step "Creating axiom_flow database..."
        $create = Invoke-Psql -Psql $psql -DbHost "127.0.0.1" -DbPort $ClusterPort -User "axiom_flow" -Password "" -Database "postgres" -Sql "CREATE DATABASE axiom_flow OWNER axiom_flow;"
        if ($create.ExitCode -ne 0) {
            throw "Could not create the axiom_flow database:`n$($create.Output)"
        }
    }

    $url = "postgresql+psycopg://axiom_flow:axiom_flow_local_dev@127.0.0.1:$ClusterPort/axiom_flow"
    return @{ Url = $url; Mode = "local-cluster"; Port = $ClusterPort }
}

function Ensure-NativeDatabase {
    $explicitUrl = $DatabaseUrl
    if (-not $explicitUrl) { $explicitUrl = $env:AXIOM_NATIVE_DATABASE_URL }
    if ($explicitUrl) {
        Write-Step "Checking configured native PostgreSQL connection..."
        if (-not (Test-DatabaseConnection $explicitUrl)) {
            $parts = Parse-DatabaseUrl $explicitUrl
            throw ("Could not connect to native PostgreSQL at $($parts.Host):$($parts.Port)/$($parts.Database) as '$($parts.User)'. " +
                "Start the PostgreSQL service and verify AXIOM_NATIVE_DATABASE_URL / -DatabaseUrl.")
        }
        return @{ Url = $explicitUrl; Mode = "configured"; Port = (Parse-DatabaseUrl $explicitUrl).Port }
    }

    $clusterPort = 5434
    if ($Port -gt 0) { $clusterPort = $Port }
    elseif ($env:AXIOM_NATIVE_PG_PORT) { $clusterPort = [int]$env:AXIOM_NATIVE_PG_PORT }
    return Start-LocalCluster -ClusterPort $clusterPort
}

function Ensure-DatabaseReady {
    $db = Ensure-NativeDatabase
    $env:DATABASE_URL = $db.Url
    Write-Step "Applying Alembic migrations..."
    Invoke-Streamed -FilePath $VenvPy -Arguments @("-m", "alembic", "upgrade", "head") -WorkingDirectory $Backend -Label "Alembic upgrade"
    return $db
}

function Stop-LocalCluster {
    $pgctl = Find-PgTool "pg_ctl"
    $pidFile = Join-Path $PgData "postmaster.pid"
    if (-not (Test-Path -LiteralPath $PgMarker)) { return }
    if (-not (Test-Path -LiteralPath $pidFile)) { return }
    if (-not $pgctl) {
        Write-Warning "PostgreSQL cluster is running but pg_ctl was not found; stop it manually."
        return
    }
    Write-Step "Stopping native PostgreSQL cluster..."
    $result = Invoke-Native -FilePath $pgctl -Arguments @("-D", $PgData, "-m", "fast", "-w", "stop")
    if ($result.ExitCode -ne 0) {
        Write-Warning "Could not stop native PostgreSQL cleanly:`n$($result.Output)"
    }
}

function Stop-DevProcess {
    param([int]$ProcessId, [string]$StartIso)
    if (-not $ProcessId) { return $false }
    $proc = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if (-not $proc) { return $false }
    if ($StartIso) {
        try {
            $expected = [datetime]::Parse($StartIso).ToUniversalTime()
            $actual = $proc.StartTime.ToUniversalTime()
            if ([math]::Abs(($actual - $expected).TotalSeconds) -gt 5) {
                Write-Warning "PID $ProcessId was reused by another process; leaving it running."
                return $false
            }
        } catch { }
    }
    $result = Invoke-Native -FilePath "taskkill.exe" -Arguments @("/PID", "$ProcessId", "/T", "/F")
    if ($result.ExitCode -ne 0) {
        Write-Warning "Could not stop PID $ProcessId`: $($result.Output)"
        return $false
    }
    return $true
}

function Read-DevState {
    if (-not (Test-Path -LiteralPath $StatePath)) { return $null }
    try {
        return Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Stop-DevServices {
    $state = Read-DevState
    $stopped = $false
    if ($state) {
        if (Stop-DevProcess -ProcessId ([int]$state.api_pid) -StartIso ([string]$state.api_start)) {
            Write-Host "Stopped API process $($state.api_pid)."
            $stopped = $true
        }
        if (Stop-DevProcess -ProcessId ([int]$state.web_pid) -StartIso ([string]$state.web_start)) {
            Write-Host "Stopped web process $($state.web_pid)."
            $stopped = $true
        }
    }
    Stop-LocalCluster
    if (Test-Path -LiteralPath $StatePath) {
        Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue
    }
    return $stopped
}

function Show-DevCommands {
    Write-Host "  DemoData : .\scripts\dev.ps1 -Mode DemoData"
    Write-Host "  Reset    : .\scripts\dev.ps1 -Mode ResetDemo"
    Write-Host "  Stop     : .\scripts\dev.ps1 -Mode Stop"
    Write-Host "  Restart  : .\scripts\dev.ps1 -Restart"
}

function Show-Status {
    $state = Read-DevState
    if (-not $state) {
        Write-Host "AXIOM native dev services are not tracked as running."
    } else {
        $apiProc = Get-Process -Id ([int]$state.api_pid) -ErrorAction SilentlyContinue
        $webProc = Get-Process -Id ([int]$state.web_pid) -ErrorAction SilentlyContinue
        Write-Host "API process: $(if ($apiProc) { "running (PID $($state.api_pid))" } else { "stopped" })"
        Write-Host "Web process: $(if ($webProc) { "running (PID $($state.web_pid))" } else { "stopped" })"
        Write-Host "Database mode: $($state.database_mode) (port $($state.database_port))"
    }
    if (Test-TcpPort "127.0.0.1" 8000) {
        try {
            $ready = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/readyz" -TimeoutSec 3
            Write-Host "API health: $($ready.StatusCode) $($ready.Content)"
        } catch {
            Write-Host "API port 8000 is open but /readyz did not answer."
        }
    } else {
        Write-Host "API port 8000 is not listening."
    }
    Write-Host "Web port 5173: $(if (Test-TcpPort "127.0.0.1" 5173) { "listening" } else { "not listening" })"
}

function Wait-ApiReady {
    param([int]$TimeoutSeconds = 40)
    for ($i = 0; $i -lt ($TimeoutSeconds * 2); $i++) {
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/readyz" -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return $true }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

function Show-LogTail([string]$Path, [int]$Lines = 20) {
    if (Test-Path -LiteralPath $Path) {
        $tail = Get-Content -LiteralPath $Path -ErrorAction SilentlyContinue | Select-Object -Last $Lines
        if ($tail) { Write-Host ($tail -join "`n") }
    }
}

if ($Mode -eq "Stop") {
    $stopped = Stop-DevServices
    if ($stopped) { Write-Host "AXIOM native dev services stopped." -ForegroundColor Green }
    else { Write-Host "No tracked AXIOM native dev services were running." }
    exit 0
}

if ($Mode -eq "Status") {
    Show-Status
    Show-DevCommands
    exit 0
}

if ($Mode -eq "ResetDemo") {
    if ($DatabaseUrl -or $env:AXIOM_NATIVE_DATABASE_URL) {
        throw "Refusing -Mode ResetDemo when -DatabaseUrl or AXIOM_NATIVE_DATABASE_URL points to an external PostgreSQL server. Only the isolated backend\.pgdata cluster may be reset."
    }
    Stop-DevServices | Out-Null
    if (Test-Path -LiteralPath $PgData) {
        if (-not (Test-Path -LiteralPath $PgMarker)) {
            throw "Refusing to delete '$PgData': missing marker '$PgMarker'."
        }
        Write-Step "Removing isolated AXIOM native cluster (backend\.pgdata)..."
        Remove-Item -LiteralPath $PgData -Recurse -Force
    }
    $storageDir = Join-Path $Backend "app\storage"
    if (Test-Path -LiteralPath $storageDir) {
        Write-Step "Clearing AXIOM local uploaded-file storage..."
        Get-ChildItem -LiteralPath $storageDir -Force -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
    }
    Ensure-BackendEnvironment
    $dbInfo = Ensure-DatabaseReady
    Write-Host "Reset only AXIOM's native database (backend\.pgdata) and local storage. Existing Windows PostgreSQL databases were untouched." -ForegroundColor Yellow
    Write-Host "Start freshly with: .\scripts\dev.ps1" -ForegroundColor Green
    exit 0
}

if ($Mode -eq "Start" -and $Restart) {
    Stop-DevServices | Out-Null
}

if ($Mode -eq "Start") {
    $existing = Read-DevState
    if ($existing) {
        $apiAlive = Get-Process -Id ([int]$existing.api_pid) -ErrorAction SilentlyContinue
        $webAlive = Get-Process -Id ([int]$existing.web_pid) -ErrorAction SilentlyContinue
        if ($apiAlive -and $webAlive) {
            Write-Host "AXIOM native dev services are already running." -ForegroundColor Green
            Show-Status
            Show-DevCommands
            Write-Host "Use -Restart to reload code, or -Mode Stop to stop them."
            exit 0
        }
        Stop-DevServices | Out-Null
    }
}

Ensure-BackendEnvironment
if ($Mode -eq "DemoData") {
    $dbInfo = Ensure-DatabaseReady
    $env:DATABASE_URL = $dbInfo.Url
    Write-Step "Running fill-only demo quiz attempt seeder against native PostgreSQL..."
    Push-Location $Backend
    try {
        $seedRes = Invoke-Native -FilePath $VenvPy -Arguments @("-m", "scripts.seed_demo_data") -WorkingDirectory $Backend
        if ($seedRes.Output) { Write-Host $seedRes.Output }
        if ($seedRes.ExitCode -ne 0) {
            throw "DemoData failed (exit $($seedRes.ExitCode))."
        }
    } finally {
        Pop-Location
    }
    Write-Host "Demo mode filled missing quiz attempts only. Existing marks, quizzes and attempts were left unchanged." -ForegroundColor Green
    exit 0
}

Ensure-FrontendDependencies
$dbInfo = Ensure-DatabaseReady
$env:DATABASE_URL = $dbInfo.Url

if ($Mode -eq "Setup") {
    Write-Host "AXIOM native environment is ready." -ForegroundColor Green
    Write-Host "  Database: $($dbInfo.Mode) on 127.0.0.1:$($dbInfo.Port)"
    Write-Host "  Start:    .\scripts\dev.ps1"
    exit 0
}

if (Test-TcpPort "127.0.0.1" 8000) {
    throw "Port 8000 is already in use. Stop the existing API process (or use .\scripts\dev.ps1 -Mode Stop) and retry."
}
if (Test-TcpPort "127.0.0.1" 5173) {
    throw "Port 5173 is already in use. Stop the existing web process (or use .\scripts\dev.ps1 -Mode Stop) and retry."
}

if (-not (Test-Path -LiteralPath $RunDir)) {
    New-Item -ItemType Directory -Path $RunDir | Out-Null
}
$devStdin = Join-Path $RunDir "dev.stdin"
[System.IO.File]::WriteAllText($devStdin, "")
$apiOut = Join-Path $RunDir "api.out.log"
$apiErr = Join-Path $RunDir "api.err.log"
$webOut = Join-Path $RunDir "web.out.log"
$webErr = Join-Path $RunDir "web.err.log"

Write-Step "Starting AXIOM API on http://127.0.0.1:8000..."
if ($DemoMode) {
    $env:DEMO_MODE = "true"
    $env:AXIOM_LAUNCHER_DEMO_MODE = "true"
    $env:EMAIL_MODE = "outbox"
} else {
    Remove-Item Env:AXIOM_LAUNCHER_DEMO_MODE -ErrorAction SilentlyContinue
}
$apiArgs = @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000")
if ($Reload) { $apiArgs += "--reload" }
$apiProc = Start-Process -FilePath $VenvPy -ArgumentList $apiArgs -WorkingDirectory $Backend `
    -WindowStyle Hidden -RedirectStandardInput $devStdin `
    -RedirectStandardOutput $apiOut -RedirectStandardError $apiErr -PassThru

Write-Step "Starting AXIOM web UI on http://127.0.0.1:5173..."
$nodeExe = Get-Command "node.exe" -ErrorAction SilentlyContinue
if (-not $nodeExe) { $nodeExe = Get-Command "node" -ErrorAction SilentlyContinue }
$viteBin = Join-Path $Frontend "node_modules\vite\bin\vite.js"
$oldCi = $env:CI
$env:CI = "true"
try {
    if ($nodeExe -and (Test-Path -LiteralPath $viteBin)) {
        $webArgs = @("`"$viteBin`"", "--host", "127.0.0.1", "--port", "5173")
        $webProc = Start-Process -FilePath $nodeExe.Source -ArgumentList $webArgs -WorkingDirectory $Frontend `
            -WindowStyle Hidden -RedirectStandardInput $devStdin `
            -RedirectStandardOutput $webOut -RedirectStandardError $webErr -PassThru
    } else {
        $npm = Get-Command "npm.cmd" -ErrorAction SilentlyContinue
        if (-not $npm) { $npm = Get-Command "npm" -ErrorAction SilentlyContinue }
        if (-not $npm) { throw "npm was not found. Install Node.js 18+ and retry." }
        $webProc = Start-Process -FilePath "cmd.exe" `
            -ArgumentList "/c `"`"$($npm.Source)`" run dev -- --host 127.0.0.1 --port 5173`"" `
            -WorkingDirectory $Frontend -WindowStyle Hidden -RedirectStandardInput $devStdin `
            -RedirectStandardOutput $webOut -RedirectStandardError $webErr -PassThru
    }
} finally {
    if ($null -eq $oldCi) { Remove-Item Env:CI -ErrorAction SilentlyContinue }
    else { $env:CI = $oldCi }
}

$state = [ordered]@{
    api_pid = $apiProc.Id
    web_pid = $webProc.Id
    api_start = $apiProc.StartTime.ToUniversalTime().ToString("o")
    web_start = $webProc.StartTime.ToUniversalTime().ToString("o")
    database_mode = $dbInfo.Mode
    database_port = $dbInfo.Port
    started_at = (Get-Date).ToUniversalTime().ToString("o")
}
if (Test-Path -LiteralPath $RunDir) {
    $state | ConvertTo-Json | Set-Content -LiteralPath $StatePath -Encoding UTF8
}

if (-not (Wait-ApiReady -TimeoutSeconds 45)) {
    Write-Host "API did not pass /readyz. Recent API output:" -ForegroundColor Yellow
    Show-LogTail $apiOut
    Show-LogTail $apiErr
    Stop-DevProcess -ProcessId $apiProc.Id -StartIso $state.api_start | Out-Null
    Stop-DevProcess -ProcessId $webProc.Id -StartIso $state.web_start | Out-Null
    Remove-Item -LiteralPath $StatePath -Force -ErrorAction SilentlyContinue
    throw "AXIOM API did not become ready. See $apiOut and $apiErr."
}

$webReady = $false
for ($i = 0; $i -lt 40; $i++) {
    if (Test-TcpPort "127.0.0.1" 5173) { $webReady = $true; break }
    Start-Sleep -Milliseconds 500
}

Write-Host "AXIOM native development is ready!" -ForegroundColor Green
Write-Host "  Web UI  : http://localhost:5173"
Write-Host "  API docs: http://127.0.0.1:8000/docs"
Write-Host "  Health  : http://127.0.0.1:8000/readyz"
Write-Host "  Database: $($dbInfo.Mode) native PostgreSQL on 127.0.0.1:$($dbInfo.Port)"
Write-Host "  Logs     : $RunDir"
if ($DemoMode) {
    Write-Host "  Runtime  : DEMO_MODE=true (offline deterministic AI + outbox email)" -ForegroundColor Yellow
}
Show-DevCommands
if (-not $webReady) {
    Write-Warning "Vite did not open port 5173 within 20s. Check $webOut and $webErr."
}
