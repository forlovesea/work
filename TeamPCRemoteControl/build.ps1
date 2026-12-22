param([switch]$IncludeService = $true)
$ErrorActionPreference = 'Stop'
$version = '1.0.0'
$clientExeName = "TeamPCRemoteControl.Host-v$version.exe"
$releaseDir = Join-Path $PSScriptRoot "release/v$version"
$publishDir = Join-Path $PSScriptRoot "Client/obj/publish-v$version"
New-Item -ItemType Directory -Path $releaseDir -Force | Out-Null
dotnet publish "$PSScriptRoot/Client/TeamPCRemoteControl.csproj" -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true -p:EnableCompressionInSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:NuGetAudit=false -o $publishDir
if ($LASTEXITCODE -ne 0) { throw 'Client publish failed' }
Copy-Item -LiteralPath "$publishDir/TeamPCRemoteControl.exe" -Destination (Join-Path $releaseDir $clientExeName) -Force
$releaseExecutables = @((Join-Path $releaseDir $clientExeName))
if ($IncludeService) {
    & "$PSScriptRoot/build-service.ps1"
    $releaseExecutables += Join-Path $releaseDir "TeamPCRemoteControl.Target-v$version.exe"
}
$releaseExecutables |
    ForEach-Object {
        $hash = (Get-FileHash -LiteralPath $_ -Algorithm SHA256).Hash.ToLowerInvariant()
        '{0}  {1}' -f $hash, [IO.Path]::GetFileName($_)
    } |
    Set-Content -LiteralPath "$releaseDir/SHA256SUMS-v$version.txt" -Encoding ascii

$serverDir = Join-Path $releaseDir 'server'
New-Item -ItemType Directory -Path $serverDir -Force | Out-Null
foreach ($file in 'relay.py','team_auth.py','install.sh','team-pcremote-relay.service','relay.env.example','members.example','test_team.py') {
    Copy-Item -LiteralPath "$PSScriptRoot/server/$file" -Destination "$serverDir/$file" -Force
    $hash = (Get-FileHash -LiteralPath "$serverDir/$file" -Algorithm SHA256).Hash.ToLowerInvariant()
    "$hash  server/$file" | Add-Content -LiteralPath "$releaseDir/SHA256SUMS-v$version.txt" -Encoding ascii
}
Copy-Item -LiteralPath "$PSScriptRoot/README.md" -Destination "$releaseDir/README.md" -Force

$archive = "TeamPCRemoteControl.Relay-v$version.tar.gz"
tar.exe -czf "$releaseDir/$archive" -C $releaseDir server
if ($LASTEXITCODE -ne 0) { throw 'Ubuntu archive failed' }
$archiveHash = (Get-FileHash -LiteralPath "$releaseDir/$archive" -Algorithm SHA256).Hash.ToLowerInvariant()
"$archiveHash  $archive" | Add-Content -LiteralPath "$releaseDir/SHA256SUMS-v$version.txt" -Encoding ascii
