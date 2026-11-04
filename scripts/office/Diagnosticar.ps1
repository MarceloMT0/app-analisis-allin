param([int]$ApiPort=8002,[int]$DatabasePort=5434,[int]$HttpsPort=8443,[string]$Root='C:\AppAllin')
$ErrorActionPreference='Stop'
$os=Get-CimInstance Win32_OperatingSystem
$computer=Get-CimInstance Win32_ComputerSystem
$principal=[Security.Principal.WindowsPrincipal]::new([Security.Principal.WindowsIdentity]::GetCurrent())
$administrator=$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$free=[IO.DriveInfo]::new([IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Root))).AvailableFreeSpace
$installed=Test-Path -LiteralPath (Join-Path $Root 'active.json')
$ports=@($ApiPort,$DatabasePort,$HttpsPort)
$listeners=@(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object LocalPort -In $ports | Select-Object LocalAddress,LocalPort,OwningProcess)
@{
    computer=$env:COMPUTERNAME; windows=$os.Caption; build=$os.BuildNumber; architecture=$os.OSArchitecture
    ram_gib=[Math]::Round($computer.TotalPhysicalMemory/1GB,1)
    disks=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | Select-Object DeviceID,Size,FreeSpace)
    administrator=$administrator
    installation_detected=$installed
    free_bytes=$free
    note='Los puertos ocupados pueden pertenecer a una instalacion existente. Verificar antes de instalar o actualizar.'
    listeners=$listeners
    services=@(Get-Service -Name '*postgres*','*allin*' -ErrorAction SilentlyContinue | Select-Object Name,Status,StartType)
    network=@(Get-NetConnectionProfile | Select-Object InterfaceAlias,NetworkCategory,IPv4Connectivity)
    timezone=(Get-TimeZone).Id
    blockers=@(
        $(if ($os.OSArchitecture -notmatch '64') {'Windows x64 requerido'})
        $(if (-not $administrator) {'Instalacion y actualizacion requieren PowerShell elevado'})
        $(if (-not $installed -and $free -lt 40GB) {'Instalacion inicial requiere 40 GiB libres'})
        $(if (-not $installed -and $listeners.Count -gt 0) {'Puertos ocupados: revisar antes de instalar'})
    ) | Where-Object {$_}
} | ConvertTo-Json -Depth 5
