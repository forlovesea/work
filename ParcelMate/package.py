from pathlib import Path
import zipfile,hashlib
root=Path(__file__).parent
apk=root/'release'/'ParcelMate-1.5.0.apk'
dest=root/'share'
dest.mkdir(exist_ok=True)
archive=dest/'ParcelMate-1.5.0-beta.zip'
files=[apk,root/'examples'/'ocr-label.png',root/'사용안내.txt',root/'개인정보안내.txt',root/'LICENSE-APACHE-2.0.txt']
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
    for f in files:z.write(f,f.name)
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert set(z.namelist())=={p.name for p in files}
    assert all(z.read(p.name)==p.read_bytes() for p in files)
for p in [apk,archive]:
    print(p.name,p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())
