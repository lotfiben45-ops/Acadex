$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSCommandPath
$logDirectory = Join-Path $env:LOCALAPPDATA "GeoCampus"
$logPath = Join-Path $logDirectory "startup.log"
$docker = "C:\Users\BENNACERI\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"
$python = "C:\Users\BENNACERI\AppData\Local\Programs\Python\Python314\python.exe"

New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null

function Write-Log {
    param([string]$Message)

    Add-Content -Path $logPath -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $Message)
}

try {
    $databaseUrl = [Environment]::GetEnvironmentVariable("DATABASE_URL", "User")
    if ([string]::IsNullOrWhiteSpace($databaseUrl)) {
        throw "DATABASE_URL is missing from the current user's environment."
    }
    if (-not (Test-Path $docker)) {
        throw "Docker CLI was not found at $docker."
    }
    if (-not (Test-Path $python)) {
        throw "Python was not found at $python."
    }

    $env:DATABASE_URL = $databaseUrl
    $env:CAMPUS_COOKIE_SECURE = "1"
    $env:CAMPUS_ALLOWED_HOSTS = "desktop-tdgec7i.tail787f98.ts.net"
    Set-Location $root

    Write-Log "Waiting for PostgreSQL."
    $deadline = (Get-Date).AddMinutes(5)
    $databaseReady = $false
    while ((Get-Date) -lt $deadline) {
        & $docker exec geocampus-db-1 pg_isready -U campus_app -d campus *> $null
        if ($LASTEXITCODE -eq 0) {
            $databaseReady = $true
            break
        }
        Start-Sleep -Seconds 5
    }
    if (-not $databaseReady) {
        throw "PostgreSQL did not become ready within five minutes."
    }

    Write-Log "Starting GeoCampus on localhost:8001."
    $serverScript = Join-Path $root "server.py"
    $stdoutPath = Join-Path $logDirectory "server.stdout.log"
    $stderrPath = Join-Path $logDirectory "server.stderr.log"
    $process = Start-Process -FilePath $python -ArgumentList ('-u "{0}" --host 127.0.0.1 --port 8001' -f $serverScript) -WorkingDirectory $root -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath -PassThru -Wait
    if ($process.ExitCode -ne 0) {
        throw "GeoCampus exited with code $($process.ExitCode)."
    }
}
catch {
    Write-Log ("Startup failed: " + $_.Exception.Message)
    throw
}
