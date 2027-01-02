<#
Gives a finished installer to everybody: takes the one that GitHub built and that was tried, signs it with the key on this PC,
checks the signature as installed copies do, and uploads it to Cloudflare and to Primnox/public. Nothing is public until you
type yes, and latest.json goes up last. docs/releasing.md says what each step is for.

    powershell -ExecutionPolicy Bypass -File scripts\release\publish.ps1 -Run <number of the run> -Sha256 <of the installer>

Needs gh (signed in), rclone (with the remote "primnox"), Node, Python and the signing key. -CheckOnly says whether all of it is here.
ASCII only: Windows PowerShell reads a file without a mark as ANSI.
#>
param(
    [Parameter(Mandatory = $true)][ValidatePattern('^\d+$')][string]$Run,
    [Parameter(Mandatory = $true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$Sha256,
    [string]$Key = (Join-Path $HOME '.tauri\primnox-updater.key'),
    [switch]$CheckOnly,
    [switch]$Yes,
    [string]$Downloads = 'https://downloads.primnox.workers.dev',
    [string]$Releases = 'https://github.com/Primnox/public/releases'
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'            # with its bar, Windows PowerShell downloads at a tenth of the speed
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $root

function Step([string]$what, [scriptblock]$do) {
    Write-Host "`n== $what" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    & $do
    if ($LASTEXITCODE -ne 0) { throw "This step failed: $what. What went wrong is written above." }
}
function Same([string]$file, [string]$why) {
    $has = (Get-FileHash $file -Algorithm SHA256).Hash
    if ($has -ne $Sha256) { throw "$why It has $has, and not $Sha256." }
}

# -- Everything it needs, before anything is done ----------------------------
$version = (Get-Content 'frontend/src-tauri/tauri.conf.json' -Raw | ConvertFrom-Json).version
$tag = "v$version"
$notes = Join-Path $root "scripts/release/notes/$version.md"
$python = @('py', 'python', 'python3') | Where-Object { Get-Command $_ -ErrorAction SilentlyContinue } | Select-Object -First 1
$missing = @()
if (-not (Test-Path $notes)) { $missing += "the notes for testers: $notes" }
if (-not (Test-Path $Key)) { $missing += "the signing key: $Key. Is this the PC that has it?" }
if (-not $python) { $missing += 'Python: winget install Python.Python.3.13' }
if (-not (Get-Command npx -ErrorAction SilentlyContinue)) { $missing += 'Node: winget install OpenJS.NodeJS.LTS' }
if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { $missing += 'gh: winget install GitHub.cli' }
else {
    gh auth status | Out-Null
    if ($LASTEXITCODE -ne 0) { $missing += 'gh is not signed in: gh auth login' }
}
if (-not (Get-Command rclone -ErrorAction SilentlyContinue)) { $missing += 'rclone: winget install Rclone.Rclone, then its remote "primnox" (docs/releasing.md, the downloads on Cloudflare)' }
elseif (@(rclone listremotes) -notcontains 'primnox:') { $missing += 'the rclone remote "primnox" (docs/releasing.md, the downloads on Cloudflare)' }
if ($missing.Count) { throw "Nothing was done. This is missing:`n - $($missing -join "`n - ")" }
$before = (Invoke-RestMethod "$Downloads/latest.json").version
if ($before -eq $version) { throw "Nothing was done. $version is public already." }
Write-Host "$version, which takes the place of $before"
if ($CheckOnly) { Write-Host 'Everything it needs is here.'; return }

$out = Join-Path ([IO.Path]::GetTempPath()) "primnox-release-$version"
if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item $out -ItemType Directory | Out-Null
$name = "Primnox_${version}_x64-setup.exe"
$installer = Join-Path $out $name
$setup = Join-Path $out 'Primnox-Setup.exe'

# -- The installer, and its signature ----------------------------------------
Step 'The installer that was tried' { gh run download $Run --repo Primnox/main --name Primnox-installer --dir $out }
if (-not (Test-Path $installer)) { throw "Run $Run has no $name. Is it the run of this version?" }
Same $installer 'This is another installer than the one that was tried.'
Step 'Sign it (the key stays on this PC)' { npx --yes '@tauri-apps/cli@2.13.1' signer sign -f $Key '--password=' $installer | Out-Null }
Step 'Will installed copies take it?' {
    & $python -m venv (Join-Path $out 'venv')
    $own = Join-Path $out 'venv/Scripts/python.exe'
    & $own -m pip install --quiet --disable-pip-version-check cryptography
    & $own scripts/release/check_signature.py $installer
}
Step 'latest.json, one for each place' {
    & (Join-Path $out 'venv/Scripts/python.exe') scripts/release/update_manifest.py --installer $installer --version $version --tag $tag --notes-file $notes --out-dir $out
}
# Primnox Setup stays the same file: Windows' warning goes by it (docs/releasing.md).
Step 'Primnox Setup, as it was' { Invoke-WebRequest "$Downloads/releases/v$before/Primnox-Setup.exe" -OutFile $setup -UseBasicParsing }

# -- Up, where nobody is sent yet --------------------------------------------
Step 'To Cloudflare' {
    rclone copyto $installer "primnox:primnox-downloads/releases/$tag/$name" --progress
    if ($LASTEXITCODE -eq 0) { rclone copyto $setup "primnox:primnox-downloads/releases/$tag/Primnox-Setup.exe" }
}
Step 'Does Cloudflare give out the same file?' {
    Invoke-WebRequest "$Downloads/releases/$tag/$name" -OutFile "$installer.check" -UseBasicParsing
    Same "$installer.check" 'Cloudflare gives out another file than the one that was uploaded.'
}
$there = @(gh release list --repo Primnox/public --limit 50 --json tagName,isDraft | ConvertFrom-Json | ForEach-Object { $_ } | Where-Object { $_.tagName -eq $tag })
if ($there.Count -and -not $there[0].isDraft) { throw "GitHub has $tag already, and it is public. Cloudflare's latest.json still names $before." }
if (-not $there.Count) {
    Step 'A draft on GitHub' { gh release create $tag --repo Primnox/public --draft --title "Primnox $tag" --notes-file $notes }
}
Step 'To GitHub' { gh release upload $tag --repo Primnox/public --clobber $installer $setup (Join-Path $out 'github/latest.json') }

# -- Public ------------------------------------------------------------------
Write-Host "`nEverything is uploaded, and nobody is offered it yet." -ForegroundColor Green
if (-not $Yes -and (Read-Host "Give $version to everybody who has Primnox? Type yes") -ne 'yes') {
    Write-Host 'Not published. Run this again when you want to.'
    return
}
Step 'Public on GitHub' { gh release edit $tag --repo Primnox/public --draft=false --latest }
Step 'Public on Cloudflare' { rclone copyto (Join-Path $out 'cloudflare/latest.json') 'primnox:primnox-downloads/latest.json' }

Write-Host "`n== Do both name it?" -ForegroundColor Cyan
$wrong = @()
foreach ($place in "$Downloads/latest.json", "$Releases/latest/download/latest.json") {
    $says = ''
    foreach ($wait in 0, 5, 15, 30, 30) {           # Cloudflare's within a minute
        Start-Sleep -Seconds $wait
        $got = Invoke-WebRequest $place -UseBasicParsing
        $text = if ($got.Content -is [byte[]]) { [Text.Encoding]::UTF8.GetString($got.Content) } else { $got.Content }
        $says = ($text | ConvertFrom-Json).version
        if ($says -eq $version) { break }
    }
    Write-Host "  $place says $says"
    if ($says -ne $version) { $wrong += $place }
}
if ($wrong.Count) { throw "Published, but this still names another version: $($wrong -join ', ')" }
Remove-Item $out -Recurse -Force
Write-Host "`n$version is out." -ForegroundColor Green
