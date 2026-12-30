$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$python = '.\.venv\Scripts\python.exe'
$version = & $python prepare_version.py
if ($LASTEXITCODE) { throw 'Version generation failed' }
$name = "KoreanStockBotStock_v$version"
if (Test-Path "Release\$name.exe") { throw 'Version already exists' }
& $python -m PyInstaller --onefile --windowed --noupx --name $name --icon ../assets/stock_chart.ico --add-data "../assets/stock_chart.ico:assets" --collect-all pykrx --version-file version_info.txt --distpath Release --workpath build/windows-simple --specpath build --log-level WARN simple_trader.py
if ($LASTEXITCODE) { throw 'Build failed' }


$exe = (Resolve-Path "Release\$name.exe").Path
$check = Start-Process -FilePath $exe -ArgumentList '--offline-check' -WindowStyle Hidden -PassThru
if (!$check.WaitForExit(90000)) { throw 'GUI check timed out' }
if ($check.ExitCode -ne 0) { throw 'GUI check failed' }
Get-Item -LiteralPath $exe | Select-Object Name,Length,@{Name='Version';Expression={$_.VersionInfo.ProductVersion}}
