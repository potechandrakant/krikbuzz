param(
    [string]$BackupDirectory
)

$ErrorActionPreference = 'Stop'
$repositoryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ([string]::IsNullOrWhiteSpace($BackupDirectory)) {
    $BackupDirectory = Join-Path $repositoryRoot 'backups'
}
$BackupDirectory = [System.IO.Path]::GetFullPath($BackupDirectory)
New-Item -ItemType Directory -Path $BackupDirectory -Force | Out-Null

$docker = Get-Command docker -ErrorAction SilentlyContinue
if ($docker) {
    $dockerExe = $docker.Source
} else {
    $dockerExe = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe'
    if (-not (Test-Path -LiteralPath $dockerExe)) {
        throw 'Docker CLI was not found. Start Docker Desktop and ensure Docker is installed.'
    }
}

function Invoke-Docker {
    param([Parameter(Mandatory)][string[]]$Arguments)
    & $dockerExe @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Docker command failed with exit code $LASTEXITCODE."
    }
}

$timestamp = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmssZ')
$archiveName = "krikbuzz-postgres-$timestamp.dump"
$archivePath = Join-Path $BackupDirectory $archiveName
$containerArchivePath = '/tmp/krikbuzz-postgres-backup.dump'
$dumpCommand = 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f ' + $containerArchivePath + ' && test -s ' + $containerArchivePath

Push-Location $repositoryRoot
try {
    Invoke-Docker -Arguments @('compose', 'exec', '-T', 'postgres', 'sh', '-c', $dumpCommand)
    Invoke-Docker -Arguments @('compose', 'cp', "postgres:$containerArchivePath", $archivePath)
    if (-not (Test-Path -LiteralPath $archivePath) -or (Get-Item -LiteralPath $archivePath).Length -eq 0) {
        throw 'The PostgreSQL backup archive is missing or empty.'
    }
    Invoke-Docker -Arguments @('compose', 'exec', '-T', 'postgres', 'pg_restore', '--list', $containerArchivePath) | Out-Null
    Write-Output "Created and verified PostgreSQL backup: $archivePath"
} catch {
    if (Test-Path -LiteralPath $archivePath) {
        Remove-Item -LiteralPath $archivePath -Force
    }
    throw
} finally {
    try {
        & $dockerExe compose exec -T postgres rm -f $containerArchivePath 2>$null | Out-Null
    } catch {
        # The container may be stopped; its temporary backup disappears with it.
    }
    Pop-Location
}
