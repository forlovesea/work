param([switch]$PackageOnly)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$releaseRoot = Join-Path $projectRoot 'Final\_Release'
$appRoot = Join-Path $releaseRoot 'App'
Push-Location $projectRoot
try {
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    if (-not $PackageOnly) {
        dotnet publish SafeChild.csproj -p:PublishProfile=Windows10-x64
        if ($LASTEXITCODE -ne 0) { throw 'Publish failed.' }
        & $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/out:$appRoot\SafeChild.Launcher.exe" `
            "/win32manifest:$projectRoot\app.manifest" /reference:System.Windows.Forms.dll (Join-Path $PSScriptRoot 'Launcher.cs')
        if ($LASTEXITCODE -ne 0) { throw 'Launcher compilation failed.' }
    }
    foreach ($required in @('SafeChild.exe', 'SafeChild.Launcher.exe', 'SafeChild.dll', 'hostfxr.dll', 'hostpolicy.dll', 'coreclr.dll', 'e_sqlite3.dll', 'System.Windows.Forms.dll', 'Microsoft.AspNetCore.dll')) {
        if (-not (Test-Path -LiteralPath (Join-Path $appRoot $required))) { throw "Incomplete self-contained publish: $required" }
    }
    $runtime = Get-Content -LiteralPath (Join-Path $appRoot 'SafeChild.runtimeconfig.json') -Raw | ConvertFrom-Json
    if (-not $runtime.runtimeOptions.includedFrameworks -or $runtime.runtimeOptions.frameworks -or $runtime.runtimeOptions.framework) {
        throw 'The release must bundle its runtimes (self-contained).'
    }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'Install.cmd'), (Join-Path $PSScriptRoot 'Install.ps1'), (Join-Path $PSScriptRoot 'README-ko.md') -Destination $releaseRoot -Force
    Compress-Archive -Path (Join-Path $appRoot '*') -DestinationPath (Join-Path $releaseRoot 'Payload.zip') -CompressionLevel Optimal -Force
    $setupPath = Join-Path $releaseRoot 'SafeChild-Setup-Win10-x64.exe'
    $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
    & $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 "/out:$setupPath" `
        "/win32manifest:$projectRoot\app.manifest" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll `
        "/resource:$releaseRoot\Payload.zip,Payload.zip" "/resource:$releaseRoot\Install.ps1,Install.ps1" `
        (Join-Path $PSScriptRoot 'Setup.cs')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $setupPath)) { throw 'Setup executable packaging failed.' }
    Get-ChildItem -LiteralPath $releaseRoot -File | Where-Object Name -ne 'SHA256SUMS.txt' |
        Get-FileHash -Algorithm SHA256 | ForEach-Object { $_.Hash + '  ' + (Split-Path $_.Path -Leaf) } |
        Set-Content -LiteralPath (Join-Path $releaseRoot 'SHA256SUMS.txt') -Encoding ASCII
}
finally { Pop-Location }
