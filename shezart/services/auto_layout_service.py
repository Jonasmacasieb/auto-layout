from dataclasses import dataclass
from pathlib import Path
import uuid

from PIL import Image

from shezart.models.project import Asset


@dataclass
class AutoLayoutOutput:
    assets: list
    output_dir: Path
    warnings: list


def _find_runs(values, threshold, max_gap=0):
    indices = [index for index, value in enumerate(values) if value >= threshold]
    if not indices:
        return []
    runs = []
    start = previous = indices[0]
    for index in indices[1:]:
        if index - previous - 1 > max_gap:
            runs.append((start, previous + 1))
            start = index
        previous = index
    runs.append((start, previous + 1))
    return runs


def _detect_panels(image_array):
    import numpy as np

    height, width = image_array.shape[:2]
    foreground = np.max(image_array, axis=2) < 248
    column_counts = foreground.sum(axis=0)
    column_threshold = max(3, int(height * 0.005))
    column_runs = _find_runs(column_counts, column_threshold, max_gap=max(2, int(width * 0.01)))
    column_runs = [(left, right) for left, right in column_runs if right - left >= width * 0.18]
    if len(column_runs) == 2:
        panels = []
        for left, right in column_runs:
            row_counts = foreground[:, left:right].sum(axis=1)
            row_threshold = max(3, int((right - left) * 0.005))
            row_runs = _find_runs(row_counts, row_threshold, max_gap=2)
            if not row_runs:
                raise ValueError("A jersey panel did not contain enough visible artwork.")
            top, bottom = row_runs[0][0], row_runs[-1][1]
            panels.append(
                (
                    max(0, left - 1),
                    max(0, top - 1),
                    min(width, right + 1),
                    min(height, bottom + 1),
                )
            )
        return panels

    foreground_y, foreground_x = np.where(foreground)
    if foreground_y.size:
        left = int(foreground_x.min())
        top = int(foreground_y.min())
        right = int(foreground_x.max()) + 1
        bottom = int(foreground_y.max()) + 1
        touches_edges = (
            (left <= 1)
            + (top <= 1)
            + (right >= width - 1)
            + (bottom >= height - 1)
        )
        foreground_area = foreground.sum()
        if touches_edges >= 2 and foreground_area >= width * height * 0.35:
            return [(0, 0, width, height)]

    raise ValueError(
        "Could not confidently find two side-by-side jersey panels or one full-panel artwork. "
        "Use a flat image with a clear blank gap between FRONT and BACK, or a full-frame panel."
    )


def _run_ocr(image_array):
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as error:
        raise RuntimeError("Install the auto-layout dependencies with: py -m pip install -r requirements.txt") from error
    engine = RapidOCR()
    result, _ = engine(image_array)
    return result or []


def _to_polygon(points, offset_x=0, offset_y=0):
    import numpy as np

    polygon = np.asarray(points, dtype=np.float32).reshape((-1, 2))
    polygon[:, 0] -= offset_x
    polygon[:, 1] -= offset_y
    return polygon


def _text_layer(panel_array, polygon, cv2, np):
    x0 = max(0, int(np.floor(polygon[:, 0].min())) - 2)
    y0 = max(0, int(np.floor(polygon[:, 1].min())) - 2)
    x1 = min(panel_array.shape[1], int(np.ceil(polygon[:, 0].max())) + 3)
    y1 = min(panel_array.shape[0], int(np.ceil(polygon[:, 1].max())) + 3)
    crop = panel_array[y0:y1, x0:x1].copy()
    local_polygon = np.round(polygon - np.array([x0, y0])).astype(np.int32)
    polygon_mask = np.zeros(crop.shape[:2], dtype=np.uint8)
    cv2.fillPoly(polygon_mask, [local_polygon], 255)

    alpha = 255 - crop.min(axis=2)
    alpha[alpha < 12] = 0
    alpha = cv2.bitwise_and(alpha.astype(np.uint8), polygon_mask)

    alpha_float = alpha.astype(np.float32)
    denominator = np.maximum(alpha_float[:, :, None], 1)
    foreground = (
        crop.astype(np.float32) * 255
        - (255 - alpha_float[:, :, None]) * 255
    ) / denominator
    foreground = np.clip(foreground, 0, 255).astype(np.uint8)
    rgba = np.dstack((foreground, alpha))
    return Image.fromarray(rgba, "RGBA"), (x0, y0, x1, y1), polygon_mask


