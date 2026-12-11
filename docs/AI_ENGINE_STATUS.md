# AI engine status

Auto-layout offers two modes:

- **Offline** keeps the reference on the computer and makes no API requests. OpenCV detects two flat panels or one full-frame panel; local OCR extracts detected text, and heuristics separate simple logo marks, distinct color regions, and repeated pattern groups. The reference remains visible in the workspace on FRONT, BACK, and SLEEVES. Photoshop opens only when the user clicks **CREATE LAYERED PSD IN PHOTOSHOP**.
- **Gemini online** is optional and requires an internet connection and a Google AI Studio API key. The app asks before sending the reference image to Gemini. The key can be entered in a masked prompt or supplied through `GEMINI_API_KEY` (or `GOOGLE_API_KEY`); it is not saved by the app. Separate design-guidance and layer-separation prompts guide the panel and component polygons.
- If Gemini analysis fails, the app automatically tries the local offline layout and reports the API error in the status bar without showing an API-error dialog. If offline layout also fails, the app reports both errors.

Both modes produce raster assets for placement. Gemini mode also creates editable Photoshop paths from the approximate polygons; these are not detailed pixel-perfect or production-ready vector traces. Background cleanup is approximate, and patterns remain flattened into panel artwork unless identified as separate components. Inspect every layer and path before production. Low-resolution input is enlarged without restoring detail. Neither mode guarantees production-grade segmentation, font matching, logo detection, or seam-aware mapping. Offline PSD creation requires Photoshop and its Windows automation bridge to be installed.

For production, prefer the original layered PSD/AI/SVG or high-resolution separate assets. Gemini API availability, quotas, and pricing depend on the user's account and can change.
