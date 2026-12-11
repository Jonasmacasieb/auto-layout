import unittest

from shezart.integrations.photoshop.bridge import _photoshop_connection_error
from shezart.integrations.photoshop.jsx_builder import build_jsx
from shezart.models.project import Asset, Project


class TestPhotoshopJsx(unittest.TestCase):
    def test_new_document_uses_pixel_ruler_units_and_restores_preference(self):
        project = Project(width=6000, height=6000, dpi=150)

        script = build_jsx(project, "output.psd")

        create_document = (
            "try{app.displayDialogs=DialogModes.NO;"
            "app.preferences.rulerUnits=Units.PIXELS;"
            "doc=app.documents.add(6000,6000,150,'SHEZART JERSEY',"
            "NewDocumentMode.RGB,DocumentFill.TRANSPARENT);}"
            "finally{app.preferences.rulerUnits=oldUnits;app.displayDialogs=oldDialogs;}"
        )
        self.assertIn(create_document, script)
        self.assertIn("var oldDialogs=app.displayDialogs;", script)
        self.assertLess(script.index("app.preferences.rulerUnits=Units.PIXELS"), script.index("app.documents.add"))

    def test_windows_asset_and_output_paths_are_escaped(self):
        project = Project(assets=[
            Asset(name="Front artwork", source=r"C:\Users\JONAS\design.png")
        ])

        script = build_jsx(project, r"C:\Users\JONAS\output.psd")

        self.assertIn(r"var f=new File('C:\\Users\\JONAS\\design.png');", script)
        self.assertIn("if(!f.exists){throw new Error('Missing image asset: '+f.fsName);}", script)
        self.assertIn(r"var out=new File('C:\\Users\\JONAS\\output.psd');", script)

    def test_asset_vector_trace_is_written_as_editable_photoshop_path(self):
        project = Project(assets=[
            Asset(
                name="Front crest",
                panel="FRONT",
                source="crest.png",
                vector_points=[[12, 14], [40, 14], [30, 42]],
            )
        ])

        script = build_jsx(project, "output.psd")

        self.assertIn("app.preferences.rulerUnits=Units.PIXELS;", script)
        self.assertIn("trace_point_0.anchor=[12.000000,14.000000];", script)
        self.assertIn(
            "doc.pathItems.add('TRACE 001 - FRONT - Front crest',[ trace_subpath_0 ]);",
            script,
        )

    def test_missing_photoshop_connection_has_actionable_error(self):
        error=_photoshop_connection_error(RuntimeError("Photoshop.Application unavailable"))

        self.assertIn("Adobe Photoshop is unavailable",str(error))
        self.assertIn("Photoshop Web/browser versions",str(error))
        self.assertIn("py -m pip install --force-reinstall pywin32",str(error))


if __name__ == "__main__":
    unittest.main()
