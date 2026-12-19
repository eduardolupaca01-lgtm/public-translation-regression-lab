param([Parameter(Mandatory=$true)][string]$HostDir)
$ErrorActionPreference = "Stop"
$root=Join-Path $env:RUNNER_TEMP ("tyrano-relay-"+[Guid]::NewGuid().ToString("N"))
$private=Join-Path $root "IA Traductora/TYRANO"
$engine=Join-Path $private "IA Traductora/.local/Rpg/engine"
New-Item -ItemType Directory -Force -Path $private,$engine,(Join-Path $private "tyrano"),(Join-Path $engine "models/opus_en_es"),(Join-Path $engine "models/opus_ja_es") | Out-Null
$hostSHA=@{}
foreach($n in @("Jugar-IA.exe","Jugar-IA.exe.config","Microsoft.Web.WebView2.Core.dll","Microsoft.Web.WebView2.WinForms.dll","WebView2Loader.dll","WebView2-LICENSE.txt")){
  $target=$n.Replace("Jugar-IA.exe","TYRANO IA.exe")
  Copy-Item -LiteralPath (Join-Path $HostDir $n) -Destination (Join-Path $private $target)
  $hostSHA[$target]=(Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $private $target)).Hash.ToLowerInvariant()
}
Copy-Item -LiteralPath (Join-Path $private "TYRANO IA.exe") -Destination (Join-Path $root "TYRANO IA.exe")
$engineSHA=@{}
foreach($n in @("IATraductora.exe","models/opus_en_es/model.bin","models/opus_ja_es/model.bin")){
  [IO.File]::WriteAllText((Join-Path $engine $n),"synthetic test")
  $engineSHA[$n]=(Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $engine $n)).Hash.ToLowerInvariant()
}
[IO.File]::WriteAllText((Join-Path $private "index.html"),"<html><head></head></html>")
[IO.File]::WriteAllText((Join-Path $private "tyrano/tyrano.js"),"/* synthetic engine marker */")
[IO.File]::WriteAllText((Join-Path $private "tyrano-assets-v2.json"),'{"schema":"ia-tyrano-assets-v2","assets":["tyrano/tyrano.js"]}')
$receipt=@{schema="ia-tyrano-desktop-v1";port=23456;tyrano_install_mode="private-inplace-v4";
  index_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $private "index.html")).Hash.ToLowerInvariant();
  tyrano_assets_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $private "tyrano-assets-v2.json")).Hash.ToLowerInvariant();
  engine_sha256=$engineSHA;host_sha256=$hostSHA}
[IO.File]::WriteAllText((Join-Path $private "web-copy-v1.json"),($receipt|ConvertTo-Json -Depth 8 -Compress))
$env:IA_TYRANO_RELAY_QA="1"
$p=Start-Process -FilePath (Join-Path $root "TYRANO IA.exe") -ArgumentList "--qa-tyrano-relay" -WorkingDirectory $root -Wait -PassThru
if($p.ExitCode -ne 0){throw "IA_TYRANO_RELAY_FAILED_$($p.ExitCode)"}
# A tampered child must be rejected before running.
[IO.File]::AppendAllText((Join-Path $private "TYRANO IA.exe"),"tampered")
$p=Start-Process -FilePath (Join-Path $root "TYRANO IA.exe") -ArgumentList "--qa-tyrano-relay" -WorkingDirectory $root -Wait -PassThru
if($p.ExitCode -ne 1){throw "IA_TYRANO_RELAY_TAMPER_NOT_REJECTED"}
Remove-Item Env:IA_TYRANO_RELAY_QA
Write-Host "IA_TYRANO_PUBLIC_EXE_RELAY_PASS"
