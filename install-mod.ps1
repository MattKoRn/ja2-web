# Local installer delegates to the normal launcher.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
& "$PSScriptRoot\Play-JA2.cmd"
exit $LASTEXITCODE
