# Temporary, read-only screen capture probe. Never locks Windows, connects to Relay or saves images.
param([Parameter(Mandatory=$true)][string]$ServiceExe)
$ErrorActionPreference = 'Stop'
$serviceName = 'TeamPCRemoteControlProbe'
if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) { throw 'Probe service already exists; refusing to replace it.' }
$source = (Resolve-Path -LiteralPath $ServiceExe).Path
$probeDir = Join-Path $env:ProgramFiles ('TeamPCRemoteControlProbe-' + [Guid]::NewGuid().ToString('N'))
$exe = Join-Path $probeDir 'TeamPCRemoteControl.Service.exe'
$created = $false
try {
    New-Item -ItemType Directory -Path $probeDir | Out-Null
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    $acl.SetOwner((New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')))
    foreach ($sid in @('S-1-5-18','S-1-5-32-544')) {
        $rule = New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($sid)), 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $probeDir -AclObject $acl
    Copy-Item -LiteralPath $source -Destination $exe
    New-Item -ItemType Directory -Path (Join-Path $probeDir 'probe-data') | Out-Null
    New-Service -Name $serviceName -BinaryPathName ('"{0}" --probe-service' -f $exe) -StartupType Manual | Out-Null
    $created = $true
    $extract = Join-Path $probeDir 'bundle'
    New-Item -ItemType Directory -Path $extract | Out-Null
    New-ItemProperty -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$serviceName" -Name Environment -PropertyType MultiString -Value @("DOTNET_BUNDLE_EXTRACT_BASE_DIR=$extract") | Out-Null
    Start-Service -Name $serviceName
    (Get-Service -Name $serviceName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(45))
    $report = Join-Path $probeDir 'probe-data/result.json'
    if (-not (Test-Path -LiteralPath $report)) { throw 'Probe stopped without a report.' }
    $result = Get-Content -LiteralPath $report -Raw
    Write-Output $result
    if (-not ($result | ConvertFrom-Json).success) { throw 'Native probe failed.' }
} finally {
    if ($created) {
        Stop-Service -Name $serviceName -ErrorAction SilentlyContinue
        (Get-Service -Name $serviceName).WaitForStatus('Stopped', [TimeSpan]::FromSeconds(15))
        & sc.exe delete $serviceName
        if ($LASTEXITCODE -ne 0) { throw 'Probe service removal failed; retain its protected directory.' }
    }
    $resolved = [IO.Path]::GetFullPath($probeDir)
    $expectedParent = [IO.Path]::GetFullPath($env:ProgramFiles)
    if ([IO.Path]::GetDirectoryName($resolved) -ne $expectedParent -or [IO.Path]::GetFileName($resolved) -notmatch '^TeamPCRemoteControlProbe-[a-f0-9]{32}$') { throw 'Unexpected cleanup path.' }
    if (Test-Path -LiteralPath $resolved) {
        if ((Get-Item -LiteralPath $resolved).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Refusing cleanup of a reparse point.' }
        # SCM reports Stopped just before the process releases its executable/bundle files.
        for ($attempt = 0; $attempt -lt 20; $attempt++) {
            try { Remove-Item -LiteralPath $resolved -Recurse -Force; break }
            catch { if ($attempt -eq 19) { throw }; Start-Sleep -Milliseconds 250 }
        }
    }
}
