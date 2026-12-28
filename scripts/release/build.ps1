<#
Builds Primnox for Windows: the engine, a check that it starts, the signed installer, and latest.json.
It publishes nothing. docs/releasing.md says what each step is for.

    powershell -ExecutionPolicy Bypass -File scripts\release\build.ps1

Needs Python 3.13 in backend\venv, Node, Rust (stable-x86_64-pc-windows-msvc) and the signing key.
ASCII only: Windows PowerShell reads a file without a mark as ANSI.
#>
param(
    [string]$Key = (Join-Path $HOME '.tauri\primnox-updater.key'),
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $root

function Step([string]$what, [scriptblock]$do) {
    Write-Host "`n== $what" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    & $do
    if ($LASTEXITCODE -ne 0) { throw "This step failed: $what. What went wrong is written above." }
}

# -- Everything it needs, before the long part -------------------------------
$tauri = Get-Content (Join-Path $root 'frontend/src-tauri/tauri.conf.json') -Raw | ConvertFrom-Json
$package = Get-Content (Join-Path $root 'frontend/package.json') -Raw | ConvertFrom-Json
$cargo = [regex]::Match((Get-Content (Join-Path $root 'frontend/src-tauri/Cargo.toml') -Raw), '(?m)^version = "([^"]+)"').Groups[1].Value
$version = $tauri.version
$python = Join-Path $root 'backend/venv/Scripts/python.exe'
$notes = Join-Path $root "scripts/release/notes/$version.md"
$missing = @()
if ($package.version -ne $version -or $cargo -ne $version) { $missing += "the same version in three files (tauri.conf.json $version, package.json $($package.version), Cargo.toml $cargo)" }
if (-not (Test-Path $notes)) { $missing += "the notes for testers: $notes" }
if (-not (Test-Path $python)) { $missing += 'backend\venv. Make it: py -3.13 -m venv backend\venv' }
if (-not (Test-Path $Key)) { $missing += "the signing key: $Key. Without it, installed copies refuse the update" }
foreach ($tool in 'node', 'npm', 'cargo', 'git') { if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { $missing += "$tool" } }
if ($missing.Count) { throw "Not started. This is missing:`n - $($missing -join "`n - ")" }
if (git status --porcelain) { throw 'Not started. There are changes here that are not committed, and the build would have them.' }
Write-Host "Primnox $version, from commit $(git rev-parse --short HEAD)"
if ($CheckOnly) { Write-Host 'Everything it needs is here.'; return }

# -- The engine --------------------------------------------------------------
Step 'Python packages' { & $python -m pip install --quiet -r backend/requirements.txt pyinstaller }
Step 'The engine (a few minutes)' {
    Push-Location backend
    try { & $python -m PyInstaller primnox_backend.spec --clean -y } finally { Pop-Location }
}
Step 'Does the engine start?' {
    $test = Join-Path ([IO.Path]::GetTempPath()) "primnox-build-$PID"
    $old = $env:PRIMNOX2_PORT, $env:PRIMNOX2_HOME
    $env:PRIMNOX2_PORT = '4155'; $env:PRIMNOX2_HOME = $test
    $engine = Start-Process (Join-Path $root 'backend/dist/primnox_backend/primnox_backend.exe') -PassThru
    try {
        $answered = $false
        for ($i = 0; $i -lt 90 -and -not $answered -and -not $engine.HasExited; $i++) {
            Start-Sleep -Seconds 1
            try { Invoke-RestMethod 'http://127.0.0.1:4155/health' -TimeoutSec 3 | Out-Null; $answered = $true } catch { }
        }
        if (-not $answered) { throw "The packaged engine did not answer. Its last words are in $test\logs\backend.log" }
        Write-Host 'It answers.'
    } finally {
        if (-not $engine.HasExited) { taskkill /F /T /PID $engine.Id | Out-Null }
        $env:PRIMNOX2_PORT, $env:PRIMNOX2_HOME = $old
        $global:LASTEXITCODE = 0
    }
    Start-Sleep -Seconds 2
    Remove-Item $test -Recurse -Force -ErrorAction SilentlyContinue
}

# -- The installer -----------------------------------------------------------
Step 'Interface packages' { npm --prefix frontend ci --no-audit --no-fund }
Step 'The signed installer (ten minutes or more)' {
    $env:RUSTUP_TOOLCHAIN = 'stable-x86_64-pc-windows-msvc'
    $env:TAURI_SIGNING_PRIVATE_KEY = Get-Content $Key -Raw
    Push-Location frontend
    try { npx tauri build --config src-tauri/tauri.bundle.conf.json --config src-tauri/tauri.release.conf.json }
    finally { Pop-Location; Remove-Item Env:TAURI_SIGNING_PRIVATE_KEY, Env:RUSTUP_TOOLCHAIN }
}
$installer = Join-Path $root "frontend/src-tauri/target/release/bundle/nsis/Primnox_${version}_x64-setup.exe"
Step 'latest.json' { & $python scripts/release/update_manifest.py --installer $installer --version $version --tag "v$version" --notes-file $notes --out (Join-Path (Split-Path $installer) 'latest.json') }

Write-Host "`nBuilt, and not published." -ForegroundColor Green
Write-Host "  $installer"
Write-Host 'Install it on this PC and try it. To publish it to everybody, follow step 4 of docs\releasing.md.'
