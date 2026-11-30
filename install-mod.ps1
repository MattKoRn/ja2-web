# Run via install-mod.cmd. No global PowerShell policy changes.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Find-DockerDesktop {
    $candidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe'),
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe')
    )
    foreach ($p in $candidates) { if (Test-Path -LiteralPath $p) { return $p } }
}
function Find-DockerCLI {
    $desktop = Find-DockerDesktop
    if ($desktop) {
        $p = Join-Path (Split-Path $desktop) 'resources\bin\docker.exe'
        if (Test-Path -LiteralPath $p) { return $p }
    }
    $cmd = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
}
function Get-LinuxEngine {
    if (-not $script:Docker) { return $false }
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $endpoint = & $script:Docker context inspect --format '{{.Endpoints.docker.Host}}' 2>$null
        if ($LASTEXITCODE -ne 0 -or "$endpoint" -notmatch '^npipe:') { return $false }
        $os = & $script:Docker info --format '{{.OSType}}' 2>$null
        return ($LASTEXITCODE -eq 0 -and "$os" -eq 'linux')
    } finally { $ErrorActionPreference = $previous }
}
function Invoke-Docker {
    & $script:Docker @args
    if ($LASTEXITCODE -ne 0) { throw "Docker command failed (exit $LASTEXITCODE): $args" }
}
function Docker-Exists {
    param([string[]]$DockerArgs)
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $script:Docker @DockerArgs 2>$null | Out-Null
        return ($LASTEXITCODE -eq 0)
    } finally { $ErrorActionPreference = $previous }
}
function Initialize-WSL {
    $wsl = Join-Path $env:SystemRoot 'System32\wsl.exe'
    if (-not (Test-Path $wsl)) { throw 'This Windows version does not provide WSL. Update Windows first.' }
    $previous = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        & $wsl --version 2>$null | Out-Null
        $hasVersion = ($LASTEXITCODE -eq 0)
    } finally { $ErrorActionPreference = $previous }
    if (-not $hasVersion) {
        Write-Host 'Setting up WSL 2 (Windows may ask for administrator approval).'
        $p = Start-Process -FilePath $wsl -ArgumentList '--install','--no-distribution' -Verb RunAs -Wait -PassThru
        if ($p.ExitCode -eq 3010 -or $p.ExitCode -eq 1641) {
            throw 'Windows must restart to finish WSL setup. Restart, then double-click install-mod.cmd again.'
        }
        if ($p.ExitCode -ne 0) { throw "WSL setup failed (exit $($p.ExitCode)). Restart if Windows requests it and rerun the installer." }
    }
}
function Install-DockerDesktop {
    Write-Host 'Downloading Docker Desktop from Docker (official x64 installer)...'
    $installer = Join-Path ([IO.Path]::GetTempPath()) ("ja2-docker-" + [Guid]::NewGuid() + ".exe")
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri 'https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe' -OutFile $installer
        $sig = Get-AuthenticodeSignature -FilePath $installer
        if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch '(^|,\s*)(CN|O)=Docker Inc\.?(,|$)') {
            throw 'Docker installer signature or publisher could not be verified. Download was not executed.'
        }
        Write-Host 'Installing Docker Desktop. Follow any Windows or Docker prompts.'
        $p = Start-Process -FilePath $installer -ArgumentList 'install','--user','--backend=wsl-2' -Wait -PassThru
        if ($p.ExitCode -eq 3010 -or $p.ExitCode -eq 1641) {
            throw 'Docker setup requires a restart. Restart Windows, then double-click install-mod.cmd again.'
        }
        if ($p.ExitCode -ne 0) { throw "Docker Desktop installation failed (exit $($p.ExitCode))." }
    } finally { Remove-Item -LiteralPath $installer -Force -ErrorAction SilentlyContinue }
}
try {
    if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -and $env:PROCESSOR_ARCHITEW6432 -ne 'AMD64') {
        throw 'This pinned JA2 builder currently requires x64 Windows.'
    }
    if (-not (Test-Path 'Dockerfile.builder') -or -not (Test-Path 'Dockerfile')) {
        throw 'Extract or clone the full JA2 Web repository before running this installer.'
    }
    Remove-Item Env:DOCKER_HOST,Env:DOCKER_CONTEXT -ErrorAction SilentlyContinue
    $script:Docker = Find-DockerCLI
    if (-not (Get-LinuxEngine)) {
        if (-not (Find-DockerDesktop)) {
            Initialize-WSL
            Install-DockerDesktop
        }
        $desktop = Find-DockerDesktop
        if (-not $desktop) { throw 'Docker Desktop was not found after installation. Restart Windows if requested, then rerun.' }
        $script:Docker = Find-DockerCLI
        Start-Process -FilePath $desktop
        Write-Host 'Waiting for Docker Desktop. Accept the Docker license and complete any first-run or WSL prompts.'
        $deadline = (Get-Date).AddMinutes(15)
        do {
            if (-not $script:Docker) { $script:Docker = Find-DockerCLI }
            if ($script:Docker -and (Docker-Exists -DockerArgs @('context','inspect','desktop-linux'))) {
                $env:DOCKER_CONTEXT = 'desktop-linux'
            }
            if (Get-LinuxEngine) { break }
            Start-Sleep -Seconds 5
        } while ((Get-Date) -lt $deadline)
        if (-not (Get-LinuxEngine)) {
            throw 'Docker Linux engine did not become ready. Check Docker Desktop for WSL, virtualization, license or restart prompts, then rerun.'
        }
    }
    Write-Host 'Docker is ready. Compiling JA2 Web...'
    if (-not (Docker-Exists -DockerArgs @('image','inspect','ja2-builder:1'))) {
        Invoke-Docker build --platform linux/amd64 -t ja2-builder:1 -f Dockerfile.builder .
    }
    Invoke-Docker build --platform linux/amd64 --build-arg CLOUD_LOCKER=0 -t ja2-web-mod:local .
    if (Docker-Exists -DockerArgs @('container','inspect','ja2-web-mod')) {
        Invoke-Docker rm -f ja2-web-mod
    }
    Invoke-Docker run -d --platform linux/amd64 --restart unless-stopped --name ja2-web-mod -p 127.0.0.1:8795:80 ja2-web-mod:local
    $url = 'http://127.0.0.1:8795/'
    $desktopFolder = [Environment]::GetFolderPath('Desktop')
    $shortcut = Join-Path $desktopFolder 'JA2 Web Mod.url'
    Set-Content -LiteralPath $shortcut -Value @('[InternetShortcut]',"URL=$url") -Encoding ASCII
    Start-Process $url
    Write-Host 'Installed. Select your legally owned JA2 Data folder in the launcher.'
    exit 0
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
