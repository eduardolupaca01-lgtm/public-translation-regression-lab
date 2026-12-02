param(
    [string]$OutputDir = "dist",
    [string]$WorkerDir = "..\worker",
    [string]$UnityDir = "."
)
$ErrorActionPreference = "Stop"
python -m pip install --upgrade pyinstaller
python -m PyInstaller --noconfirm --clean --onefile --name UnityR1Runtime --paths $UnityDir --paths $WorkerDir --collect-all ctranslate2 --collect-all sentencepiece --collect-all UnityPy --hidden-import IATraductora (Join-Path $UnityDir "worker_entry.py")
if (!(Test-Path (Join-Path $OutputDir "UnityR1Runtime.exe"))) {
    throw "UNITY_R1_RUNTIME_BUILD_MISSING"
}
