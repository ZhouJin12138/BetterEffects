# run5090.py look, go and clear on a Windows of GitHub, with standin.cmd in Premiere's place.
$env:PYTHONUTF8 = '1'; $r = "$env:RUNNER_TEMP\bae-premiere"; $x = "$env:APPDATA\Adobe\CEP\extensions"
$env:BPR_ROOT = $r; $env:BPR_PROFILES = "$env:RUNNER_TEMP\profiles"; $env:BPR_TURN = "$env:RUNNER_TEMP\turn.txt"; $env:BPR_KEPT = "$env:RUNNER_TEMP\kept"; $env:BPR_SCALE = '1'; $env:BPR_LEAST = '1'
$env:BPR_PREMIERE = "$r\kit\standin.cmd"; $env:BPR_BRIDGES = "$pwd\bridges"
New-Item -ItemType Directory -Force "$env:BPR_PROFILES\Profile-x\Layouts", $r, "$x\com.somebody.else", out | Out-Null
Set-Content "$env:BPR_PROFILES\Profile-x\Layouts\Workspace.xml" 'as the user left it'; Set-Content "$env:BPR_PROFILES\Profile-x\prefs" 'untouched'; Set-Content $env:BPR_TURN '别组的一行'
Copy-Item -Recurse kit "$r\kit"; Copy-Item crates/bae-interop-edit/tests/data/premiere_check.prproj "$r\kit\"; Copy-Item -Recurse program "$r\package"
$log = 'out\log.txt'
"--- look, with somebody else's turn" | Tee-Object $log
python -u "$r\kit\run5090.py" look 2>&1 | Tee-Object -Append $log
Set-Content $env:BPR_TURN '用完，空着'
"--- go" | Tee-Object -Append $log
python -u "$r\kit\run5090.py" go --film 2>&1 | Tee-Object -Append $log
"profile now: $(Get-Content "$env:BPR_PROFILES\Profile-x\Layouts\Workspace.xml")" | Tee-Object -Append $log
"--- restore" | Tee-Object -Append $log
python -u "$r\kit\run5090.py" restore 2>&1 | Tee-Object -Append $log
"profile now: $(Get-Content "$env:BPR_PROFILES\Profile-x\Layouts\Workspace.xml")" | Tee-Object -Append $log
Copy-Item "$r\*.txt" out\ -ErrorAction SilentlyContinue
foreach ($d in Get-ChildItem $r -Directory -Filter 'out-*') { foreach ($k in '*.png', '*.json', 'film.mp4', 'said.txt') { Copy-Item "$($d.FullName)\$k" out\ -ErrorAction SilentlyContinue } }
"--- clear" | Tee-Object -Append $log
python -u "$r\kit\run5090.py" clear 2>&1 | Tee-Object -Append $log
python -u kit\run5090.py forget 2>&1 | Tee-Object -Append $log
"left there: $((Get-ChildItem $x).Name -join ', '); the folder: $(Test-Path $r)" | Tee-Object -Append $log
exit 0
