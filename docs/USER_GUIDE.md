# User guide

## Start a project

1. Extract the ZIP.
2. Install Python 3.10+ for Windows and enable **Add Python to PATH**.
3. Install dependencies with `py -m pip install -r requirements.txt`, then run `py app.py`.
4. Click **NEW PROJECT**. Enter the width, height, and resolution in inches, inches, and DPI. The default is `20, 20, 150`, which makes a 3000 x 3000 pixel canvas.
5. To continue a saved project instead, click **OPEN PROJECT** and select its `.shezart.json` file.

## Generate jersey layers

6. Click **+ IMPORT REFERENCE GUIDE** and choose a flat design image with the FRONT and BACK artwork side by side. This image is only used as input for detection, not as a design layer.
7. Under **LAYER CONTENT**, **Full layer trace (all objects/patterns)** keeps every detectable text, number, logo, graphic, stripe and connected color/pattern region as a separate layer. The app removes extracted objects from the base artwork where possible; review results because local OCR and AI can miss details or classify a wordmark as a logo. A single full-frame panel is supported; a two-panel reference must still use a clear gap between FRONT and BACK.
8. Click **AUTO LAYOUT REFERENCE**. Choose **No** for fully local processing, or **Yes** for Google Gemini online analysis. Choose **Cancel** to stop.
   - **No (offline):** OpenCV and local OCR process the image; no API request is made. **Full layer trace** separates detected text, simple logo marks, distinct color regions, stripes, and repeated pattern groups into individual raster layers with approximate vector outlines. It uses perceptual LAB color clustering, keeps compact repeated components together when they form a pattern, and uses image-aware inpainting to clean extracted objects from the base artwork. Gradients, textures, antialiasing and overlapping artwork may remain approximate or merged into the base panel layer. The reference remains visible in the workspace on FRONT, BACK, and SLEEVES; Photoshop is not opened automatically.
   - **Yes (online):** the reference image is sent to Google Gemini. You need internet access and a Google AI Studio API key; the app asks for it if neither `GEMINI_API_KEY` nor `GOOGLE_API_KEY` is set. The key is not saved by the app. **Full layer trace** asks Gemini to identify and separate every visible object and distinct graphic; graphics-only and background-only modes apply the same content filtering. API use may incur charges. If Gemini analysis fails, the app automatically tries local offline layout and reports the API error in the status bar; if both methods fail, it shows both errors.
9. Choose a folder for generated files and wait for processing to finish. Review the layers and PSD for missed details, merged objects, or unwanted background.

## Position and manage layers

10. Click **FRONT**, **BACK**, or **SLEEVES** to view a panel. Select an object in **LAYER ASSETS** on the right, or click and drag it on the canvas.
11. Adjust **X**, **Y**, **WIDTH**, **HEIGHT**, **ROTATION**, and **PANEL** on the right, then click **APPLY PLACEMENT**. Position and size values are pixels; rotation is in degrees.
12. Select a layer and click **DELETE SELECTED LAYER** to remove it.
13. Click **SAVE PROJECT** to save your work as a `.shezart.json` file. Use **OPEN PROJECT** later to reopen it.

## Export

14. Click **EXPORT ACTIVE PANEL PNG** to save a preview of the currently selected panel.
15. Click **CREATE LAYERED PSD IN PHOTOSHOP** when you are ready to export. Photoshop creates a document, panel groups, and one editable layer per traced asset. Optionally click **SET PSD TEMPLATE** before export to use a Photoshop PSD as its template. If no template is selected, the app creates a transparent document at the project canvas size.

The PSD contains the visible assets listed in **LAYER ASSETS**, arranged in `PANEL_FRONT`, `PANEL_BACK`, and `SLEEVES` groups. AI vector traces are saved as editable paths in Photoshop's Paths panel; they are polygon approximations, not production-ready Bézier/vector artwork. Offline extraction separates detected text, simple logo marks, distinct connected color regions, and repeated pattern groups; gradients, textures and overlapping artwork can remain merged or approximate. The canvas grid and reference guide are preview aids and are not exported.

The **WORKFLOW** buttons on the left show brief tips for each stage. Photoshop export requires Photoshop and the Windows COM bridge.
