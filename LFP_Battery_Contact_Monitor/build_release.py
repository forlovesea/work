import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path
from application import VERSION

root = Path(__file__).resolve().parent
with TemporaryDirectory() as tmp:
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--windowed', '--onefile',
                    '--log-level', 'WARN', '--distpath', str(root / 'release'), '--workpath', tmp,
                    '--specpath', tmp, '--icon', str(root/'signal.ico'),
                    '--add-data', str(root/'signal.ico') + ';.',
                    '--name', 'LFP_Battery_Contact_Monitor_' + VERSION,
                    str(root/'application.py')], check=True, cwd=root)


