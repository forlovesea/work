from zipfile import ZipFile,ZIP_DEFLATED
from pathlib import Path
with ZipFile("build/base.apk","a",ZIP_DEFLATED) as z:
 z.write("build/dex/classes.dex","classes.dex")
 for f in Path("build/zstd/jni").glob("*/*.so"): z.write(f,"lib/"+f.parent.name+"/"+f.name)
