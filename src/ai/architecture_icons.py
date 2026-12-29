"""Original local architecture pictograms; no network requests or brand logos.

The optional icons directory can provide user-owned/appropriately licensed
PNG artwork named by icon_key (e.g. opencv.png). A generic semantic
pictogram is used otherwise. Icons are rasterized locally with Pillow.
"""
from __future__ import annotations

from pathlib import Path
import re
from PIL import Image, ImageDraw

KEY = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
# Generic category glyphs, intentionally not vendor brand artwork.
ALIASES = {
    "cli":"terminal","python":"code","python-package":"package","java":"code",
    "javascript":"code","typescript":"code","go":"code","component":"component",
    "application":"application","processing":"processing","tools":"tools","workflow":"workflow",
    "database_access":"database","postgresql":"database","mysql":"database","mariadb":"database",
    "sqlite":"database","mongodb":"database","redis":"database","sqlalchemy":"database",
    "cache":"database","memcached":"database","logs":"logs","file":"file",
    "numpy":"grid","pandas":"grid","spark":"grid","pytorch":"processing","tensorflow":"processing",
    "scikitlearn":"processing","huggingface":"processing","langchain":"workflow","langgraph":"workflow",
    "openai":"processing","groq":"processing","anthropic":"processing",
    "opencv":"video","pillow":"image","matplotlib":"chart","video":"video",
    "image":"image","display":"display","terminal":"terminal","decision":"decision",
    "package":"package","code":"code","connector":"connector","network":"network",
    "flask":"application","fastapi":"application","django":"application",
    "streamlit":"display","gradio":"display","docker":"container","container":"container",
    "kubernetes":"network","aws":"network","nginx":"network","rabbitmq":"connector","kafka":"connector",
    "traefik":"network","celery":"workflow",
}
PALETTE = {
    "terminal":("#DBEAFE","#1D4ED8"),"application":("#E0E7FF","#4338CA"),
    "component":("#E0E7FF","#4F46E5"),"processing":("#E0E7FF","#4F46E5"),
    "tools":("#F1F5F9","#475569"),"workflow":("#EDE9FE","#6D28D9"),
    "database":("#CFFAFE","#0E7490"),"logs":("#F1F5F9","#475569"),
    "file":("#D1FAE5","#047857"),"grid":("#DBEAFE","#1D4ED8"),
    "video":("#DBEAFE","#1D4ED8"),"image":("#D1FAE5","#047857"),
    "display":("#D1FAE5","#047857"),"chart":("#D1FAE5","#047857"),
    "decision":("#FEF3C7","#B45309"),"package":("#F1F5F9","#475569"),
    "code":("#F1F5F9","#475569"),"connector":("#F3E8FF","#7E22CE"),
    "network":("#E0F2FE","#0369A1"),"container":("#E0F2FE","#0369A1"),
}


def normalized_key(value):
    return value if isinstance(value,str) and KEY.fullmatch(value) else "component"


