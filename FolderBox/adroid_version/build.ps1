$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$localTools=Join-Path $PSScriptRoot '..\..\BatteryWatch\android-app\.toolchain'
if(!$env:JAVA_HOME){$env:JAVA_HOME=(Get-ChildItem "$localTools\java" -Directory | Select-Object -First 1).FullName}
if(!$env:ANDROID_HOME){$env:ANDROID_HOME=(Resolve-Path "$localTools\sdk").Path}
$env:Path="$env:JAVA_HOME\bin;$env:Path"
$tools=Join-Path $env:ANDROID_HOME 'build-tools\35.0.0'
$android=Join-Path $env:ANDROID_HOME 'platforms\android-35\android.jar'
function Check-Build {if($LASTEXITCODE -ne 0){throw "Android build failure $LASTEXITCODE"}}
if((Get-FileHash libs/zstd.aar).Hash -ne '7CEECC8BFC2F49817AFC34965962C50B1C47BA5F60584E8A96EFD4F813E46393'){throw 'Zstandard checksum failed'}
New-Item -ItemType Directory -Force build,build/zstd,build/gen,build/classes,build/dex,signing,dist | Out-Null
Push-Location build/zstd
jar xf ../../libs/zstd.aar
Check-Build
Pop-Location
& "$tools\aapt2.exe" compile --dir app/src/main/res -o build/res.zip
Check-Build
& "$tools\aapt2.exe" link -o build/base.apk --manifest app/src/main/AndroidManifest.xml --java build/gen -I $android -A app/src/main/assets build/res.zip
Check-Build
$files=Get-ChildItem app/src/main/java,build/gen -Recurse -Filter '*.java' | ForEach-Object FullName
javac -encoding UTF-8 -source 11 -target 11 -Xlint:-options -classpath "$android;build/zstd/classes.jar" -d build/classes $files
Check-Build
jar cf build/app.jar -C build/classes .
Check-Build
& "$tools\d8.bat" --release --min-api 29 --lib $android --output build/dex build/app.jar build/zstd/classes.jar
Check-Build
python package_apk.py
Check-Build
& "$tools\zipalign.exe" -P 16 -f 4 build/base.apk build/aligned.apk
Check-Build
Add-Type -AssemblyName System.Security
$key='signing\folderbox.p12'
$secret='signing\password.dpapi'
$scope=[Security.Cryptography.DataProtectionScope]::CurrentUser
if(!(Test-Path $key)){
 if(Test-Path $secret){throw 'Missing signing key. Restore the original key before updating.'}
 $random=New-Object byte[] 32
 [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($random)
 $env:FB_SIGN=[Convert]::ToBase64String($random)
 [IO.File]::WriteAllBytes((Join-Path $PSScriptRoot $secret),[Security.Cryptography.ProtectedData]::Protect($random,$null,$scope))
 keytool -genkeypair -storetype PKCS12 -keystore $key -alias folderbox -keyalg RSA -keysize 3072 -validity 11000 -dname 'CN=FolderBox Android' -storepass:env FB_SIGN
 Check-Build
}
try{
 $env:FB_SIGN=[Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes((Join-Path $PSScriptRoot $secret)),$null,$scope))
 $version=([xml](Get-Content app/src/main/AndroidManifest.xml -Raw)).manifest.versionName
 $apk="dist\FolderBox_Android_v$version.apk"
 & "$tools\apksigner.bat" sign --ks $key --ks-key-alias folderbox --ks-pass env:FB_SIGN --v4-signing-enabled false --out $apk build/aligned.apk
 Check-Build
 & "$tools\apksigner.bat" verify --verbose --print-certs $apk
 Check-Build
 & "$tools\zipalign.exe" -c -P 16 4 $apk
 Check-Build
 & "$tools\aapt.exe" dump badging $apk | Select-String 'package:|sdkVersion|native-code|launchable-activity'
}finally{Remove-Item Env:FB_SIGN -ErrorAction SilentlyContinue}