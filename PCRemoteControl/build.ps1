param([switch]$IncludeService = $true)
$ErrorActionPreference = 'Stop'
$version = '0.4.6'
$clientExeName = "PCRemoteControl.Host-v$version.exe"
$releaseDir = Join-Path $PSScriptRoot "release/v$version"
$publishDir = Join-Path $PSScriptRoot "Client/obj/publish-v$version"
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
dotnet publish "$PSScriptRoot/Client/PCRemoteControl.csproj" -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:EnableCompressionInSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:NuGetAudit=false -o $publishDir
if ($LASTEXITCODE -ne 0) { throw 'Client publish failed' }
Copy-Item -LiteralPath "$publishDir/PCRemoteControl.exe" -Destination (Join-Path $releaseDir $clientExeName) -Force
$releaseExecutables = @((Join-Path $releaseDir $clientExeName))
if ($IncludeService) {
    & "$PSScriptRoot/build-service.ps1" -ReleaseVersion $version
    $releaseExecutables += Join-Path $releaseDir "PCRemoteControl.Target-v0.4.5.exe"
}
$releaseExecutables |
    ForEach-Object {
        $hash = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()
        '{0}  {1}' -f $hash, [IO.Path]::GetFileName($_)
    } |
    Set-Content -LiteralPath "$releaseDir/SHA256SUMS-v$version.txt" -Encoding ascii

Copy-Item -LiteralPath "$PSScriptRoot/server/relay.py" -Destination "$releaseDir/relay.py" -Force
[IO.File]::WriteAllText("$releaseDir/README.md", [IO.File]::ReadAllText("$PSScriptRoot/README.md").Replace("](Service/README.md)", "](TARGET-README.md)"))
$relayHash = (Get-FileHash -LiteralPath "$releaseDir/relay.py" -Algorithm SHA256).Hash.ToLowerInvariant()
'{0}  relay.py' -f $relayHash | Add-Content -LiteralPath "$releaseDir/SHA256SUMS-v$version.txt" -Encoding ascii
