param([switch]$Public)
$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
if(!$env:ANDROID_HOME -or !$env:JAVA_HOME){throw 'Set ANDROID_HOME (API 35) and JAVA_HOME (JDK 17)'}
$env:Path="$env:JAVA_HOME\bin;$env:ANDROID_HOME\build-tools\35.0.0;$env:Path"
function Assert-Success { if($LASTEXITCODE -ne 0){throw "Build failed: $LASTEXITCODE"} }
$gradle=(Get-ChildItem "$env:USERPROFILE\.gradle\wrapper\dists\gradle-8.11.1-bin" -Filter gradle.bat -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
if(!$gradle){$gradle='gradle.bat'}
New-Item -ItemType Directory -Force 'release' | Out-Null
$flavor=if($Public){'driver'}else{'local'}
& $gradle ":app:assemble$($flavor.Substring(0,1).ToUpper())$($flavor.Substring(1))Release" --console=plain
Assert-Success
$unsigned="app\build\outputs\apk\$flavor\release\app-$flavor-release-unsigned.apk"
if(!(Test-Path $unsigned)){throw "Missing build: $unsigned"}
if($Public){
 $vault=Join-Path $env:LOCALAPPDATA 'ParcelMateSigning'
 New-Item -ItemType Directory -Force $vault | Out-Null
 $key=Join-Path $vault 'driver.p12'
 $secret=Join-Path $vault 'driver.dpapi'
 if((Test-Path $key) -ne (Test-Path $secret)){throw 'Missing original signing material. Restore from backup.'}
 try{
  if(!(Test-Path $key)){
   $bytes=New-Object byte[] 32
   $rng=[Security.Cryptography.RandomNumberGenerator]::Create()
   $rng.GetBytes($bytes)
   $rng.Dispose()
   $env:PARCELMATE_STORE=[Convert]::ToBase64String($bytes)
   ConvertTo-SecureString $env:PARCELMATE_STORE -AsPlainText -Force | ConvertFrom-SecureString | Set-Content -Encoding ASCII $secret
   & keytool -genkeypair -keystore $key -storetype PKCS12 -storepass:env PARCELMATE_STORE -keypass:env PARCELMATE_STORE -alias driver -keyalg RSA -keysize 3072 -validity 12000 -dname "CN=ParcelMate Driver"
   Assert-Success
  }else{
   $sec=Get-Content $secret | ConvertTo-SecureString
   $env:PARCELMATE_STORE=[System.Net.NetworkCredential]::new('', $sec).Password
  }
  $apk='release\ParcelMate-1.6.0-r2.apk'
  & apksigner.bat sign --ks $key --ks-pass env:PARCELMATE_STORE --out $apk $unsigned
  Assert-Success
 }finally{$env:PARCELMATE_STORE=$null}
}else{
if(!(Test-Path ".local\debug.jks")){
 New-Item -ItemType Directory -Force .local | Out-Null
 & keytool -genkeypair -keystore .local\debug.jks -storepass android -keypass android -alias androiddebugkey -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=ParcelMate Local Development"
 Assert-Success
}
$apk='release\ParcelMate-1.6.0-r2-dev.apk'
& apksigner.bat sign --ks .local\debug.jks --ks-pass pass:android --out $apk $unsigned
Assert-Success
}
& apksigner.bat verify --verbose --print-certs $apk
Assert-Success
& aapt2.exe dump badging $apk | Select-String "package:|sdkVersion|application-label:|launchable-activity:"
Get-FileHash $apk
