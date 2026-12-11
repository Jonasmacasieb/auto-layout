import base64
from io import BytesIO
import json
import math
from pathlib import Path
import urllib.error
import urllib.request
import uuid

import cv2
import numpy as np
from PIL import Image

from shezart.models.project import Asset
from shezart.services.auto_layout_service import AutoLayoutOutput


_MODEL = "gemini-3.5-flash-lite"
_OPENAI_MODEL = "gpt-6-luna"
_MAX_IMAGE_BYTES = 14_000_000
_MAX_ELEMENTS_PER_PANEL = 30
_MAX_POLYGON_POINTS = 100
_GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    + _MODEL
    + ":generateContent"
)
_OPENAI_URL = "https://api.openai.com/v1/responses"

_POINTS_SCHEMA = {
    "type": "array",
    "items": {
        "type": "array",
        "items": {"type": "number"},
        "minItems": 2,
        "maxItems": 2,
    },
    "minItems": 3,
    "maxItems": _MAX_POLYGON_POINTS,
}

_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "panels": {
            "type": "array",
            "minItems": 2,
            "maxItems": 2,
            "items": {
                "type": "object",
                "properties": {
                    "panel": {"type": "string", "enum": ["FRONT", "BACK"]},
                    "polygon": _POINTS_SCHEMA,
                    "elements": {
                        "type": "array",
                        "maxItems": _MAX_ELEMENTS_PER_PANEL,
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "kind": {
                                    "type": "string",
                                    "enum": ["text", "logo", "number", "sponsor", "graphic"],
                                },
                                "polygon": _POINTS_SCHEMA,
                            },
                            "required": ["name", "kind", "polygon"],
                        },
                    },
                },
                "required": ["panel", "polygon", "elements"],
            },
        }
    },
    "required": ["panels"],
}

_OPENAI_POINTS_SCHEMA = {
    "type": "array",
    "items": {
        "type": "array",
        "items": {"type": "number"},
    },
}

_OPENAI_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "panels": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "panel": {"type": "string", "enum": ["FRONT", "BACK"]},
                    "polygon": _OPENAI_POINTS_SCHEMA,
                    "elements": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "kind": {
                                    "type": "string",
                                    "enum": ["text", "logo", "number", "sponsor", "graphic"],
                                },
                                "polygon": _OPENAI_POINTS_SCHEMA,
                            },
                            "required": ["name", "kind", "polygon"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["panel", "polygon", "elements"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["panels"],
    "additionalProperties": False,
}

_PROMPT = (
    "Analyze this flat jersey design sheet, which has FRONT and BACK panels. "
    "Return exactly two panels, assigning the left panel to FRONT and the right "
    "panel to BACK. Trace each printable panel's visible outer boundary as a polygon; "
    "follow a sharp rectangular boundary when the reference or user instructions "
    "specify a flat rectangle. For each "
    "separately movable visible text, number, logo, sponsor, or distinct graphic, "
    "return a tight polygon around the visible pixels only. Do not include an "
    "entire panel as an element. Use coordinates on a 0-to-1000 grid relative to "
    "the full image, with [0,0] at the top-left. Keep names short and readable. "
    "Use at most 100 points per polygon and return no more than 30 elements per panel. "
    "These polygons are approximate; do not invent elements that are not visible."
)

_OPENAI_DESIGN_PROMPT = (
    "Analyze the reference as two flat print panels: FRONT on the left and BACK on "
    "the right, each a separate sharp-edged rectangle on white. Follow the "
    "rectangular panel borders; do not infer jersey shapes, collars, sleeves, "
    "armholes, stitches, folds, 3D, or perspective. Preserve the visible colors, "
    "textures, gradients, and patterns edge-to-edge as shown, maintaining "
    "continuity between panels where it is visible in the reference. Keep existing "
    "text, numbers, logos, crests, and sponsor marks as they appear; do not remove, "
    "add, or invent any. This analyzes the supplied reference, not a request to "
    "generate a new image. Only process artwork and marks I own or am authorized to use."
)

_OPENAI_SEPARATION_PROMPT = (
    "Create one base artwork layer for each panel, plus a separate transparent "
    "raster layer and editable polygon path for every existing visible text, "
    "number, logo, crest, sponsor, stripe, or other distinct printed object. Keep "
    "each object on the correct FRONT or BACK panel, do not merge neighboring "
    "objects, and trace each visible boundary closely. Do not create sleeves or "
    "objects that are not in the reference."
)


def _build_prompt(design_prompt="", separation_prompt="", extra_prompt=""):
    prompt = _PROMPT
    has_custom_instructions = False
    for label, instruction in (
        ("Design guidance", design_prompt),
        ("Layer separation instructions", separation_prompt),
        ("Additional user instructions", extra_prompt),
    ):
        instruction = (instruction or "").strip()
        if instruction:
            has_custom_instructions = True
            prompt += "\n%s: %s" % (label, instruction)
    if has_custom_instructions:
        prompt += (
            "\nKeep the required FRONT/BACK panels, object polygons, coordinates, "
            "and structured response format."
        )
    return prompt


def _image_data(image_path):
    with Image.open(image_path) as source:
        image = source.convert("RGB")
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=92)
    image_bytes = buffer.getvalue()
    if len(image_bytes) > _MAX_IMAGE_BYTES:
        raise ValueError(
            "The compressed reference image is too large for the online AI request. "
            "Use a smaller image."
        )
    return image, image_bytes


