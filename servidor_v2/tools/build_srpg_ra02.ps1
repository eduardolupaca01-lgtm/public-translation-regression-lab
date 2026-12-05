param([Parameter(Mandatory=$true)][string]$Output)
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pin='9326904865b913fbdc9f931c3e45056357ea1640'
$tree='c412065a464c4f6792ffe2c067e570f90acb34fb'
if (Test-Path -LiteralPath $Output) { throw 'SRPG_BUILD_EXISTS' }
New-Item -ItemType Directory -Path $Output | Out-Null
$Output=(Resolve-Path $Output).Path
$src=Join-Path $Output 'upstream'
git init $src
if ($LASTEXITCODE -ne 0) { throw 'SRPG_CODEC_FETCH' }
git -C $src remote add origin https://github.com/Sinflower/SRPG-ToolBox.git
git -C $src fetch --depth=1 origin $pin
if ($LASTEXITCODE -ne 0) { throw 'SRPG_CODEC_FETCH' }
git -C $src checkout --detach FETCH_HEAD
if ($LASTEXITCODE -ne 0) { throw 'SRPG_CODEC_CHECKOUT' }
if ((git -C $src rev-parse HEAD).Trim() -ne $pin -or (git -C $src rev-parse 'HEAD^{tree}').Trim() -ne $tree) { throw 'SRPG_CODEC_SOURCE_PIN' }
$project=Join-Path $src 'SRPG_Unpacker/SRPG_Unpacker'
# Compile the public parser as a dependency with Servidor's own narrow entry point.
# Only a temporary checkout is changed, never the upstream repository.
Copy-Item -LiteralPath (Join-Path $root 'srpg_ra/native/codec.cpp') -Destination (Join-Path $project 'SRPG_Unpacker.cpp') -Force
$bin=Join-Path $Output 'bin'
New-Item -ItemType Directory -Path $bin | Out-Null
msbuild (Join-Path $src 'SRPG_Unpacker/SRPG_Unpacker.sln') /m /v:minimal /p:Configuration=Release /p:Platform=x64 "/p:OutDir=$bin\"
if ($LASTEXITCODE -ne 0) { throw 'SRPG_CODEC_BUILD' }
$exe=Join-Path $bin 'SRPG_Unpacker.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'SRPG_CODEC_OUTPUT' }
& $exe --self-test
if ($LASTEXITCODE -ne 0) { throw 'SRPG_CODEC_SELFTEST' }
$native=Join-Path $root 'srpg_ra/native'
Copy-Item -LiteralPath $exe -Destination (Join-Path $native 'codec.exe')
$notice="SRPG-ToolBox, MIT; dependency commit $pin"+[Environment]::NewLine+(Get-Content -LiteralPath (Join-Path $src 'LICENSE') -Raw)+[Environment]::NewLine+(Get-Content -LiteralPath (Join-Path $project '3rdParty/CLI11/LICENSE') -Raw)+[Environment]::NewLine+"nlohmann/json: MIT; Copyright (c) 2013-2025 Niels Lohmann. See https://github.com/nlohmann/json/blob/develop/LICENSE.MIT"
Set-Content -LiteralPath (Join-Path $native 'codec-license.txt') -Value $notice -Encoding utf8
Push-Location $root
try {
  go build -trimpath -ldflags '-H=windowsgui' -o (Join-Path $native 'launcher.exe') ./cmd/srpg-launcher
  if ($LASTEXITCODE -ne 0) { throw 'SRPG_LAUNCHER_BUILD' }
} finally { Pop-Location }
@'
package srpgra
import _ "embed"
//go:embed native/codec.exe
var builtSRPGCodec []byte
//go:embed native/codec-license.txt
var builtSRPGLicense []byte
//go:embed native/launcher.exe
var builtSRPGLauncher []byte
func init(){nativeCodec=builtSRPGCodec;nativeLicense=builtSRPGLicense;nativeLauncher=builtSRPGLauncher}
'@ | Set-Content -LiteralPath (Join-Path $root 'srpg_ra/native_assets_generated.go') -Encoding utf8NoBOM
Write-Output 'SRPG_NATIVE_CODEC_AND_LAUNCHER_READY'
