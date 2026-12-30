param([switch]$Launch,[switch]$Admin,[switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$work = $PSScriptRoot
if ($CheckOnly) {
    Write-Output "Source: $work"
    Write-Output "7-Zip: $(Test-Path "$env:ProgramFiles\7-Zip\7z.exe")"
    exit 0
}
if ($Launch) {
    try {
        $arguments = '-NoLogo -NoProfile -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Admin'
        Start-Process -FilePath "$PSHOME\powershell.exe" -ArgumentList $arguments -WorkingDirectory $work -Verb RunAs
        exit 0
    } catch { Write-Host "관리자 실행 취소 또는 실패: $_"; exit 1 }
}
function Read-BackupPassword {
    while ($true) {
        $first = Read-Host '압축 해제 및 PFX 공용 암호 (12자 이상)' -AsSecureString
        if ($first.Length -lt 12) {
            $first.Dispose()
            Write-Warning '12자 이상 입력하세요.'
            continue
        }
        $second = Read-Host '같은 암호를 다시 입력하세요' -AsSecureString
        try {
            $value = [Net.NetworkCredential]::new('', $first).Password
            if ($value -match '[\r\n\x00]' -or $value.Trim().Length -eq 0) {
                Write-Warning '줄바꿈 또는 공백만 있는 암호는 사용할 수 없습니다.'
            } elseif ([string]::Equals($value, [Net.NetworkCredential]::new('', $second).Password, [StringComparison]::Ordinal)) {
                return $first
            } else { Write-Warning '암호가 일치하지 않습니다. 다시 입력하세요.' }
        } finally {
            $second.Dispose()
            $value = $null
        }
        $first.Dispose()
    }
}

function Invoke-Backup7Zip([string[]]$Options, [securestring]$Password) {
    # Send UTF-8 without a BOM through stdin. Never put the password in the command line.
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo.FileName = $seven
    $proc.StartInfo.WorkingDirectory = $PWD.Path
    $proc.StartInfo.UseShellExecute = $false
    $proc.StartInfo.RedirectStandardInput = $true
    # On test, a bare -p selects an empty password instead of prompting.
    if ($Options[0] -eq 'a') { $Options += '-p' }
    $proc.StartInfo.Arguments = (($Options + @('-sccUTF-8') | ForEach-Object { '"' + $_ + '"' }) -join ' ')
    $bytes = [Text.Encoding]::UTF8.GetBytes(([Net.NetworkCredential]::new('', $Password).Password + [char]10))
    try {
        [void]$proc.Start()
        $pipe = $proc.StandardInput.BaseStream
        $pipe.Write($bytes, 0, $bytes.Length)
        $pipe.Close()
        $proc.WaitForExit()
        return $proc.ExitCode
    } finally {
        [Array]::Clear($bytes, 0, $bytes.Length)
        $proc.Dispose()
    }
}
function Start-WorkBackup {
$seven = "$env:ProgramFiles\7-Zip\7z.exe"
if (!(Test-Path $seven)) {
    Write-Host '7-Zip이 필요합니다. 공식 다운로드 페이지에서 Windows x64 버전을 기본 경로에 설치하세요.'
    Start-Process 'https://www.7-zip.org/'
    [void](Read-Host '설치가 끝나면 Enter')
    if (!(Test-Path $seven)) {throw '7-Zip을 찾지 못했습니다. 설치 후 다시 실행하세요.'}
}
$exclude = @('-xr!.git','-xr!.github','-xr!.gitignore','-xr!.gitattributes','-xr!.gitmodules','-xr!.gitkeep')
Write-Host "모든 깊이에서 제외: $(($exclude -replace '^-xr!') -join ', ')"
Write-Host "임시 폴더($env:TEMP)에 압축본 크기만큼 공간이 필요합니다."
Write-Host "백업 대상: $work" -ForegroundColor Cyan
Write-Host '파일을 쓰는 앱과 데이터베이스를 종료한 뒤 진행하세요.'
$sourceDisk = (Get-Partition -DriveLetter $work.Substring(0,1)).DiskNumber
$systemDisk = (Get-Partition -DriveLetter $env:SystemDrive.Substring(0,1)).DiskNumber
while ($true) {
$volumes = @(Get-Volume | Where-Object { $_.DriveLetter -match '^[A-Z]$' })
$choices = @(foreach ($v in $volumes) {
    if ($v.FileSystem -notin 'NTFS','exFAT') {continue}
    $part = Get-Partition -DriveLetter $v.DriveLetter -ErrorAction SilentlyContinue
    if (!$part -or $part.DiskNumber -in @($sourceDisk,$systemDisk)) {continue}
    $disk = Get-Disk -Number $part.DiskNumber -ErrorAction SilentlyContinue
    if (!$disk) {continue}
    if ($disk.IsReadOnly -or $disk.IsOffline -or $disk.FriendlyName -match 'MBED microcontroller') {continue}
    [pscustomobject]@{Drive=[string]$v.DriveLetter;Label=$v.FileSystemLabel;Type=$disk.BusType;Format=$v.FileSystem;FreeGB=[math]::Round($v.SizeRemaining/1GB,1);Disk=$disk.Number}
})
if (!$choices.Count) {
    Write-Host '아직 백업을 시작하지 않았습니다. 저장 가능한 별도 디스크가 없습니다.' -ForegroundColor Yellow
    $volumes | Format-Table DriveLetter,FileSystem,DriveType,@{Name='FreeMB';Expression={[math]::Round($_.SizeRemaining/1MB,1)}} -AutoSize | Out-Host
    Write-Host 'Windows와 같은 디스크 및 MBED 장치는 제외합니다. 기존 장치를 포맷하지 마세요.'
    Write-Host '외장 SSD/HDD를 연결하세요. 프로젝트는 NTFS 또는 exFAT, 시스템 이미지까지는 NTFS를 사용하세요.'
    if ((Read-Host '연결 후 Enter로 다시 검색 / Q로 종료') -eq 'Q') {return}
    continue
}
$choices | Format-Table -AutoSize | Out-Host
$usb = @($choices | Where-Object Type -eq 'USB')
if ($usb.Count -eq 1) {$letter = [string]$usb[0].Drive}
else {$letter = (Read-Host '백업 드라이브 문자 한 글자').Trim().ToUpperInvariant()}
if ($letter -eq 'Q' -and $letter -notin $choices.Drive) {return}
if ($letter -notmatch '^[A-Z]$' -or $letter -notin $choices.Drive) {Write-Warning '목록의 드라이브 문자를 입력하세요.';continue}
$volume = Get-Volume -DriveLetter $letter
$stamp = Get-Date -Format yyyyMMdd_HHmmss
$dest = "${letter}:\PC_Backup\$stamp"
$answer = Read-Host "저장 위치 $dest 확인 후 YES로 시작 / Enter로 재검색 / Q로 종료"
if ($answer -eq 'Q') {return}
if ($answer -eq 'YES') {
    $selected = $choices | Where-Object Drive -eq $letter
    if ((Get-Partition -DriveLetter $letter).DiskNumber -ne $selected.Disk -or (Get-Volume -DriveLetter $letter).UniqueId -ne $volume.UniqueId) {Write-Warning '디스크가 변경됐습니다.';continue}
    break
}
else {continue}
}

$nonce = [guid]::NewGuid().ToString("N")
$stage = Join-Path $env:TEMP "Backup_$nonce"
if ([IO.Path]::GetFullPath($stage).StartsWith("$work\",[StringComparison]::OrdinalIgnoreCase)) {throw 'TEMP가 백업 대상 안에 있습니다. 다른 임시 폴더를 지정하세요.'}
New-Item -ItemType Directory -Path $stage | Out-Null
$name = "work_$stamp.7z"
$archive = Join-Path $stage $name
$meta = Join-Path $env:TEMP "PC_info_$nonce"
New-Item -ItemType Directory -Path $meta | Out-Null
Push-Location (Split-Path $work -Parent)
try {
    Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue |
        Where-Object DisplayName | Select-Object DisplayName,DisplayVersion,Publisher | Export-Csv "$meta\programs.csv" -NoTypeInformation -Encoding UTF8
    foreach ($scope in 'User','Machine') {
        [Environment]::GetEnvironmentVariables($scope) | Export-Clixml "$meta\$scope.xml"
    }
    if (Test-Path "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd") {& "$env:ProgramFiles\Microsoft VS Code\bin\code.cmd" --list-extensions --show-versions | Set-Content "$meta\extensions.txt" -Encoding UTF8}
    $inputs = @((Split-Path $work -Leaf),$meta)
    foreach ($item in 'settings.json','keybindings.json','snippets') {
        $path = "$env:APPDATA\Code\User\$item"
        if (Test-Path $path) {$inputs += $path}
    }
    $certs = @(Get-ChildItem Cert:\CurrentUser\My,Cert:\LocalMachine\My | Where-Object HasPrivateKey)
    $certs | Select-Object Subject,Thumbprint,NotAfter,PSParentPath | Export-Csv "$meta\certificates.csv" -NoTypeInformation -Encoding UTF8
    $failed = 0
    $pw = Read-BackupPassword
    foreach ($cert in $certs) {
        Write-Host $cert.Subject $cert.Thumbprint
        if ((Read-Host '본인 소유로 백업할 인증서이면 YES 입력') -cne 'YES') {$failed++; continue}
        try {
            Export-PfxCertificate -Cert $cert -FilePath "$meta\$($cert.Thumbprint).pfx" -Password $pw | Out-Null
        } catch { $failed++; Write-Warning "인증서 내보내기 실패 (프로젝트 백업 계속): $($_.Exception.Message)" }
    }
    Write-Host '입력한 공용 암호로 자동 압축 및 검사합니다. 7-Zip 암호 입력 문구가 나와도 입력할 필요가 없습니다.'
    $code = Invoke-Backup7Zip -Options (@('a','-t7z','-mx=3','-mhe=on','-bb0','-bsp1') + $exclude + @($archive) + $inputs) -Password $pw
    if ($code -ne 0) {throw "압축 실패 또는 파일 누락 (7-Zip 코드 $code). 여유 공간과 사용 중인 파일을 확인하세요. 미검증 경로 $archive"}
    $code = Invoke-Backup7Zip -Options @('t',$archive) -Password $pw
    if ($code -ne 0) {throw "압축 검사 실패. 암호와 파일을 확인하세요. 미검증 경로 $archive"}
    $hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
    $hash | Set-Content "$archive.sha256" -Encoding ASCII
    Write-Host "압축 검사 통과 $archive"
    Write-Host "발견한 인증서 $($certs.Count)개 / 건너뛰거나 내보내지 못한 인증서 $failed 개"
} finally {
    if ($pw) { $pw.Dispose() }
    Pop-Location
    if ((Split-Path $meta -Parent) -eq $env:TEMP.TrimEnd('\') -and (Split-Path $meta -Leaf) -eq "PC_info_$nonce") {
        Get-ChildItem -LiteralPath $meta -File | Remove-Item -Force
        Remove-Item -LiteralPath $meta -Force
    }
}


$target = "$dest\$name"
try {
    $current = Get-Volume -DriveLetter $letter
    if (!$current.UniqueId -or $current.UniqueId -ne $volume.UniqueId -or (Get-Partition -DriveLetter $letter).DiskNumber -ne $selected.Disk) {
        throw '선택한 드라이브가 분리되었거나 변경됐습니다.'
    }
    if ($current.SizeRemaining -lt ((Get-Item -LiteralPath $archive).Length + 1MB)) {throw '대상 드라이브 공간이 부족합니다.'}
    New-Item -ItemType Directory -Path $dest | Out-Null
    Write-Host "복사 후 SHA-256 확인 중: $dest"
    [IO.File]::Copy($archive, "$target.partial", $false)
    if ((Get-FileHash -LiteralPath "$target.partial" -Algorithm SHA256).Hash -ne $hash) {throw '복사본 해시 불일치'}
    [IO.File]::Move("$target.partial", $target)
    [IO.File]::Copy("$archive.sha256", "$target.sha256", $false)
} catch {
    throw "외장 백업 실패: $($_.Exception.Message) 연결 및 공간을 확인하세요. 검증된 로컬 압축본과 해시 보존 위치: $stage"
}
Write-Host "프로젝트 백업 및 복사 검증 완료: $target" -ForegroundColor Green
Remove-Item -LiteralPath $archive,"$archive.sha256" -ErrorAction Continue
Remove-Item -LiteralPath $stage -ErrorAction Continue
if ($failed) {Write-Warning '일부 인증서가 빠졌습니다. 위의 인증서별 결과를 확인하세요.'}
if ($volume.FileSystem -eq 'NTFS') {
    Write-Host '선택 사항: Windows 시스템 이미지는 압축 암호로 보호되지 않습니다. BitLocker로 보호된 디스크를 권장합니다.'
    if ((Read-Host "같은 드라이브에 시스템 이미지도 만들려면 YES, 종료하려면 Enter") -eq 'YES') {
        & "$env:SystemRoot\System32\wbadmin.exe" start backup "-backupTarget:${letter}:" "-include:$env:SystemDrive" -allCritical -vssCopy
        if ($LASTEXITCODE -ne 0) {throw '프로젝트 압축은 완료됐지만 시스템 이미지는 실패하거나 취소됐습니다.'}
        Write-Host '시스템 이미지 백업 완료'
    }
} else {Write-Host 'exFAT에서는 Windows 시스템 이미지 단계를 건너뜁니다.'}
}
try {
    Start-WorkBackup
} catch {
    Write-Host "오류: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '해시 파일이 없는 압축본은 검증이 끝나지 않았습니다.'
    exit 1
} finally {
    if ($Admin) {[void](Read-Host 'Enter를 누르면 창을 닫습니다')}
}

