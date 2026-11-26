$ErrorActionPreference = "Stop"

$root = (Resolve-Path -LiteralPath $PSScriptRoot).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$version = (Get-Content -LiteralPath (Join-Path $root "VERSION") -Raw).Trim()
$appName = "SIC Studio"
$distPath = Join-Path $root "dist"
$buildPath = Join-Path $root "build"
$releasePath = Join-Path $root "release"
$archive = Join-Path $releasePath "SIC-Studio-$version-windows-x64.zip"

if (-not (Test-Path -LiteralPath $python)) {
    python -m venv (Join-Path $root ".venv")
}

& $python -m pip install -r (Join-Path $root "requirements-build.txt")
if ($LASTEXITCODE -ne 0) { throw "Could not install the build requirements." }

& $python -m PyInstaller --noconfirm --clean --windowed --name $appName `
    --distpath $distPath --workpath $buildPath --specpath $buildPath `
    (Join-Path $root "main.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed to build SIC Studio." }

New-Item -ItemType Directory -Path $releasePath -Force | Out-Null
if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive -Force }
Compress-Archive -Path (Join-Path $distPath "$appName\*") -DestinationPath $archive
Write-Host "Release package created: $archive"
