param([string]$ReleaseVersion = "0.4.5")
$ErrorActionPreference = 'Stop'
$version = '0.4.5'
$releaseDir = Join-Path $PSScriptRoot "release/v$ReleaseVersion"
$publishDir = Join-Path $PSScriptRoot "Service/obj/publish-v$version"
dotnet publish "$PSScriptRoot/Service/PCRemoteControl.Service.csproj" -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:EnableCompressionInSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:NuGetAudit=false -o $publishDir
if ($LASTEXITCODE -ne 0) { throw 'TARGET service publish failed' }
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
$destination = Join-Path $releaseDir "PCRemoteControl.Target-v$version.exe"
Copy-Item -LiteralPath "$publishDir/PCRemoteControl.Service.exe" -Destination $destination -Force
Copy-Item -LiteralPath "$PSScriptRoot/Service/README.md" -Destination "$releaseDir/TARGET-README.md" -Force
if ($ReleaseVersion -ne $version) { return }
$hash = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant()
'{0}  {1}' -f $hash, [IO.Path]::GetFileName($destination) | Set-Content -LiteralPath "$releaseDir/SHA256SUMS-v$version.txt" -Encoding ascii
