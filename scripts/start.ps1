param(
    [ValidateSet("Start", "Stop", "Status", "Logs", "ResetDemo", "DemoData")]
    [string]$Mode = "Start"
)

# One PowerShell 5.1 entry point for running and demoing AXIOM.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$BackendEnv = Join-Path $Root "backend\.env"
$BackendEnvExample = Join-Path $Root "backend\.env.example"
if (-not (Test-Path -LiteralPath $BackendEnv)) {
    Copy-Item -LiteralPath $BackendEnvExample -Destination $BackendEnv
    Write-Host "Created backend\.env. Add NVIDIA_API_KEY there to enable NVIDIA NIM."
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker was not found. Install Docker Desktop, then rerun .\scripts\start.ps1."
}
if ($env:DOCKER_HOST) {
    throw "AXIOM's demo database commands require the local Docker Desktop engine; clear DOCKER_HOST before continuing."
}
$DockerContext = & docker context show
if ($LASTEXITCODE -ne 0) { throw "Could not determine the active Docker context." }
$DockerContextJson = & docker context inspect $DockerContext
if ($LASTEXITCODE -ne 0) { throw "Could not inspect the active Docker context." }
$DockerEndpoint = ($DockerContextJson | ConvertFrom-Json)[0].Endpoints.docker.Host
if (-not $DockerEndpoint -or $DockerEndpoint -notlike "npipe://*") {
    throw "AXIOM's demo database commands require a local Windows Docker Desktop context, not a remote Docker host (active context '$DockerContext' points to '$DockerEndpoint')."
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop is not running. Start it, wait until it is ready, then rerun this command."
}

function Invoke-AxiomCompose {
    param([string[]]$Arguments)
    & docker compose -f (Join-Path $Root "docker-compose.yml") -p "axiom-flow-demo" @Arguments
    if ($LASTEXITCODE -ne 0) { throw "docker compose $($Arguments -join ' ') failed." }
}

function Assert-AxiomDemoVolume {
    param([string]$VolumeName, [string]$LogicalName)
    $inspectText = & docker volume inspect $VolumeName 2>$null
    if ($LASTEXITCODE -ne 0) { return $false }
    $volumeInfo = ($inspectText | ConvertFrom-Json)[0]
    $labels = $volumeInfo.Labels
    if ($labels.'com.docker.compose.project' -ne "axiom-flow-demo" -or
        $labels.'com.docker.compose.volume' -ne $LogicalName) {
        throw "Refusing to reset volume '$VolumeName': it is not labelled as AXIOM's $LogicalName volume."
    }
    return $true
}

function Wait-AxiomReady {
    for ($Attempt = 0; $Attempt -lt 90; $Attempt++) {
        try {
            $Response = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:8000/readyz" -TimeoutSec 2
            if ($Response.StatusCode -eq 200) { return }
        } catch {
            Start-Sleep -Seconds 1
        }
    }
    & docker compose logs --tail 100 api db
    throw "AXIOM did not become ready. Check the container logs above."
}

switch ($Mode) {
    "Stop" {
        Invoke-AxiomCompose @("down")
        Write-Host "AXIOM stopped. Its database and uploaded files were kept."
        exit 0
    }
    "Status" {
        Invoke-AxiomCompose @("ps")
        exit 0
    }
    "Logs" {
        Invoke-AxiomCompose @("logs", "--follow", "--tail", "100")
        exit 0
    }
    "ResetDemo" {
        # The demo reset is limited to the two named volumes owned by this
        # Compose project. The existing Windows PostgreSQL service/database is
        # never addressed by this command.
        Invoke-AxiomCompose @("down")
        $volumes = @(
            @{ Name = "axiom-flow-demo-pgdata"; Logical = "axiom_flow_pgdata" },
            @{ Name = "axiom-flow-demo-storage"; Logical = "axiom_flow_storage" }
        )
        foreach ($volume in $volumes) {
            if (Assert-AxiomDemoVolume $volume.Name $volume.Logical) {
                & docker volume rm $volume.Name
                if ($LASTEXITCODE -ne 0) { throw "Could not remove AXIOM demo volume '$($volume.Name)'." }
            }
        }
        Write-Host "Reset only the AXIOM demo database and uploaded-file storage. Existing PostgreSQL databases were untouched." -ForegroundColor Yellow
    }
    "DemoData" {
        Invoke-AxiomCompose @("up", "--build", "--detach")
        Wait-AxiomReady
        Invoke-AxiomCompose @("exec", "-T", "api", "python", "-m", "scripts.seed_demo_data")
        Write-Host "Demo mode filled missing quiz attempts only. Existing marks, quizzes and attempts were left unchanged. Download the marks list from the classroom Marks tab and upload it to compute marks-based critical students." -ForegroundColor Green
        exit 0
    }
}

Invoke-AxiomCompose @("up", "--build", "--detach")

Wait-AxiomReady

Write-Host "AXIOM is ready." -ForegroundColor Green
Write-Host "  Web:       http://localhost:8080"
Write-Host "  API docs:  http://localhost:8000/docs"
Write-Host "  Database:  one AXIOM demo database, isolated on localhost:5433"
Write-Host "  Stop:      .\scripts\start.ps1 -Mode Stop"
Write-Host "  Reset:     .\scripts\start.ps1 -Mode ResetDemo"
Write-Host "  Demo data: .\scripts\start.ps1 -Mode DemoData"