def _request_analysis(
    image_bytes, api_key, extra_prompt="", design_prompt="", separation_prompt=""
):
    prompt = _build_prompt(design_prompt, separation_prompt, extra_prompt)
    request_body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inlineData": {
                            "mimeType": "image/jpeg",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": _RESPONSE_SCHEMA,
            "maxOutputTokens": 8192,
        },
    }
    request = urllib.request.Request(
        _GEMINI_URL,
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            "Gemini request failed (HTTP %d): %s" % (error.code, details[:1200])
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError("Could not connect to Gemini: %s" % error.reason) from error
    except json.JSONDecodeError as error:
        raise RuntimeError("Gemini returned an invalid JSON response.") from error

    candidates = response_data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini did not return an analysis candidate.")
    parts = candidates[0].get("content", {}).get("parts", [])
    text = next((part.get("text") for part in parts if part.get("text")), None)
    if not text:
        raise RuntimeError("Gemini returned no structured analysis.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise RuntimeError("Gemini returned malformed structured analysis.") from error


def _request_openai_analysis(
    image_bytes,
    api_key,
    design_prompt=_OPENAI_DESIGN_PROMPT,
    separation_prompt=_OPENAI_SEPARATION_PROMPT,
    content_mode="all",
):
    prompt = _build_prompt(design_prompt, separation_prompt)
    if content_mode == "graphics_only":
        prompt += (
            "\nIdentify text and number polygons so the application can remove them "
            "from the base artwork, but classify text-only sponsor wordmarks as text. "
            "Keep logos and non-text graphics as separate objects."
        )
    image_data = base64.b64encode(image_bytes).decode("ascii")
    request_body = {
        "model": _OPENAI_MODEL,
        "store": False,
        "input": [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt},
                    {
                        "type": "input_image",
                        "image_url": "data:image/jpeg;base64," + image_data,
                        "detail": "high",
                    },
                ],
            }
        ],
        "text": {
            "format": {
                "type": "json_schema",
                "name": "jersey_layer_trace",
                "strict": True,
                "schema": _OPENAI_RESPONSE_SCHEMA,
            }
        },
        "max_output_tokens": 16384,
    }
    request = urllib.request.Request(
        _OPENAI_URL,
        data=json.dumps(request_body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            "OpenAI request failed (HTTP %d): %s" % (error.code, details[:1200])
        ) from error
    except urllib.error.URLError as error:
        raise RuntimeError("Could not connect to OpenAI: %s" % error.reason) from error
    except json.JSONDecodeError as error:
        raise RuntimeError("OpenAI returned an invalid JSON response.") from error

    text = None
    for output in response_data.get("output", []):
        if output.get("type") != "message":
            continue
        for content in output.get("content", []):
            if content.get("type") == "refusal":
                raise RuntimeError("OpenAI declined the image analysis.")
            if content.get("type") == "output_text" and content.get("text"):
                text = content["text"]
                break
        if text:
            break
    if not text:
        raise RuntimeError("OpenAI returned no structured analysis.")
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise RuntimeError("OpenAI returned malformed structured analysis.") from error


def _normalized_polygon(value, image_width, image_height, description):
    if not isinstance(value, list) or not 3 <= len(value) <= _MAX_POLYGON_POINTS:
        raise ValueError("%s polygon has an invalid number of points." % description)
    points = []
    for pair in value:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError("%s polygon contains an invalid point." % description)
        try:
            x, y = float(pair[0]), float(pair[1])
        except (TypeError, ValueError) as error:
            raise ValueError("%s polygon contains non-numeric coordinates." % description) from error
        if not math.isfinite(x) or not math.isfinite(y) or not 0 <= x <= 1000 or not 0 <= y <= 1000:
            raise ValueError("%s polygon coordinates must be within 0..1000." % description)
        points.append(
            [
                round(x * (image_width - 1) / 1000),
                round(y * (image_height - 1) / 1000),
            ]
        )
    polygon = np.asarray(points, dtype=np.int32)
    if cv2.contourArea(polygon) < 1:
        raise ValueError("%s polygon has no visible area." % description)
    return polygon


def _validated_panels(analysis, image_width, image_height):
    if not isinstance(analysis, dict) or not isinstance(analysis.get("panels"), list):
        raise ValueError("AI analysis is missing its panel list.")
    panels = analysis["panels"]
    if len(panels) != 2:
        raise ValueError("AI must identify exactly a FRONT and BACK panel.")
    validated = {}
    for item in panels:
        if not isinstance(item, dict):
            raise ValueError("AI returned an invalid panel record.")
        name = item.get("panel")
        if name not in ("FRONT", "BACK") or name in validated:
            raise ValueError("AI must return one FRONT and one BACK panel.")
        panel_polygon = _normalized_polygon(
            item.get("polygon"), image_width, image_height, name
        )
        panel_area = cv2.contourArea(panel_polygon)
        elements = item.get("elements")
        if not isinstance(elements, list) or len(elements) > _MAX_ELEMENTS_PER_PANEL:
            raise ValueError("%s has an invalid number of design elements." % name)
        validated_elements = []
        for index, element in enumerate(elements, start=1):
            if not isinstance(element, dict):
                raise ValueError("%s element %d from AI is invalid." % (name, index))
            kind = element.get("kind")
            label = element.get("name")
            if kind not in ("text", "logo", "number", "sponsor", "graphic"):
                raise ValueError("%s element %d has an unsupported type." % (name, index))
            if not isinstance(label, str) or not label.strip():
                raise ValueError("%s element %d has no name." % (name, index))
            element_polygon = _normalized_polygon(
                element.get("polygon"),
                image_width,
                image_height,
                "%s element %d" % (name, index),
            )
            if cv2.contourArea(element_polygon) > panel_area * 0.8:
                raise ValueError("%s element %d covers too much of its panel." % (name, index))
            validated_elements.append(
                (kind, " ".join(label.split())[:36], element_polygon)
            )
        validated[name] = (panel_polygon, validated_elements)
    front_bounds = cv2.boundingRect(validated["FRONT"][0])
    back_bounds = cv2.boundingRect(validated["BACK"][0])
    if front_bounds[0] + front_bounds[2] / 2 >= back_bounds[0] + back_bounds[2] / 2:
        raise ValueError("AI must identify the left panel as FRONT and the right panel as BACK.")
    return validated


def _polygon_mask(points, width, height):
    mask = np.zeros((height, width), dtype=np.uint8)
    cv2.fillPoly(mask, [points], 255)
    return mask


def _trace_mask(mask):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    epsilon = max(0.25, perimeter * 0.002)
    points = cv2.approxPolyDP(contour, epsilon, True)
    while len(points) > _MAX_POLYGON_POINTS:
        epsilon *= 1.5
        points = cv2.approxPolyDP(contour, epsilon, True)
    return [[int(point[0][0]), int(point[0][1])] for point in points]


def _create_auto_layout_output(
    source_path,
    output_root,
    canvas_width,
    canvas_height,
    source_image,
    analysis,
    provider,
    content_mode="all",
):
    panels = _validated_panels(analysis, source_image.width, source_image.height)
    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    output_dir = output_root / (
        source_path.stem + "_" + provider.lower() + "_layers_" + uuid.uuid4().hex[:8]
    )
    output_dir.mkdir()
    source_array = np.asarray(source_image)
    assets = []
    warnings = [
        "%s-assisted polygon masks are approximate. Inspect every extracted layer and trace before production."
        % provider,
        "The reference image was sent to %s because online processing was selected." % provider,
        "Text remains raster artwork; the source image cannot recover original vector paths or fonts.",
    ]
    if content_mode == "graphics_only":
        warnings.append("Text and number layers are excluded by the selected content mode.")
    elif content_mode == "full_trace":
        warnings.append(
            "Full trace mode keeps every detectable object, pattern and graphic layer."
        )
    elif content_mode == "background_only":
        warnings.append(
            "Background-only mode keeps the panel artwork and omits all separate objects."
        )
    if source_image.width < canvas_width or source_image.height < canvas_height:
        warnings.append(
            "The source image is %d x %d px; the %d x %d px canvas will upscale it. "
            "Use higher-resolution artwork for production printing."
            % (source_image.width, source_image.height, canvas_width, canvas_height)
        )

    for panel_name in ("FRONT", "BACK"):
        panel_polygon, elements = panels[panel_name]
        x, y, width, height = cv2.boundingRect(panel_polygon)
        if width < 2 or height < 2:
            raise ValueError("%s panel boundary is too small to use." % panel_name)
        panel_image = source_array[y:y + height, x:x + width].copy()
        local_panel_polygon = panel_polygon - np.array([x, y])
        panel_mask = _polygon_mask(local_panel_polygon, width, height)
        cleaned_panel = panel_image.copy()
        element_data = []

        if content_mode == "background_only":
            elements = []

        for element_index, (kind, label, polygon) in enumerate(elements, start=1):
            local_polygon = polygon - np.array([x, y])
            element_mask = _polygon_mask(local_polygon, width, height)
            element_mask = cv2.bitwise_and(element_mask, panel_mask)
            if cv2.countNonZero(element_mask) == 0:
                continue

            x0, y0, element_width, element_height = cv2.boundingRect(
                cv2.findNonZero(element_mask)
            )
            crop = panel_image[y0:y0 + element_height, x0:x0 + element_width]
            alpha = element_mask[y0:y0 + element_height, x0:x0 + element_width]
            alpha = cv2.GaussianBlur(alpha, (3, 3), 0.45)
            layer = Image.fromarray(np.dstack((crop, alpha)), "RGBA")
            element_data.append((
                kind,
                label,
                element_index,
                layer,
                x0,
                y0,
                element_width,
                element_height,
                _trace_mask(element_mask),
            ))

            repair_mask = cv2.dilate(element_mask, np.ones((5, 5), dtype=np.uint8), iterations=1)
            cleaned_panel = cv2.inpaint(
                cleaned_panel, repair_mask, 3, cv2.INPAINT_TELEA
            )

        panel_file = output_dir / (panel_name.lower() + "_artwork.png")
        panel_rgba = np.dstack((cleaned_panel, panel_mask))
        Image.fromarray(panel_rgba, "RGBA").save(panel_file)

        scale = min(canvas_width / width, canvas_height / height) * 0.9
        placed_width, placed_height = width * scale, height * scale
        origin_x, origin_y = (canvas_width - placed_width) / 2, (canvas_height - placed_height) / 2
        panel_vector_points = [
            [
                origin_x + (float(point[0]) - x) * scale,
                origin_y + (float(point[1]) - y) * scale,
            ]
            for point in panel_polygon
        ]
        assets.append(Asset(
            name=panel_name + " - artwork and pattern",
            kind="image",
            object_type="panel",
            panel=panel_name,
            x=origin_x,
            y=origin_y,
            w=placed_width,
            h=placed_height,
            source=str(panel_file.resolve()),
            vector_points=panel_vector_points,
        ))

        for (
            kind,
            label,
            element_index,
            layer,
            x0,
            y0,
            element_width,
            element_height,
            outline,
        ) in element_data:
            if content_mode == "graphics_only" and kind in ("text", "number"):
                continue
            layer_file = output_dir / (
                panel_name.lower() + "_" + kind + "_" + str(element_index) + ".png"
            )
            layer.save(layer_file)
            assets.append(Asset(
                name=panel_name + " - " + kind + " - " + label,
                kind="image",
                object_type=kind,
                panel=panel_name,
                x=origin_x + x0 * scale,
                y=origin_y + y0 * scale,
                w=element_width * scale,
                h=element_height * scale,
                source=str(layer_file.resolve()),
                vector_points=[
                    [
                        origin_x + point[0] * scale,
                        origin_y + point[1] * scale,
                    ]
                    for point in outline
                ],
            ))
        if not element_data:
            warnings.append(
                "%s has no elements %s could separate." % (panel_name, provider)
            )

    return AutoLayoutOutput(assets=assets, output_dir=output_dir, warnings=warnings)


def _auto_layout_with_request(
    image_path,
    output_root,
    canvas_width,
    canvas_height,
    api_key,
    provider,
    request_analysis,
    content_mode="all",
):
    if canvas_width <= 0 or canvas_height <= 0:
        raise ValueError("The project canvas must have positive dimensions.")
    if not isinstance(api_key, str) or not api_key.strip():
        raise ValueError("An %s API key is required for online auto-layout." % provider)

    source_path = Path(image_path)
    source_image, image_bytes = _image_data(source_path)
    analysis = request_analysis(image_bytes, api_key.strip())
    return _create_auto_layout_output(
        source_path,
        output_root,
        canvas_width,
        canvas_height,
        source_image,
        analysis,
        provider,
        content_mode,
    )


def auto_layout_with_gemini(
    image_path,
    output_root,
    canvas_width,
    canvas_height,
    api_key,
    extra_prompt="",
    design_prompt="",
    separation_prompt="",
    content_mode="all",
):
    if content_mode not in ("full_trace", "all", "graphics_only", "background_only"):
        raise ValueError(
            "Content mode must be 'full_trace', 'all', 'graphics_only', or 'background_only'."
        )

    def request_analysis(image_bytes, key):
        return _request_analysis(
            image_bytes,
            key,
            extra_prompt=extra_prompt,
            design_prompt=design_prompt,
            separation_prompt=separation_prompt,
        )

    return _auto_layout_with_request(
        image_path,
        output_root,
        canvas_width,
        canvas_height,
        api_key,
        "Gemini",
        request_analysis,
        content_mode,
    )


def auto_layout_with_openai(
    image_path,
    output_root,
    canvas_width,
    canvas_height,
    api_key,
    design_prompt=_OPENAI_DESIGN_PROMPT,
    separation_prompt=_OPENAI_SEPARATION_PROMPT,
    content_mode="all",
):
    if content_mode not in ("full_trace", "all", "graphics_only", "background_only"):
        raise ValueError(
            "Content mode must be 'full_trace', 'all', 'graphics_only', or 'background_only'."
        )

    def request_analysis(image_bytes, key):
        return _request_openai_analysis(
            image_bytes,
            key,
            design_prompt=design_prompt,
            separation_prompt=separation_prompt,
            content_mode=content_mode,
        )

    return _auto_layout_with_request(
        image_path,
        output_root,
        canvas_width,
        canvas_height,
        api_key,
        "OpenAI",
        request_analysis,
        content_mode,
    )
