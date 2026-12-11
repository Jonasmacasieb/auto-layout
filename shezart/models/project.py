
from dataclasses import dataclass, asdict, field
from pathlib import Path
import json, uuid
import math

PANELS = ("FRONT", "BACK", "SLEEVES")

@dataclass
class Asset:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    name: str = "New Asset"
    kind: str = "image"
    panel: str = "FRONT"
    x: float = 300
    y: float = 300
    w: float = 250
    h: float = 150
    rotation: float = 0
    source: str = ""
    text: str = ""
    font_size: int = 72
    color: str = "#ffffff"
    visible: bool = True
    opacity: int = 100
    object_type: str = ""
    vector_points: list[list[float]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data):
        return cls(**{k:v for k,v in data.items() if k in cls.__dataclass_fields__})

@dataclass
class Project:
    name: str = "Untitled Jersey Project"
    width: int = 3000
    height: int = 3000
    dpi: int = 150
    template_psd: str = ""
    reference_image: str = ""
    assets: list = field(default_factory=list)
    version: int = 2

    @classmethod
    def from_inches(cls, width_inches, height_inches, dpi):
        if not all(math.isfinite(value) for value in (width_inches, height_inches, dpi)):
            raise ValueError("Document dimensions and resolution must be finite numbers.")
        if width_inches <= 0 or height_inches <= 0 or dpi <= 0:
            raise ValueError("Document dimensions and resolution must be greater than zero.")
        if not float(dpi).is_integer():
            raise ValueError("Resolution must be a whole number of DPI.")
        width = round(width_inches * dpi)
        height = round(height_inches * dpi)
        if width <= 0 or height <= 0:
            raise ValueError("Document dimensions are too small at this resolution.")
        return cls(width=width, height=height, dpi=int(dpi))

    def to_dict(self):
        d=asdict(self)
        d["assets"]=[asdict(a) for a in self.assets]
        return d

    def save(self,path):
        Path(path).write_text(json.dumps(self.to_dict(),indent=2),encoding="utf-8")

    @classmethod
    def load(cls,path):
        d=json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(name=d.get("name","Untitled Jersey Project"),width=int(d.get("width",1000)),
                   height=int(d.get("height",1400)),dpi=int(d.get("dpi",300)),
                   template_psd=d.get("template_psd",""),reference_image=d.get("reference_image",""),version=int(d.get("version",2)),
                   assets=[Asset.from_dict(a) for a in d.get("assets",[])])
