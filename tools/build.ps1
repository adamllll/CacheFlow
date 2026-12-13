param([string]$Tag = "")
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

function Run-Step([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed ($LASTEXITCODE)" }
}

if (!(Test-Path -LiteralPath 'build/media/ffmpeg.exe')) {
    throw 'Build media first. See tools/MEDIA.md.'
}
Run-Step uv @('sync', '--frozen', '--python', '3.12')
$python = (Resolve-Path '.venv/Scripts/python.exe').Path
$version = & $python -B releases.py
if ($LASTEXITCODE -ne 0) { throw 'Could not read version' }
if ($Tag -and $Tag -cne $version) { throw "Tag $Tag does not match $version" }

Run-Step npm.cmd @('ci','--prefix','desktop','--no-fund','--no-audit')
Run-Step npm.cmd @('run','build','--prefix','desktop')
Run-Step $python @('-B','tools/prepare.py')
Run-Step $python @('-B','-m','unittest','discover','-s','tests','-v')
Run-Step $python @('-m','PyInstaller','--noconfirm','--log-level','WARN','CacheFlow.spec')
Run-Step $python @('-B','tools/release.py')