def _extract_centered_mark(panel_array, text_polygons, cv2, np):
    if len(text_polygons) < 2:
        return None

    all_points = np.concatenate(text_polygons)
    text_left, text_top = all_points.min(axis=0)
    text_right, text_bottom = all_points.max(axis=0)
    text_width = max(1.0, text_right - text_left)
    text_height = max(1.0, text_bottom - text_top)
    center_x = (text_left + text_right) / 2
    panel_height, panel_width = panel_array.shape[:2]

    half_width = max(20, int(text_width * 0.32))
    left = max(0, int(center_x - half_width))
    right = min(panel_width, int(center_x + half_width))
    top = max(0, int(text_top - text_height * 1.6))
    bottom = min(panel_height, int(text_top + text_height * 0.12))
    if right <= left or bottom <= top:
        return None

    region = panel_array[top:bottom, left:right]
    red, green, blue = region[:, :, 0], region[:, :, 1], region[:, :, 2]
    candidate = ((green > red * 1.15) & (green > blue * 1.05) & (green < 240)).astype(np.uint8) * 255

    for polygon in text_polygons:
        local = np.round(polygon - np.array([left, top])).astype(np.int32)
        cv2.fillPoly(candidate, [local], 0)

    component_count, labels, stats, centers = cv2.connectedComponentsWithStats(candidate)
    eligible = []
    for index in range(1, component_count):
        x, y, width, height, area = stats[index]
        mark_center = left + centers[index][0]
        if width > text_width * 0.55 or height < text_height * 0.25 or height > text_height * 1.8:
            continue
        if abs(mark_center - center_x) > text_width * 0.10 or area < 20:
            continue
        eligible.append((area, index, x, y, width, height))
    if not eligible:
        return None

    _, index, x, y, width, height = max(eligible)
    x0, y0 = left + x, top + y
    x1, y1 = x0 + width, y0 + height
    mask = (labels[y:y + height, x:x + width] == index).astype(np.uint8) * 255
    crop = panel_array[y0:y1, x0:x1].copy()
    alpha = 255 - crop.min(axis=2)
    alpha[mask == 0] = 0
    alpha[alpha < 12] = 0
    rgba = np.dstack((crop, alpha.astype(np.uint8)))
    full_mask = np.zeros((panel_height, panel_width), dtype=np.uint8)
    full_mask[y0:y1, x0:x1] = mask
    return Image.fromarray(rgba, "RGBA"), (x0, y0, x1, y1), full_mask


def _inpaint_mask(image_array, mask, cv2, np, dilation_size=7):
    repair_mask = cv2.dilate(
        mask,
        np.ones((dilation_size, dilation_size), dtype=np.uint8),
        iterations=1,
    )
    if not np.any(repair_mask):
        return image_array
    return cv2.inpaint(image_array, repair_mask, 5, cv2.INPAINT_TELEA)


def _replace_with_local_background(image_array, mask, cv2, np):
    expanded = cv2.dilate(mask, np.ones((15, 15), dtype=np.uint8), iterations=1)
    ring = (expanded > 0) & (mask == 0)
    if not np.any(ring):
        return image_array
    ring_pixels = image_array[ring]
    neutral = (
        ring_pixels.min(axis=1) > 235
    ) & (
        ring_pixels.max(axis=1) - ring_pixels.min(axis=1) < 18
    )
    if np.any(neutral):
        ring_pixels = ring_pixels[neutral]
    background = np.median(ring_pixels, axis=0).astype(np.uint8)
    image_array[expanded > 0] = background
    return image_array


