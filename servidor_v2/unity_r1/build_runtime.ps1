param(
    [string]$OutputDir = "dist",
    [string]$WorkerDir = "..\worker",
    [string]$UnityDir = "."
)
$ErrorActionPreference = "Stop"
$UnityDir = (Resolve-Path -LiteralPath $UnityDir).Path
$WorkerDir = (Resolve-Path -LiteralPath $WorkerDir).Path
$OutputDir = [System.IO.Path]::GetFullPath($OutputDir)
$WorkDir = Join-Path $OutputDir "work"
$SpecDir = Join-Path $OutputDir "spec"
New-Item -ItemType Directory -Force -Path $OutputDir,$WorkDir,$SpecDir | Out-Null
$ServerDir = Split-Path -Path $UnityDir -Parent
python -m PyInstaller --noconfirm --clean --onefile --console --name UnityR1Runtime --paths $ServerDir --paths $UnityDir --paths $WorkerDir --hidden-import IATraductora --collect-all ctranslate2 --collect-all sentencepiece --collect-all UnityPy --distpath $OutputDir --workpath $WorkDir --specpath $SpecDir (Join-Path $UnityDir "worker_entry.py")
if ($LASTEXITCODE -ne 0) { throw "UNITY_R1_RUNTIME_BUILD_FAILED" }
$Runtime = Join-Path $OutputDir "UnityR1Runtime.exe"
if (!(Test-Path -LiteralPath $Runtime -PathType Leaf)) { throw "UNITY_R1_RUNTIME_MISSING" }
$Header = [System.IO.File]::ReadAllBytes($Runtime)[0..1]
if ($Header[0] -ne 77 -or $Header[1] -ne 90) { throw "UNITY_R1_RUNTIME_NOT_PE" }
Write-Host "UNITY_R1_RUNTIME_BUILD_OK"
