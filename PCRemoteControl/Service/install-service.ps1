# Run on the TARGET from an elevated Windows PowerShell. Does not change firewall/UAC/SAS policy.
param(
    [string]$Server,
    [string]$ConnectAddress = '',
    [ValidateRange(1,65535)][int]$Port = 61000,
    [string]$Name = "$env:COMPUTERNAME (Service)",
    [switch]$Uninstall,
    [ValidateRange(0,10)][int]$ReconnectAttempts = 3,
    [string]$SharedDirectory,
    [ValidateSet('Install','Start','Stop','Remove')][string]$Action = 'Install'
)
$ErrorActionPreference = 'Stop'
$OutputEncoding = [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
$serviceName = 'PCRemoteControlTarget'
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run from an elevated PowerShell.' }
$installDir = Join-Path $env:ProgramFiles 'PCRemoteControlService'
$dataDir = Join-Path $env:ProgramData 'PCRemoteControlService'
$exe = Join-Path $installDir 'PCRemoteControl.Service.exe'
function Invoke-ServiceCommand([string[]]$Arguments) {
    & sc.exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Service command failed ($LASTEXITCODE)." }
}
$existing = Get-Service -Name $serviceName -ErrorAction SilentlyContinue
if ($Uninstall) { $Action = 'Remove' }
if ($existing) {
    $imagePath = (Get-ItemProperty -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$serviceName").ImagePath
    if ($imagePath -ne ('"{0}" --service' -f $exe)) { throw 'An unexpected service uses this name; no changes made.' }
}
if ($Action -eq 'Start') {
    if (-not $existing) { throw 'Install the TARGET service first.' }
    Start-Service -Name $serviceName
    $existing.WaitForStatus('Running', [TimeSpan]::FromSeconds(20))
    return
}
if ($Action -eq 'Stop' -or $Action -eq 'Remove') {
    if ($existing) { Stop-Service -Name $serviceName; $existing.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(20)) }
    if ($Action -eq 'Stop') { return }
    if ($existing) { Invoke-ServiceCommand -Arguments @('delete', $serviceName) }
    Write-Host 'Service removed. Protected config and binaries retained. Remove the device hash from Relay and restart Relay to revoke access.'
    return
}
if ([string]::IsNullOrWhiteSpace($Server) -or $Server.Length -gt 255 -or [string]::IsNullOrWhiteSpace($Name) -or $Name.Length -gt 80) { throw 'Invalid server/name.' }
$ConnectAddress = $ConnectAddress.Trim()
$parsedConnectAddress = $null
if ($ConnectAddress.Length -gt 0 -and -not [Net.IPAddress]::TryParse($ConnectAddress, [ref]$parsedConnectAddress)) { throw 'Invalid connection IP address.' }
if ([string]::IsNullOrWhiteSpace($SharedDirectory)) { $SharedDirectory = Join-Path $dataDir 'Files' }
try { $SharedDirectory = [IO.Path]::GetFullPath($SharedDirectory) } catch { throw 'Invalid shared directory path.' }
$shareRoot = [IO.Path]::GetPathRoot($SharedDirectory)
$separators = [char[]]@([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
if ($SharedDirectory.TrimEnd($separators) -eq $shareRoot.TrimEnd($separators)) { throw 'A drive or network share root cannot be shared.' }
$normalizedDataDir = [IO.Path]::GetFullPath($dataDir).TrimEnd($separators)
if ($normalizedDataDir -eq $SharedDirectory.TrimEnd($separators) -or
    $normalizedDataDir.StartsWith($SharedDirectory.TrimEnd($separators) + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The service configuration directory or its parent cannot be shared.'
}
$source = Join-Path $PSScriptRoot 'PCRemoteControl.Service.exe'
if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw 'Service executable missing.' }
function Protect-Directory([string]$Path) {
    if (Test-Path -LiteralPath $Path) {
        $item = Get-Item -LiteralPath $Path -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Refusing reparse point: $Path" }
        $owner = (Get-Acl -LiteralPath $Path).GetOwner([Security.Principal.SecurityIdentifier]).Value
        if ($owner -notin @('S-1-5-18', 'S-1-5-32-544')) { throw "Directory must be owned by SYSTEM or Administrators: $Path" }
        foreach ($child in Get-ChildItem -LiteralPath $Path -Force) {
            if ($child.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Unexpected reparse point: $($child.FullName)" }
        }
    } else { New-Item -ItemType Directory -Path $Path | Out-Null }
    $acl = New-Object Security.AccessControl.DirectorySecurity
    $admin = New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')
    $acl.SetOwner($admin)
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in @('S-1-5-18', 'S-1-5-32-544')) {
        $identity = New-Object Security.Principal.SecurityIdentifier($sid)
        $rule = New-Object Security.AccessControl.FileSystemAccessRule($identity, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')
        $acl.AddAccessRule($rule)
    }
    Set-Acl -LiteralPath $Path -AclObject $acl
}
Protect-Directory $installDir
Protect-Directory $dataDir
if (-not (Test-Path -LiteralPath $SharedDirectory -PathType Container)) { New-Item -ItemType Directory -Path $SharedDirectory | Out-Null }
$sameBinary = (Test-Path -LiteralPath $exe) -and ((Get-FileHash -LiteralPath $source).Hash -eq (Get-FileHash -LiteralPath $exe).Hash)
if ($existing) { Stop-Service -Name $serviceName; $existing.WaitForStatus('Stopped', [TimeSpan]::FromSeconds(20)) }
if (-not $sameBinary) {
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        try { Copy-Item -LiteralPath $source -Destination $exe -Force; break }
        catch { if ($attempt -eq 19) { throw }; Start-Sleep -Milliseconds 250 }
    }
}
$configPath = Join-Path $dataDir 'config.json'
Add-Type -AssemblyName System.Security
if (Test-Path -LiteralPath $configPath) {
    $config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
    $keyBytes = [Security.Cryptography.ProtectedData]::Unprotect([Convert]::FromBase64String($config.ProtectedKey), $null, 'LocalMachine')
    $deviceId = $config.Id
} else {
    $random = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($random) } finally { $rng.Dispose() }
    $keyText = ([BitConverter]::ToString($random)).Replace('-', '').ToLowerInvariant()
    $keyBytes = [Text.Encoding]::UTF8.GetBytes($keyText)
    $deviceId = [Guid]::NewGuid().ToString('N')
}
try {
    $protectedKey = [Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Protect($keyBytes, $null, 'LocalMachine'))
    $sha = [Security.Cryptography.SHA256]::Create()
    try { $keyHash = ([BitConverter]::ToString($sha.ComputeHash($keyBytes))).Replace('-', '').ToLowerInvariant() } finally { $sha.Dispose() }
    @{ Server=$Server; ConnectAddress=$ConnectAddress; Port=$Port; Id=$deviceId; Name=$Name; ProtectedKey=$protectedKey; ReconnectAttempts=$ReconnectAttempts; SharedDirectory=$SharedDirectory } | ConvertTo-Json | Set-Content -LiteralPath $configPath -Encoding UTF8
    $registration = @{}; $registration[$deviceId] = $keyHash
    $registration | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $dataDir 'relay-registration.json') -Encoding UTF8
} finally { [Array]::Clear($keyBytes, 0, $keyBytes.Length); $keyText = $null }
if (-not $existing) {
    New-Service -Name $serviceName -BinaryPathName ('"{0}" --service' -f $exe) -StartupType Automatic -DisplayName 'PCRemoteControl TARGET (Login and Lock Screen)' | Out-Null
}
# Apply on updates as well as new installations. SCM repeats the final delay.
Invoke-ServiceCommand -Arguments @('failure', $serviceName, 'reset=', '86400', 'actions=', 'restart/5000/restart/30000/restart/300000')
Invoke-ServiceCommand -Arguments @('failureflag', $serviceName, '1')
Invoke-ServiceCommand -Arguments @('description', $serviceName, 'Remote console access including login and lock screens. HOST email authentication required. Automatic failure recovery and service loop watchdog enabled.')
$extract = Join-Path $dataDir 'bundle'
Protect-Directory $extract
New-ItemProperty -LiteralPath "HKLM:\SYSTEM\CurrentControlSet\Services\$serviceName" -Name Environment -PropertyType MultiString -Value @("DOTNET_BUNDLE_EXTRACT_BASE_DIR=$extract") -Force | Out-Null
Start-Service -Name $serviceName
Write-Host "Installed. Register the following public key HASH in Relay's target keys JSON, then restart Relay:"
Write-Host ($registration | ConvertTo-Json)
Write-Host "Protected configuration and logs: $dataDir"
Write-Host 'HOST must use v0.3.0. This service controls the physical console, not disconnected RDP sessions.'
