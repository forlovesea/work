$ErrorActionPreference="Stop"
Set-Location $PSScriptRoot
$lib='app\libs\core-3.5.3.jar'
& "$env:JAVA_HOME\bin\javac.exe" -encoding UTF-8 -cp $lib -d out app\src\main\java\kr\parcelmate\Routes.java app\src\main\java\kr\parcelmate\KoreanAddress.java tests\AddressTest.java tests\RouteTest.java tests\CodeTest.java tests\OcrLabel.java
if($LASTEXITCODE){throw 'Compile failure'}
& "$env:JAVA_HOME\bin\javac.exe" -encoding UTF-8 -d out app\src\main\java\kr\parcelmate\Vehicle.java tests\VehicleTest.java app\src\main\java\kr\parcelmate\MapGrid.java tests\MapGridTest.java
if($LASTEXITCODE){throw 'Vehicle compile failure'}
& "$env:JAVA_HOME\bin\java.exe" -cp out kr.parcelmate.VehicleTest
if($LASTEXITCODE){throw 'Vehicle catalog failure'}
& "$env:JAVA_HOME\bin\java.exe" -ea -cp out kr.parcelmate.MapGridTest
if($LASTEXITCODE){throw 'Map grid failure'}
& "$env:JAVA_HOME\bin\java.exe" -ea -cp "out;$lib" RouteTest
if($LASTEXITCODE){throw 'Route failure'}
& "$env:JAVA_HOME\bin\java.exe" -ea "-Djava.awt.headless=true" -cp "out;$lib" CodeTest
if($LASTEXITCODE){throw 'Barcode failure'}

& "$env:JAVA_HOME\bin\java.exe" -ea -cp "out;$lib" AddressTest
if($LASTEXITCODE){throw 'Address failure'}

& "$env:JAVA_HOME\bin\java.exe" -ea "-Djava.awt.headless=true" -cp "out;$lib" OcrLabel
if($LASTEXITCODE){throw "OCR sample generation failed"}
