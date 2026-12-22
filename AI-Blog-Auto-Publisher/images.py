from blogstyle import scene
from storage import *
from PIL import Image,ImageDraw,ImageFont,ImageOps
from typing import Protocol
class ImageProvider(Protocol):
    def __call__(self,p:dict,i:int,c:dict,source:str="")->dict: ...
def card(p,i,c,source=""):
    name="images/"+("cover" if i==0 else f"image_{i:02}")+".png"
    path=Path(p['folder'])/name
    path.parent.mkdir(exist_ok=True,parents=True)
    personal=source or (p.get('photos') or [])[i:i+1]
    if personal:
        src=source or personal[0];label='직접 선택한 사진';origin=Path(src).name;license='사용자 권리 확인'
    else:
        src,origin=scene(p,i);label='주제 참고 사진';license='Unsplash License · https://unsplash.com/license'
    with Image.open(src) as raw:
        img=ImageOps.exif_transpose(raw).convert('RGB')
        img.thumbnail((c['size'],c['size']),Image.Resampling.LANCZOS)
        img.save(path,compress_level=c['compression'])
    return dict(file=name,prompt='',source=origin,license=license,date=stamp(),caption=label)
