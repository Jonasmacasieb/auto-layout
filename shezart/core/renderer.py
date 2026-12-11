
from PIL import Image, ImageDraw, ImageFont, ImageOps
from pathlib import Path
import os

def _font(size,bold=True):
    paths=["C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
           "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for p in paths:
        if os.path.exists(p):
            try:return ImageFont.truetype(p,max(8,int(size)))
            except Exception:pass
    return ImageFont.load_default()

def render_panel(project,panel,guides=True,size=None,reference=None):
    render_width,render_height=size or (project.width,project.height)
    scale_x=render_width/project.width
    scale_y=render_height/project.height
    im=Image.new("RGBA",(render_width,render_height),(20,48,73,255))
    d=ImageDraw.Draw(im)
    if reference and Path(reference).exists():
        with Image.open(reference) as source:
            guide=ImageOps.contain(source.convert("RGBA"),(render_width,render_height),Image.Resampling.LANCZOS)
        guide.putalpha(guide.getchannel("A").point(lambda value:int(value*0.35)))
        im.alpha_composite(guide,((render_width-guide.width)//2,(render_height-guide.height)//2))
        d=ImageDraw.Draw(im)
    if guides:
        grid_x=max(1,int(100*scale_x));grid_y=max(1,int(100*scale_y))
        for x in range(0,render_width,grid_x): d.line((x,0,x,render_height),fill=(90,140,175,30))
        for y in range(0,render_height,grid_y): d.line((0,y,render_width,y),fill=(90,140,175,30))
        d.rectangle((8*scale_x,8*scale_y,render_width-9*scale_x,render_height-9*scale_y),outline=(120,190,230,230),width=4)
    for a in project.assets:
        if a.panel!=panel or not a.visible: continue
        try:
            if a.kind=="image":
                if not Path(a.source).exists(): continue
                layer=Image.open(a.source).convert("RGBA").resize((max(1,int(a.w*scale_x)),max(1,int(a.h*scale_y))),Image.Resampling.LANCZOS)
                if a.opacity<100:
                    layer.putalpha(layer.getchannel("A").point(lambda v:int(v*max(0,min(100,a.opacity))/100)))
            else:
                layer=Image.new("RGBA",(max(1,int(a.w*scale_x)),max(1,int(a.h*scale_y))),(0,0,0,0))
                ImageDraw.Draw(layer).text((4*scale_x,4*scale_y),a.text,font=_font(a.font_size*scale_y),fill=a.color)
            if a.rotation: layer=layer.rotate(-float(a.rotation),expand=True,resample=Image.Resampling.BICUBIC)
            im.alpha_composite(layer,(int(a.x*scale_x),int(a.y*scale_y)))
        except Exception: continue
    return im

def export_png(project,panel,path):
    render_panel(project,panel,False).convert("RGB").save(path,dpi=(project.dpi,project.dpi))
