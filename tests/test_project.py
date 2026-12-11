import tempfile,unittest
from pathlib import Path
from shezart.models.project import Project,Asset
class TestProject(unittest.TestCase):
 def test_default_canvas_is_20_inches_square_at_150_dpi(self):
  p=Project()
  self.assertEqual((p.width,p.height,p.dpi),(3000,3000,150))
 def test_from_inches_converts_to_pixels(self):
  p=Project.from_inches(40,40,150)
  self.assertEqual((p.width,p.height,p.dpi),(6000,6000,150))
 def test_from_inches_rejects_nonpositive_dimensions(self):
  with self.assertRaises(ValueError):Project.from_inches(0,40,150)
 def test_roundtrip(self):
  p=Project(name="test",reference_image="reference.png",assets=[
   Asset(name="logo",object_type="logo",vector_points=[[10,20],[30,20],[30,40]])
  ])
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/"p.json";p.save(f);q=Project.load(f)
   self.assertEqual(q.name,"test");self.assertEqual(q.reference_image,"reference.png");self.assertEqual(q.assets[0].name,"logo")
   self.assertEqual(q.assets[0].vector_points,[[10,20],[30,20],[30,40]])
   self.assertEqual(q.assets[0].object_type,"logo")
if __name__=="__main__":unittest.main()