def _extract_color_regions(panel_array, excluded_mask, cv2, np, max_regions=24):
    height, width = panel_array.shape[:2]
    lab = cv2.cvtColor(panel_array, cv2.COLOR_RGB2LAB)
    pixels = lab.reshape((-1, 3)).astype(np.float32)
    border = np.concatenate((
        lab[0, :],
        lab[-1, :],
        lab[:, 0],
        lab[:, -1],
    ))
    border_color = np.median(border, axis=0)
    cluster_count = min(10, max(3, int(np.sqrt(len(pixels) / 10000))))
    criteria = (
        cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER,
        30,
        0.5,
    )
    _, labels, centers = cv2.kmeans(
        pixels,
        cluster_count,
        None,
        criteria,
        3,
        cv2.KMEANS_PP_CENTERS,
    )
    quantized = labels.reshape(height, width)
    regions = []
    panel_area = height * width
    minimum_pattern_area = max(20, int(panel_area * 0.0003))
    minimum_graphic_area = max(80, int(panel_area * 0.001))
    maximum_area = int(panel_area * 0.55)

    for cluster_index in range(cluster_count):
        if np.linalg.norm(centers[cluster_index] - border_color) < 8:
            continue
        cluster_mask = (quantized == cluster_index).astype(np.uint8) * 255
        cluster_mask[excluded_mask > 0] = 0
        cluster_mask = cv2.morphologyEx(
            cluster_mask,
            cv2.MORPH_CLOSE,
            np.ones((5, 5), dtype=np.uint8),
        )
        component_count, component_labels, stats, _ = cv2.connectedComponentsWithStats(
            cluster_mask
        )
        components = [
            (index, stats[index])
            for index in range(1, component_count)
            if minimum_pattern_area <= stats[index][4] <= maximum_area
        ]
        if len(components) >= 4:
            small_components = [
                item for item in components
                if item[1][4] < panel_area * 0.08
                and item[1][2] <= width * 0.20
                and item[1][3] <= height * 0.20
                and max(item[1][2], item[1][3]) / max(1, min(item[1][2], item[1][3])) <= 3
                and item[1][4] / max(1, item[1][2] * item[1][3]) >= 0.12
            ]
            pattern_area = sum(item[1][4] for item in small_components)
            if len(small_components) >= 4 and minimum_pattern_area <= pattern_area <= panel_area * 0.45:
                pattern_mask = np.zeros((height, width), dtype=np.uint8)
                for component_index, _ in small_components:
                    pattern_mask[component_labels == component_index] = 255
                rgb_color = np.median(
                    panel_array[pattern_mask > 0],
                    axis=0,
                )
                regions.append(
                    (
                        pattern_area,
                        pattern_mask,
                        tuple(int(value) for value in rgb_color),
                        "pattern",
                    )
                )
                continue

        for component_index, (_, _, _, _, area) in components:
            if area < minimum_graphic_area or area > maximum_area:
                continue
            mask = np.zeros((height, width), dtype=np.uint8)
            mask[component_labels == component_index] = 255
            rgb_color = np.median(panel_array[mask > 0], axis=0)
            component_width, component_height = stats[component_index][2:4]
            aspect_ratio = component_width / max(1, component_height)
            region_kind = "stripe" if aspect_ratio >= 3 or aspect_ratio <= 1 / 3 else "graphic"
            regions.append(
                (
                    area,
                    mask,
                    tuple(int(value) for value in rgb_color),
                    region_kind,
                )
            )

    regions.sort(key=lambda item: item[0], reverse=True)
    selected = []
    occupied = np.zeros((height, width), dtype=np.uint8)
    for area, mask, color, region_kind in regions:
        if cv2.countNonZero(cv2.bitwise_and(mask, occupied)):
            continue
        selected.append((mask, color, region_kind))
        occupied = cv2.bitwise_or(occupied, mask)
        if len(selected) >= max_regions:
            break
    return selected


def _region_layer(panel_array, mask, cv2, np):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    all_points = np.concatenate(contours)
    x0, y0, width, height = cv2.boundingRect(all_points)
    crop = panel_array[y0:y0 + height, x0:x0 + width].copy()
    alpha = mask[y0:y0 + height, x0:x0 + width]
    crop[alpha == 0] = 0
    if len(contours) == 1:
        contour = contours[0]
        perimeter = cv2.arcLength(contour, True)
        points = cv2.approxPolyDP(contour, max(0.35, perimeter * 0.0025), True)
    else:
        points = cv2.convexHull(all_points)
    vector_points = [[int(point[0][0]), int(point[0][1])] for point in points]
    return Image.fromarray(np.dstack((crop, alpha)), "RGBA"), (x0, y0, width, height), vector_points


def _trace_mask(mask, cv2):
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return []
    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    points = cv2.approxPolyDP(contour, max(0.25, perimeter * 0.002), True)
    return [[int(point[0][0]), int(point[0][1])] for point in points]


