import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from shezart.services.auto_layout_service import _detect_panels, auto_layout_flat_artwork


class TestAutoLayout(unittest.TestCase):
    def make_flat_artwork(self, path):
        image = Image.new("RGB", (240, 140), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((10, 10, 100, 130), fill="#176b55")
        draw.rectangle((140, 10, 230, 130), fill="#176b55")
        draw.text((25, 40), "TEST", fill="white")
        image.save(path)

    def test_detects_two_side_by_side_panels(self):
        image = np.full((140, 240, 3), 255, dtype=np.uint8)
        image[10:130, 10:100] = (23, 107, 85)
        image[10:130, 140:230] = (23, 107, 85)
        panels = _detect_panels(image)
        self.assertEqual(len(panels), 2)
        self.assertLess(panels[0][0], panels[1][0])

    def test_auto_layout_creates_separate_panel_and_ocr_layers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            self.make_flat_artwork(source)
            mocked_ocr = [
                ([[25, 40], [65, 40], [65, 60], [25, 60]], "TEST", 0.95),
            ]
            with patch("shezart.services.auto_layout_service._run_ocr", return_value=mocked_ocr):
                result = auto_layout_flat_artwork(source, Path(temp_dir) / "out", 200, 200)

            names = [asset.name for asset in result.assets]
            self.assertEqual(names[0], "FRONT - artwork and pattern")
            self.assertIn("FRONT - text - TEST", names)
            self.assertEqual(names[-1], "BACK - artwork and pattern")
            text_asset = next(asset for asset in result.assets if " - text - " in asset.name)
            self.assertEqual(text_asset.object_type, "text")
            self.assertTrue(all(Path(asset.source).is_file() for asset in result.assets))
            self.assertTrue(any("upscale" in warning for warning in result.warnings))

    def test_graphics_only_mode_cleans_but_omits_ocr_text_layers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            self.make_flat_artwork(source)
            mocked_ocr = [
                ([[25, 40], [65, 40], [65, 60], [25, 60]], "13", 0.95),
            ]
            with patch("shezart.services.auto_layout_service._run_ocr", return_value=mocked_ocr):
                result = auto_layout_flat_artwork(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    content_mode="graphics_only",
                )

            self.assertEqual(
                [asset.object_type for asset in result.assets],
                ["panel", "panel"],
            )
            self.assertTrue(all(Path(asset.source).is_file() for asset in result.assets))
            self.assertTrue(any("omitted from separate layers" in warning for warning in result.warnings))

    def test_offline_layout_extracts_distinct_color_regions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            image = Image.new("RGB", (240, 140), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((10, 10, 100, 130), fill="#176b55")
            draw.rectangle((140, 10, 230, 130), fill="#176b55")
            draw.rectangle((25, 25, 55, 55), fill="#ffcc00")
            draw.rectangle((155, 25, 185, 55), fill="#ffcc00")
            image.save(source)

            with patch("shezart.services.auto_layout_service._run_ocr", return_value=[]):
                result = auto_layout_flat_artwork(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                )

            regions = [
                asset for asset in result.assets
                if asset.object_type == "graphic"
            ]
            self.assertGreaterEqual(len(regions), 2)
            self.assertTrue(all(len(asset.vector_points) >= 3 for asset in regions))
            self.assertTrue(all(Path(asset.source).is_file() for asset in regions))
            self.assertTrue(any("gradients" in warning for warning in result.warnings))

    def test_background_only_mode_omits_text_logo_and_color_regions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            image = Image.new("RGB", (240, 140), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((10, 10, 100, 130), fill="#176b55")
            draw.rectangle((140, 10, 230, 130), fill="#176b55")
            draw.rectangle((25, 25, 55, 55), fill="#ffcc00")
            draw.text((25, 60), "TEST", fill="white")
            image.save(source)

            with patch(
                "shezart.services.auto_layout_service._run_ocr",
                return_value=[
                    ([[25, 60], [65, 60], [65, 80], [25, 80]], "TEST", 0.95),
                ],
            ):
                result = auto_layout_flat_artwork(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    content_mode="background_only",
                )

            self.assertEqual(
                [asset.object_type for asset in result.assets],
                ["panel", "panel"],
            )
            self.assertTrue(any("background-only mode" in warning for warning in result.warnings))

    def test_full_trace_mode_keeps_text_and_color_regions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            image = Image.new("RGB", (240, 140), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((10, 10, 100, 130), fill="#176b55")
            draw.rectangle((140, 10, 230, 130), fill="#176b56")
            draw.rectangle((25, 25, 55, 55), fill="#ffcc00")
            draw.text((25, 60), "TEST", fill="white")
            image.save(source)

            with patch(
                "shezart.services.auto_layout_service._run_ocr",
                return_value=[
                    ([[25, 60], [65, 60], [65, 80], [25, 80]], "TEST", 0.95),
                ],
            ):
                result = auto_layout_flat_artwork(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    content_mode="full_trace",
                )

            self.assertTrue(any(asset.object_type == "text" for asset in result.assets))
            self.assertTrue(any(asset.object_type == "graphic" for asset in result.assets))
            self.assertTrue(all(
                len(asset.vector_points) >= 3
                for asset in result.assets
                if asset.object_type in ("text", "graphic")
            ))

    def test_full_trace_groups_repeated_pattern_components(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "single_panel.png"
            image = Image.new("RGB", (400, 300), "#176b55")
            draw = ImageDraw.Draw(image)
            for row in range(4):
                for column in range(7):
                    x0 = 35 + column * 50
                    y0 = 45 + row * 55
                    draw.ellipse((x0, y0, x0 + 18, y0 + 18), fill="#ffcc00")
            image.save(source)

            with patch("shezart.services.auto_layout_service._run_ocr", return_value=[]):
                result = auto_layout_flat_artwork(
                    source,
                    Path(temp_dir) / "out",
                    300,
                    300,
                    content_mode="full_trace",
                )

            self.assertEqual([asset.object_type for asset in result.assets], ["panel", "graphic"])
            pattern_asset = result.assets[1]
            self.assertIn("pattern region", pattern_asset.name)
            self.assertGreaterEqual(len(pattern_asset.vector_points), 3)

    def test_full_trace_does_not_group_long_stripes_as_pattern(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "stripes.png"
            image = Image.new("RGB", (400, 300), "#176b55")
            draw = ImageDraw.Draw(image)
            for index in range(5):
                draw.rectangle(
                    (20 + index * 60, 30, 55 + index * 60, 230),
                    fill="#ffcc00",
                )
            image.save(source)

            with patch("shezart.services.auto_layout_service._run_ocr", return_value=[]):
                result = auto_layout_flat_artwork(
                    source,
                    Path(temp_dir) / "out",
                    300,
                    300,
                    content_mode="full_trace",
                )

            self.assertFalse(
                any("pattern region" in asset.name for asset in result.assets)
            )
            self.assertTrue(
                any("stripe region" in asset.name for asset in result.assets)
            )

    def test_rejects_artwork_without_two_panels(self):
        image = np.full((100, 120, 3), 255, dtype=np.uint8)
        image[10:90, 10:110] = (23, 107, 85)
        with self.assertRaisesRegex(ValueError, "two side-by-side"):
            _detect_panels(image)


if __name__ == "__main__":
    unittest.main()
