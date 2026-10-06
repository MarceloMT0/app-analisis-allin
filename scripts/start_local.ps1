param(
    [ValidateRange(10, 300)]
    [int]$StartupTimeoutSeconds = 90
)

$ErrorActionPreference = 'Stop'
$workspaceRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $workspaceRoot '.env'
$composeFile = Join-Path $workspaceRoot 'infra\compose.yaml'

if (-not (Test-Path -LiteralPath $envFile -PathType Leaf)) {
    throw "Falta $envFile. Crealo a partir de .env.example antes de iniciar el entorno."
}

function Test-DockerReady {
    docker info *> $null
    return $LASTEXITCODE -eq 0
}

function Wait-DockerReady {
    param([int]$TimeoutSeconds)

    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-DockerReady) {
            return $true
        }
        Start-Sleep -Seconds 2
    }
    return $false
}

if (-not (Test-DockerReady)) {
    docker desktop start
    if (-not (Wait-DockerReady -TimeoutSeconds $StartupTimeoutSeconds)) {
        throw 'Docker no esta disponible. Esta copia no reinicia ni repara el Docker compartido.'
    }
}

docker compose --env-file $envFile -f $composeFile up -d
if ($LASTEXITCODE -ne 0) {
    throw 'No se pudo iniciar PostgreSQL.'
}

function Wait-PostgresHealthy {
    param([int]$TimeoutSeconds)

    $containerId = docker compose --env-file $envFile -f $composeFile ps -q postgres
    if ($LASTEXITCODE -ne 0 -or -not $containerId) {
        return $false
    }
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $health = docker inspect --format '{{.State.Health.Status}}' $containerId 2>$null
        if ($LASTEXITCODE -eq 0 -and $health -eq 'healthy') {
            return $true
        }
        if ($health -eq 'unhealthy') {
            return $false
        }
        Start-Sleep -Seconds 2
    }
    return $false
}

if (-not (Wait-PostgresHealthy -TimeoutSeconds $StartupTimeoutSeconds)) {
    docker compose --env-file $envFile -f $composeFile ps
    throw 'PostgreSQL no quedo saludable dentro del tiempo esperado.'
}

docker compose --env-file $envFile -f $composeFile ps
