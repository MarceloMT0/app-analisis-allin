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

function Backup-InvalidDockerSockets {
    $localAppData = [System.IO.Path]::GetFullPath(
        [Environment]::GetFolderPath('LocalApplicationData')
    )
    $allowedPrefix = $localAppData.TrimEnd('\') + '\'
    $targets = @(
        (Join-Path $localAppData 'Docker\run'),
        (Join-Path $localAppData 'docker-secrets-engine')
    )

    wsl --shutdown
    Get-Process | Where-Object {
        $_.ProcessName -match '^Docker Desktop$|^com\.docker'
    } | Stop-Process -Force -ErrorAction SilentlyContinue

    $service = Get-Service -Name 'com.docker.service' -ErrorAction SilentlyContinue
    if ($service -and $service.Status -ne 'Stopped') {
        Stop-Service -Name 'com.docker.service' -Force
    }

    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    foreach ($target in $targets) {
        $targetFull = [System.IO.Path]::GetFullPath($target)
        if (-not $targetFull.StartsWith(
                $allowedPrefix,
                [System.StringComparison]::OrdinalIgnoreCase
            )) {
            throw "Ruta temporal fuera de AppData Local: $targetFull"
        }
        if (-not (Test-Path -LiteralPath $targetFull)) {
            continue
        }

        $backup = "$targetFull.stale-$stamp"
        Move-Item -LiteralPath $targetFull -Destination $backup
        Write-Host "Estado temporal de Docker apartado en $backup"
    }
}

if (-not (Test-DockerReady)) {
    Write-Host 'Iniciando Docker Desktop...'
    docker desktop start

    if (-not (Wait-DockerReady -TimeoutSeconds 30)) {
        Write-Host 'Docker no inicio. Reparando sockets temporales invalidos...'
        docker desktop stop *> $null
        Backup-InvalidDockerSockets
        docker desktop start

        if (-not (Wait-DockerReady -TimeoutSeconds $StartupTimeoutSeconds)) {
            throw 'Docker Desktop no quedo disponible despues de la reparacion.'
        }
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
