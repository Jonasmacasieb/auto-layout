import tempfile,unittest
from pathlib import Path
from PIL import Image
from shezart.models.project import Project
from shezart.core.renderer import render_panel,export_png
class TestRender(unittest.TestCase):
 def test_size(self):
  p=Project(width=320,height=480)
  self.assertEqual(render_panel(p,"FRONT").size,(320,480))
 def test_preview_size(self):
  p=Project(width=6000,height=6000,dpi=150)
  self.assertEqual(render_panel(p,"FRONT",size=(300,300)).size,(300,300))
 def test_reference_is_preview_only(self):
  p=Project(width=4,height=4,dpi=150)
  with tempfile.TemporaryDirectory() as d:
   reference=Path(d)/"reference.png"
   output=Path(d)/"preview.png"
   Image.new("RGBA",(2,2),(255,0,0,255)).save(reference)
   plain=render_panel(p,"FRONT",guides=False)
   guided=render_panel(p,"FRONT",guides=False,reference=str(reference))
   self.assertNotEqual(guided.getpixel((1,1)),plain.getpixel((1,1)))
   export_png(p,"FRONT",output)
   with Image.open(output) as exported:
    self.assertEqual(exported.convert("RGBA").getpixel((1,1)),plain.getpixel((1,1)))
if __name__=="__main__":unittest.main()
