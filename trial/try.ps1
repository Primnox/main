$ErrorActionPreference = "Continue"
$t = Get-Content trial\sign.txt -Raw
function Paste($what) { Write-Host "R ## $what"; $t | powershell -NoProfile -ExecutionPolicy Restricted -Command - 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match 'STOP|DONE|rror|cannot|disabled' } | ForEach-Object { Write-Host "R   $_" } }
New-Item "$HOME\.tauri", "$HOME\Downloads" -ItemType Directory -Force | Out-Null
Paste 'without the key'
npx.cmd --yes '@tauri-apps/cli@2.13.1' signer generate -w "$HOME\.tauri\primnox-updater.key" --ci '--password=' | Out-Null
Paste 'with it'
$sig = "$HOME\Downloads\Primnox_2.0.0-alpha.7.5_x64-setup.exe.sig"; $c = Get-Clipboard -Raw
Write-Host "R clipboard is the signature: $($c.Trim() -eq (Get-Content $sig -Raw).Trim()), $($c.Trim().Length) letters, lines $(@($c.Trim() -split "`n").Count)"
$conf = 'frontend\src-tauri\tauri.conf.json'; $old = (Get-Content $conf -Raw | ConvertFrom-Json).plugins.updater.pubkey
[IO.File]::WriteAllText((Resolve-Path $conf), (Get-Content $conf -Raw).Replace($old, (Get-Content "$HOME\.tauri\primnox-updater.key.pub" -Raw).Trim()))
python -m pip install -q cryptography; python scripts\release\check_signature.py "$HOME\Downloads\Primnox_2.0.0-alpha.7.5_x64-setup.exe" 2>&1 | ForEach-Object { Write-Host "R $_" }
exit 0
