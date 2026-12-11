from io import BytesIO
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from shezart.services.gemini_auto_layout_service import (
    _normalized_polygon,
    _request_analysis,
    _request_openai_analysis,
    auto_layout_with_gemini,
    auto_layout_with_openai,
)


class TestGeminiAutoLayout(unittest.TestCase):
    def test_gemini_layout_forwards_content_mode(self):
        with patch(
            "shezart.services.gemini_auto_layout_service._auto_layout_with_request",
            return_value=object(),
        ) as run_layout:
            auto_layout_with_gemini(
                "reference.png",
                "output",
                200,
                300,
                "test-key",
                content_mode="graphics_only",
            )

        self.assertEqual(run_layout.call_args.args[5], "Gemini")
        self.assertEqual(run_layout.call_args.args[7], "graphics_only")

    def test_gemini_full_trace_content_mode_is_supported(self):
        with patch(
            "shezart.services.gemini_auto_layout_service._auto_layout_with_request",
            return_value=object(),
        ) as run_layout:
            auto_layout_with_gemini(
                "reference.png",
                "output",
                200,
                300,
                "test-key",
                content_mode="full_trace",
            )

        self.assertEqual(run_layout.call_args.args[7], "full_trace")

    def test_request_sends_image_with_api_key_header(self):
        response_body = {
            "candidates": [
                {"content": {"parts": [{"text": '{"panels": []}'}]}}
            ]
        }

        captured = {}

        def fake_urlopen(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return BytesIO(json.dumps(response_body).encode("utf-8"))

        with patch(
            "shezart.services.gemini_auto_layout_service.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            result = _request_analysis(
                b"image-bytes",
                "test-key",
                "Keep each logo and number as its own object.",
            )

        self.assertEqual(result, {"panels": []})
        self.assertEqual(captured["timeout"], 120)
        self.assertEqual(
            captured["request"].full_url,
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-3.5-flash-lite:generateContent",
        )
        self.assertEqual(captured["request"].get_header("X-goog-api-key"), "test-key")
        self.assertNotIn("test-key", captured["request"].full_url)
        body = json.loads(captured["request"].data.decode("utf-8"))
        self.assertEqual(body["contents"][0]["parts"][1]["inlineData"]["data"], "aW1hZ2UtYnl0ZXM=")
        prompt = body["contents"][0]["parts"][0]["text"]
        self.assertIn("Keep each logo and number as its own object.", prompt)
        self.assertIn("Keep the required FRONT/BACK panels", prompt)

    def test_openai_request_sends_reference_and_both_prompts(self):
        response_body = {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": '{"panels": []}'}
                    ],
                }
            ]
        }
        captured = {}

        def fake_urlopen(request, timeout):
            captured["request"] = request
            captured["timeout"] = timeout
            return BytesIO(json.dumps(response_body).encode("utf-8"))

        with patch(
            "shezart.services.gemini_auto_layout_service.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            result = _request_openai_analysis(
                b"image-bytes",
                "test-openai-key",
                "Preserve the reference colors.",
                "Trace each crest and stripe separately.",
                content_mode="graphics_only",
            )

        request = captured["request"]
        self.assertEqual(result, {"panels": []})
        self.assertEqual(captured["timeout"], 120)
        self.assertEqual(request.full_url, "https://api.openai.com/v1/responses")
        self.assertEqual(request.get_header("Authorization"), "Bearer test-openai-key")
        self.assertNotIn("test-openai-key", request.full_url)
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["model"], "gpt-6-luna")
        self.assertFalse(body["store"])
        self.assertEqual(
            body["input"][0]["content"][1]["image_url"],
            "data:image/jpeg;base64,aW1hZ2UtYnl0ZXM=",
        )
        self.assertEqual(body["input"][0]["content"][1]["detail"], "high")
        prompt = body["input"][0]["content"][0]["text"]
        self.assertIn("Preserve the reference colors.", prompt)
        self.assertIn("Trace each crest and stripe separately.", prompt)
        self.assertIn("Identify text and number polygons", prompt)
        self.assertEqual(body["text"]["format"]["type"], "json_schema")
        self.assertTrue(body["text"]["format"]["strict"])

    def test_online_layout_creates_transparent_component_layers(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            image = Image.new("RGB", (100, 60), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((10, 9, 40, 50), fill="#176b55")
            draw.rectangle((60, 9, 90, 50), fill="#176b55")
            draw.rectangle((18, 24, 30, 34), fill="#ffcc00")
            image.save(source)

            analysis = {
                "panels": [
                    {
                        "panel": "FRONT",
                        "polygon": [[100, 150], [400, 150], [400, 850], [100, 850]],
                        "elements": [
                            {
                                "name": "TEAM",
                                "kind": "text",
                                "polygon": [[180, 400], [310, 400], [245, 580]],
                            },
                            {
                                "name": "CREST",
                                "kind": "logo",
                                "polygon": [[180, 200], [300, 200], [300, 300], [180, 300]],
                            },
                        ],
                    },
                    {
                        "panel": "BACK",
                        "polygon": [[600, 150], [900, 150], [900, 850], [600, 850]],
                        "elements": [],
                    },
                ]
            }
            extra_prompt = "Keep sleeve stripes separate from the jersey body."
            with patch(
                "shezart.services.gemini_auto_layout_service._request_analysis",
                return_value=analysis,
            ) as request_analysis:
                result = auto_layout_with_gemini(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    "test-key",
                    extra_prompt=extra_prompt,
                )

            self.assertEqual(request_analysis.call_args.kwargs["extra_prompt"], extra_prompt)
            text_asset = next(asset for asset in result.assets if "text - TEAM" in asset.name)
            self.assertTrue(Path(text_asset.source).is_file())
            with Image.open(text_asset.source) as layer:
                self.assertEqual(layer.mode, "RGBA")
                self.assertEqual(layer.getpixel((0, 10))[3], 0)
                self.assertGreater(layer.getpixel((6, 4))[3], 0)
            self.assertTrue(any("sent to Gemini" in warning for warning in result.warnings))
            self.assertTrue(all(len(asset.vector_points) >= 3 for asset in result.assets))
            self.assertTrue(all(
                text_asset.x <= x <= text_asset.x + text_asset.w
                and text_asset.y <= y <= text_asset.y + text_asset.h
                for x, y in text_asset.vector_points
            ))

    def test_openai_layout_uses_internal_prompts_and_creates_vector_traces(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            image = Image.new("RGB", (100, 60), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((10, 9, 40, 50), fill="#176b55")
            draw.rectangle((60, 9, 90, 50), fill="#176b55")
            draw.rectangle((18, 24, 30, 34), fill="#ffcc00")
            image.save(source)
            analysis = {
                "panels": [
                    {
                        "panel": "FRONT",
                        "polygon": [[100, 150], [400, 150], [400, 850], [100, 850]],
                        "elements": [
                            {
                                "name": "TEAM",
                                "kind": "text",
                                "polygon": [[180, 400], [310, 400], [245, 580]],
                            },
                            {
                                "name": "CREST",
                                "kind": "logo",
                                "polygon": [[180, 200], [300, 200], [300, 300], [180, 300]],
                            },
                        ],
                    },
                    {
                        "panel": "BACK",
                        "polygon": [[600, 150], [900, 150], [900, 850], [600, 850]],
                        "elements": [],
                    },
                ]
            }
            with patch(
                "shezart.services.gemini_auto_layout_service._request_openai_analysis",
                return_value=analysis,
            ) as request_analysis:
                result = auto_layout_with_openai(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    "test-key",
                )

            prompts = request_analysis.call_args.kwargs
            self.assertIn("sharp-edged rectangle", prompts["design_prompt"])
            self.assertIn("separate transparent raster layer", prompts["separation_prompt"])
            self.assertEqual(prompts["content_mode"], "all")
            self.assertTrue(result.assets)
            self.assertTrue(all(len(asset.vector_points) >= 3 for asset in result.assets))
            self.assertTrue(all(Path(asset.source).is_file() for asset in result.assets))
            self.assertTrue(any("sent to OpenAI" in warning for warning in result.warnings))
            self.assertTrue(any(asset.object_type == "text" for asset in result.assets))
            self.assertTrue(any(asset.object_type == "logo" for asset in result.assets))

            with patch(
                "shezart.services.gemini_auto_layout_service._request_openai_analysis",
                return_value=analysis,
            ) as request_analysis:
                graphics_only = auto_layout_with_openai(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    "test-key",
                    content_mode="graphics_only",
                )
            self.assertEqual(request_analysis.call_args.kwargs["content_mode"], "graphics_only")
            self.assertFalse(any(
                asset.object_type in ("text", "number")
                for asset in graphics_only.assets
            ))
            self.assertTrue(any(asset.object_type == "logo" for asset in graphics_only.assets))

    def test_online_background_only_returns_panel_layers_only(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "design.png"
            Image.new("RGB", (100, 60), "white").save(source)
            analysis = {
                "panels": [
                    {
                        "panel": "FRONT",
                        "polygon": [[100, 150], [400, 150], [400, 850], [100, 850]],
                        "elements": [
                            {
                                "name": "TEAM",
                                "kind": "text",
                                "polygon": [[180, 400], [310, 400], [245, 580]],
                            },
                        ],
                    },
                    {
                        "panel": "BACK",
                        "polygon": [[600, 150], [900, 150], [900, 850], [600, 850]],
                        "elements": [],
                    },
                ]
            }
            with patch(
                "shezart.services.gemini_auto_layout_service._request_analysis",
                return_value=analysis,
            ):
                result = auto_layout_with_gemini(
                    source,
                    Path(temp_dir) / "out",
                    200,
                    200,
                    "test-key",
                    content_mode="background_only",
                )

            self.assertEqual(
                [asset.object_type for asset in result.assets],
                ["panel", "panel"],
            )

    def test_rejects_polygon_coordinates_outside_normalized_image(self):
        with self.assertRaisesRegex(ValueError, "within 0..1000"):
            _normalized_polygon(
                [[-1, 0], [100, 0], [100, 100]], 100, 60, "invalid"
            )


if __name__ == "__main__":
    unittest.main()