def auto_layout_flat_artwork(
    image_path,
    output_root,
    canvas_width,
    canvas_height,
    content_mode="all",
):
    if content_mode not in ("full_trace", "all", "graphics_only", "background_only"):
        raise ValueError(
            "Content mode must be 'full_trace', 'all', 'graphics_only', or 'background_only'."
        )

    try:
        import cv2
        import numpy as np
    except ImportError as error:
        raise RuntimeError("Install the auto-layout dependencies with: py -m pip install -r requirements.txt") from error

    if canvas_width <= 0 or canvas_height <= 0:
        raise ValueError("The project canvas must have positive dimensions.")
    source_path = Path(image_path)
    with Image.open(source_path) as source:
        source_image = source.convert("RGB")
    source_array = np.asarray(source_image)
    panel_bounds = _detect_panels(source_array)
    ocr_results = _run_ocr(source_array)

    output_root = Path(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    output_dir = output_root / (source_path.stem + "_layers_" + uuid.uuid4().hex[:8])
    output_dir.mkdir()
    assets = []
    panel_assets = {}
    warnings = [
        "Offline extraction separates OCR text, simple logo marks, and distinct "
        "connected color regions and repeated pattern groups. Remaining artwork "
        "stays in the panel layer."
    ]
    if source_image.width < canvas_width or source_image.height < canvas_height:
        warnings.append(
            "The source image is %d x %d px; the %d x %d px canvas will upscale it. "
            "Use higher-resolution artwork for production printing."
            % (source_image.width, source_image.height, canvas_width, canvas_height)
        )

    for panel_index, bounds in enumerate(panel_bounds):
        panel_name = "FRONT" if panel_index == 0 else "BACK"
        left, top, right, bottom = bounds
        panel_array = source_array[top:bottom, left:right].copy()
        panel_height, panel_width = panel_array.shape[:2]
        panel_image = Image.fromarray(panel_array)

        panel_ocr = []
        for result in ocr_results:
            points, text, score = result[:3]
            text = str(text).strip()
            score = float(score)
            if not text or score < 0.45:
                continue
            polygon = _to_polygon(points, left, top)
            center_x = float(polygon[:, 0].mean())
            if 0 <= center_x < panel_width and polygon[:, 1].max() >= 0 and polygon[:, 1].min() < panel_height:
                panel_ocr.append((polygon, text, score))

        text_polygons = [item[0] for item in panel_ocr]
        erase_regions = []
        text_layers = []
        for polygon, text, score in panel_ocr:
            layer, (x0, y0, x1, y1), polygon_mask = _text_layer(panel_array, polygon, cv2, np)
            full_mask = np.zeros((panel_height, panel_width), dtype=np.uint8)
            full_mask[y0:y1, x0:x1] = polygon_mask
            erase_regions.append(full_mask)
            text_layers.append(
                (
                    layer,
                    (x0, y0, x1, y1),
                    text,
                    score,
                    _trace_mask(full_mask, cv2),
                )
            )

        mark = _extract_centered_mark(panel_array, text_polygons, cv2, np)
        if mark:
            mark_layer, mark_bounds, mark_mask = mark
            erase_regions.append(mark_mask)
            mark_outline = _trace_mask(mark_mask, cv2)

        color_regions = []
        if content_mode != "background_only":
            excluded_mask = np.zeros((panel_height, panel_width), dtype=np.uint8)
            for erase_mask in erase_regions:
                excluded_mask = cv2.bitwise_or(excluded_mask, erase_mask)
            excluded_mask = cv2.dilate(
                excluded_mask,
                np.ones((11, 11), dtype=np.uint8),
                iterations=1,
            )
            color_regions = _extract_color_regions(
                panel_array,
                excluded_mask,
                cv2,
                np,
            )
        region_data = []
        for region_index, (region_mask, color, region_kind) in enumerate(color_regions, start=1):
            layer_info = _region_layer(panel_array, region_mask, cv2, np)
            if layer_info is None:
                continue
            layer, box, vector_points = layer_info
            region_data.append(
                (region_index, layer, box, vector_points, region_mask, color, region_kind)
            )

        cleaned_array = panel_array.copy()
        for erase_mask in erase_regions:
            cleaned_array = _replace_with_local_background(
                cleaned_array,
                erase_mask,
                cv2,
                np,
            )
        for _, _, _, _, region_mask, _, _ in region_data:
            cleaned_array = _inpaint_mask(cleaned_array, region_mask, cv2, np)
        panel_image = Image.fromarray(cleaned_array)

        panel_file = output_dir / (panel_name.lower() + "_artwork.png")
        panel_image.save(panel_file)
        scale = min(canvas_width / panel_width, canvas_height / panel_height) * 0.9
        placed_width, placed_height = panel_width * scale, panel_height * scale
        origin_x, origin_y = (canvas_width - placed_width) / 2, (canvas_height - placed_height) / 2
        panel_asset = Asset(
            name=panel_name + " - artwork and pattern",
            kind="image",
            object_type="panel",
            panel=panel_name,
            x=origin_x,
            y=origin_y,
            w=placed_width,
            h=placed_height,
            source=str(panel_file.resolve()),
        )

        if content_mode in ("full_trace", "all"):
            for layer_index, (layer, box, text, score, outline) in enumerate(text_layers, start=1):
                layer_file = output_dir / (panel_name.lower() + "_text_" + str(layer_index) + ".png")
                layer.save(layer_file)
                x0, y0, x1, y1 = box
                readable_name = " ".join(text.split())[:36]
                assets.append(Asset(
                    name=panel_name + " - text - " + readable_name,
                    kind="image",
                    object_type="text",
                    panel=panel_name,
                    x=origin_x + x0 * scale,
                    y=origin_y + y0 * scale,
                    w=(x1 - x0) * scale,
                    h=(y1 - y0) * scale,
                    source=str(layer_file.resolve()),
                    vector_points=[
                        [origin_x + point[0] * scale, origin_y + point[1] * scale]
                        for point in outline
                    ],
                ))
                if score < 0.75:
                    warnings.append(panel_name + " text OCR confidence is low for: " + readable_name)

        if mark and content_mode != "background_only":
            mark_file = output_dir / (panel_name.lower() + "_logo_mark.png")
            mark_layer.save(mark_file)
            x0, y0, x1, y1 = mark_bounds
            assets.append(Asset(
                name=panel_name + " - logo mark",
                kind="image",
                object_type="logo",
                panel=panel_name,
                x=origin_x + x0 * scale,
                y=origin_y + y0 * scale,
                w=(x1 - x0) * scale,
                h=(y1 - y0) * scale,
                source=str(mark_file.resolve()),
                vector_points=[
                    [origin_x + point[0] * scale, origin_y + point[1] * scale]
                    for point in mark_outline
                ],
            ))

        for region_index, layer, box, vector_points, _, color, region_kind in region_data:
            x0, y0, width, height = box
            region_file = output_dir / (
                panel_name.lower() + "_color_region_" + str(region_index) + ".png"
            )
            layer.save(region_file)
            assets.append(Asset(
                name="%s - %s region %02d - RGB %d,%d,%d" % (
                    panel_name,
                    region_kind,
                    region_index,
                    color[0],
                    color[1],
                    color[2],
                ),
                kind="image",
                object_type="graphic",
                panel=panel_name,
                x=origin_x + x0 * scale,
                y=origin_y + y0 * scale,
                w=width * scale,
                h=height * scale,
                source=str(region_file.resolve()),
                vector_points=[
                    [origin_x + point[0] * scale, origin_y + point[1] * scale]
                    for point in vector_points
                ],
            ))

        panel_assets[panel_name] = panel_asset

        if not panel_ocr:
            warnings.append(panel_name + " has no text detected; its artwork remains a single raster layer.")

        if panel_ocr:
            if content_mode == "graphics_only":
                warnings.append(
                    panel_name + " detected text/number is omitted from separate layers; "
                    "verify OCR cutouts and the cleaned background."
                )
            else:
                warnings.append(
                    panel_name + " text is separated as raster layers; verify OCR cutouts and the cleaned background."
                )
        if mark:
            warnings.append(panel_name + " logo-mark separation is heuristic; inspect its edges.")
        if region_data:
            warnings.append(
                panel_name + " color-region tracing created %d separate graphic layers; "
                "gradients, textures and antialiased edges remain approximate."
                % len(region_data)
            )
        if content_mode == "background_only":
            warnings.append(
                panel_name + " background-only mode omits text, numbers, detected logo marks, "
                "and separate color regions. Complex logos or patterns may need manual cleanup."
            )

    assets.insert(0, panel_assets["FRONT"])
    if "BACK" in panel_assets:
        assets.append(panel_assets["BACK"])

    if not any("text -" in asset.name for asset in assets):
        warnings.append("No text was separated. The original panel artwork is preserved as raster layers.")

    return AutoLayoutOutput(assets=assets, output_dir=output_dir, warnings=warnings)
