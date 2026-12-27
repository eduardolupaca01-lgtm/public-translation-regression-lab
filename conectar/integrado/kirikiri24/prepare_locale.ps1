param([Parameter(Mandatory=$true)][string]$Archive)
$ErrorActionPreference='Stop'
if ((Get-FileHash -LiteralPath $Archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne '808ff584426d52cc775ad6406da00622f454be95bd4c8fbca42eef4b7235ad5c') {throw 'LOCALE_RELEASE_PIN'}
$parent=Split-Path -Parent $Archive
$unpack=Join-Path $parent 'locale-official-extract'
Expand-Archive -LiteralPath $Archive -DestinationPath $unpack -Force
$installer=Get-ChildItem -LiteralPath $unpack -Recurse -File -Filter LEInstaller.exe | Select-Object -First 1
if (!$installer) { throw 'LOCALE_INSTALLER_RESOURCE_MISSING' }
# Read the official signed managed assembly's resource. Do not run the
# installer, register shell extensions, or use binary deserialization.
$assembly=[Reflection.Assembly]::LoadFile($installer.FullName)
$stream=$assembly.GetManifestResourceStream('LEInstaller.Properties.Resources.resources')
if (!$stream) {throw 'LOCALE_RESOURCE_STREAM'}
$reader=[System.Resources.ResourceReader]::new($stream)
try {
    [string]$type=''
    [byte[]]$data=$null
    $reader.GetResourceData('LECommonLibrary',[ref]$type,[ref]$data)
    if ($type -ne 'ResourceTypeCode.ByteArray' -or $data.Length -lt 6) {throw "LOCALE_RESOURCE_TYPE"}
    $length=[BitConverter]::ToInt32($data,0)
    if ($length -ne $data.Length-4 -or $length -gt 4MB -or $data[4] -ne 77 -or $data[5] -ne 90) {throw 'LOCALE_RESOURCE_INVALID'}
    $dll=Join-Path $parent 'LECommonLibrary.dll'
    [IO.File]::WriteAllBytes($dll,[byte[]]($data[4..($data.Length-1)]))
    (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash.ToLowerInvariant() | Set-Content -LiteralPath (Join-Path $parent 'locale-common.sha256') -Encoding ascii
    Write-Output "KIRIKIRI_LOCALE_VERIFIED_RESOURCE_EXTRACTED"
} finally {$reader.Dispose();$stream.Dispose()}
