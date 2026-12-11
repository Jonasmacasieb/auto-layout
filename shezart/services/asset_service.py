
from pathlib import Path
from PIL import Image
EXTS={".png",".jpg",".jpeg",".webp",".bmp",".tif",".tiff"}
def inspect_image(path):
    p=Path(path)
    if p.suffix.lower() not in EXTS: raise ValueError("Unsupported image format")
    with Image.open(p) as im: return {"name":p.stem,"width":im.width,"height":im.height,"mode":im.mode}
