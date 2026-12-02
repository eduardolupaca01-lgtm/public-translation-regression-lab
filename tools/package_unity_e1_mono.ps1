param(
    [Parameter(Mandatory=$true)][string]$PluginPath,
    [Parameter(Mandatory=$true)][string]$OutputDirectory
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$ManifestPath = Join-Path $RepoRoot "unity_e1/loader/bepinex5-assets.json"
$Manifest = Get-Content -Raw -Path $ManifestPath | ConvertFrom-Json
$PluginPath = (Resolve-Path $PluginPath).Path
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$LicenseDirectory = Join-Path $RepoRoot "unity_e1/third_party"

$Notices = @"
Unity E1 Mono adapter package
==============================

This package contains the Unity E1 Mono adapter and the official BepInEx
$($Manifest.version) loader distribution. BepInEx is a third-party project
distributed under LGPL-2.1. UnityDoorstop is distributed under its MIT license.
See THIRD_PARTY_LICENSES for license texts.

BepInEx source:
https://github.com/BepInEx/BepInEx/tree/v$($Manifest.version)

UnityDoorstop source:
https://github.com/NeighTools/UnityDoorstop

This package is not the complete Server application. The Server must supply
IA_UNITY_E1_PORT and IA_UNITY_E1_TOKEN at game launch. Only a certified
Unity E1 profile may be installed. If the game/runtime/profile is not
certified, do not install this package.
"@

foreach ($Architecture in @("x64", "x86")) {
    $Key = "windows-$Architecture"
    $Asset = $Manifest.assets.PSObject.Properties[$Key].Value
    if ($null -eq $Asset) { throw "Missing loader asset manifest entry: $Key" }

    $Work = Join-Path $env:RUNNER_TEMP ("unity-e1-mono-" + $Architecture)
    if (Test-Path $Work) { Remove-Item -Recurse -Force $Work }
    $Stage = Join-Path $Work "stage"
    New-Item -ItemType Directory -Force -Path $Stage | Out-Null

    $Archive = Join-Path $Work $Asset.file
    Invoke-WebRequest -Uri $Asset.url -OutFile $Archive
    $ActualHash = (Get-FileHash -Algorithm SHA256 -Path $Archive).Hash.ToLowerInvariant()
    if ($ActualHash -ne $Asset.sha256.ToLowerInvariant()) {
        throw "BepInEx archive hash mismatch for $Key"
    }

    Expand-Archive -LiteralPath $Archive -DestinationPath $Stage -Force
    $BepInExDll = Join-Path $Stage "BepInEx/core/BepInEx.dll"
    if (!(Test-Path $BepInExDll)) { throw "BepInEx core DLL missing from $Key archive" }
    if (!(Test-Path (Join-Path $Stage "winhttp.dll"))) { throw "winhttp.dll missing from $Key archive" }
    if (!(Test-Path (Join-Path $Stage "doorstop_config.ini"))) { throw "doorstop_config.ini missing from $Key archive" }

    $PluginDirectory = Join-Path $Stage "BepInEx/plugins/IA Traductora"
    New-Item -ItemType Directory -Force -Path $PluginDirectory | Out-Null
    Copy-Item -LiteralPath $PluginPath -Destination (Join-Path $PluginDirectory "UnityE1.Mono.dll") -Force

    $PluginHash = (Get-FileHash -Algorithm SHA256 -Path $PluginPath).Hash.ToLowerInvariant()
    $Marker = @{
        schema = "unity-e1-loader-marker-v1"
        loader = "bepinex"
        version = $Manifest.version
        platform = "windows"
        architecture = $Architecture
        owned_by_unity_e1 = $true
        official_archive_sha256 = $ActualHash
        plugin_sha256 = $PluginHash
    } | ConvertTo-Json -Depth 5
    Set-Content -LiteralPath (Join-Path $Stage "BepInEx/UnityE1.loader.json") -Value $Marker -Encoding utf8NoBOM

    $ThirdParty = Join-Path $Stage "THIRD_PARTY_LICENSES"
    New-Item -ItemType Directory -Force -Path $ThirdParty | Out-Null
    Copy-Item (Join-Path $LicenseDirectory "BepInEx-LGPL-2.1.txt") (Join-Path $ThirdParty "BepInEx-LGPL-2.1.txt")
    Copy-Item (Join-Path $LicenseDirectory "UnityDoorstop-MIT.txt") (Join-Path $ThirdParty "UnityDoorstop-MIT.txt")
    Set-Content -LiteralPath (Join-Path $Stage "THIRD_PARTY_NOTICES.txt") -Value $Notices -Encoding UTF8
    Set-Content -LiteralPath (Join-Path $Stage "UNITY_E1_INSTALLER_README.txt") -Value @"
Unity E1 — BepInEx 5.4.23.6 Mono package ($Architecture)

This package contains a loader and the Unity E1 Mono plugin. It is a build
artifact for integration testing, not a guarantee that every Unity game is
compatible. The Server installer must first detect and certify the exact
game profile, back up the install, and use the reversible E1 installer.
"@ -Encoding UTF8

    $OutZip = Join-Path $OutputDirectory ("UnityE1-Mono-Windows-" + $Architecture + ".zip")
    if (Test-Path $OutZip) { Remove-Item -Force $OutZip }
    Compress-Archive -Path (Join-Path $Stage "*") -DestinationPath $OutZip -CompressionLevel Optimal
    Write-Host "Created $OutZip"
}