def generic_icon(kind):
    """Draw an original, antialiased 96px role pictogram using simple geometry."""
    style=ALIASES.get(kind,"component")
    bg,fg=PALETTE[style]
    n=192
    im=Image.new("RGBA",(n,n),(0,0,0,0))
    draw=ImageDraw.Draw(im)
    scale=3
    def box(coords):
        return tuple(round(x*scale) for x in coords)
    def line(points,width=2.5):
        draw.line([tuple(round(x*scale) for x in p) for p in points],fill=fg,width=round(width*scale),joint="curve")
    def rect(coords,r=2,fill=None,width=2.5):
        draw.rounded_rectangle(box(coords),radius=round(r*scale),outline=fg if width else None,
                               fill=fill,width=max(1,round(width*scale)))
    def ellipse(coords,fill=None,width=2.5):
        draw.ellipse(box(coords),outline=fg if width else None,fill=fill,width=max(1,round(width*scale)))
    def poly(points,fill=None,width=2.5):
        scaled=[tuple(round(x*scale) for x in p) for p in points]
        if fill:
            draw.polygon(scaled,fill=fill)
        else:
            line(points+[points[0]],width)
    draw.rounded_rectangle(box((1,1,63,63)),radius=14*scale,fill=bg)
    if style in {"terminal","code"}:
        if style=="terminal":
            rect((12,17,52,46),4)
            line([(19,25),(25,31),(19,37)])
            line([(30,37),(43,37)])
        else:
            line([(24,21),(13,32),(24,43)])
            line([(40,21),(51,32),(40,43)])
            line([(35,19),(29,45)])
    elif style in {"application","display"}:
        rect((10,13,54,43),4); line([(10,20),(54,20)])
        if style=="display":
            line([(32,43),(32,51)]); line([(23,51),(41,51)])
        else:
            rect((17,27,29,36),2,width=2); rect((35,27,47,36),2,width=2)
    elif style=="video":
        rect((11,18,43,46),4)
        poly([(43,26),(54,20),(54,44),(43,38)])
        poly([(22,25),(22,39),(34,32)],fill=fg)
    elif style=="image":
        rect((11,15,53,49),4)
        ellipse((37,21,44,28),fill=fg,width=0)
        line([(16,44),(26,32),(33,39),(39,33),(49,44)])
    elif style=="file":
        poly([(18,12),(37,12),(48,23),(48,52),(18,52)])
        line([(37,12),(37,23),(48,23)])
        line([(24,33),(42,33)]); line([(24,41),(40,41)])
    elif style=="logs":
        rect((16,12,48,52),3)
        for y in (23,32,41):
            ellipse((22,y-1,25,y+2),fill=fg,width=0); line([(29,y+1),(42,y+1)],2)
    elif style=="database":
        ellipse((12,12,52,26))
        line([(12,19),(12,45)]); line([(52,19),(52,45)])
        for y in (28,41):
            draw.arc(box((12,y-7,52,y+7)),start=0,end=180,fill=fg,width=round(2.5*scale))
        draw.arc(box((12,38,52,52)),start=0,end=180,fill=fg,width=round(2.5*scale))
    elif style=="chart":
        line([(13,14),(13,50),(52,50)])
        line([(17,41),(26,28),(33,35),(45,17),(51,22)])
        for x,y in [(17,41),(26,28),(33,35),(45,17)]:
            ellipse((x-2,y-2,x+2,y+2),fill=fg,width=0)
    elif style=="grid":
        for y in range(3):
            for x in range(3):
                rect((14+x*13,14+y*13,24+x*13,24+y*13),1.5,fill=fg if (x+y)%3==0 else None,width=1.8)
    elif style=="package":
        poly([(12,22),(32,12),(52,22),(52,43),(32,53),(12,43)])
        line([(12,22),(32,33),(52,22)]); line([(32,33),(32,53)])
        line([(22,17),(42,28)])
    elif style=="container":
        rect((9,17,55,47),3)
        for x in (19,28,37,46):
            line([(x,23),(x,41)],2)
    elif style=="network":
        ellipse((26,10,38,22),fill=bg)
        ellipse((10,42,22,54),fill=bg)
        ellipse((42,42,54,54),fill=bg)
        line([(32,22),(32,33),(16,33),(16,42)])
        line([(32,33),(48,33),(48,42)])
    elif style=="connector":
        rect((10,25,27,39),3); rect((37,25,54,39),3)
        line([(27,32),(37,32)]); line([(19,18),(19,25)]); line([(45,39),(45,46)])
    elif style=="decision":
        poly([(32,10),(54,32),(32,54),(10,32)])
        line([(22,32),(42,32)])
        line([(36,26),(42,32),(36,38)])
    elif style=="workflow":
        rect((21,9,43,22),2); rect((9,42,27,54),2); rect((37,42,55,54),2)
        line([(32,22),(32,34),(18,34),(18,42)])
        line([(32,34),(46,34),(46,42)])
    elif style=="tools":
        line([(15,49),(45,19)],4); ellipse((38,12,51,25))
        line([(15,17),(47,49)],3); rect((10,12,20,22),2)
    else:
        # Component and transformation: linked blocks.
        rect((12,12,30,30),3); rect((34,34,52,52),3)
        line([(30,21),(43,21),(43,34)])
        line([(21,30),(21,43),(34,43)])
    return im.resize((96,96),Image.Resampling.LANCZOS)


class IconStore:
    def __init__(self,output_dir,custom_dir=None):
        self.root=Path(output_dir).resolve()
        self.icon_dir=self.root/"icons"
        if self.icon_dir.is_symlink():
            raise ValueError("Render icon directory must not be a symlink")
        self.icon_dir.mkdir(parents=True,exist_ok=True)
        self.custom_dir=Path(custom_dir).resolve() if custom_dir else None
        if self.custom_dir is not None and not self.custom_dir.is_dir():
            raise ValueError("Custom icon directory does not exist")
        self.cache={}
        self.manifest={}

    def get(self,key):
        key=normalized_key(key)
        if key in self.cache:
            return self.cache[key]
        target=self.icon_dir/f"{key}.png"
        source="original_generic_pictogram"
        image=None
        if self.custom_dir:
            candidate=self.custom_dir/f"{key}.png"
            try:
                # Accept only bounded PNGs inside the user-specified directory;
                # decode/re-encode to strip metadata and unrelated payloads.
                candidate=candidate.resolve()
                if candidate.is_relative_to(self.custom_dir) and candidate.is_file() and candidate.stat().st_size<=2_000_000:
                    with Image.open(candidate) as raw:
                        if raw.format=="PNG" and 0<raw.width<=1024 and 0<raw.height<=1024:
                            raw.load()
                            image=raw.convert("RGBA")
                            image.thumbnail((90,90),Image.Resampling.LANCZOS)
                            canvas=Image.new("RGBA",(96,96),(0,0,0,0))
                            canvas.alpha_composite(image,((96-image.width)//2,(96-image.height)//2))
                            image=canvas
                            source="user_supplied_local_png"
            except (OSError,ValueError,Image.DecompressionBombError):
                image=None
        if image is None:
            image=generic_icon(key)
        # Replace, rather than following a pre-existing symlink.
        temp=target.with_suffix(".tmp.png")
        if temp.is_symlink():
            temp.unlink()
        image.save(temp,format="PNG")
        temp.replace(target)
        relative=f"icons/{key}.png"
        self.cache[key]=relative
        self.manifest[key]={"path":relative,"origin":source,
                            "generic_category":ALIASES.get(key,"component") if source.startswith("original_") else None}
        return relative
