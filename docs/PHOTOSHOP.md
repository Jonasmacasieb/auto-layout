# Photoshop integration and limitations

The Windows bridge uses `pywin32` and Adobe Photoshop's ExtendScript engine. It opens an optional PSD template, creates/reuses `PANEL_FRONT`, `PANEL_BACK` and `SLEEVES` groups, places image assets as individual layers, creates editable text layers and saves a layered PSD.

The bridge requires the desktop Adobe Photoshop application on Windows and the `pywin32` package. If Photoshop reports that its version is unavailable, open Photoshop first, confirm the desktop app is licensed, and run `py -m pip install --force-reinstall pywin32`. Photoshop Web/browser versions cannot be controlled through this integration.

IMPORTANT: The current exporter does not inspect or automatically clip to existing panel masks. It does not seam-warp artwork or guarantee template/document dimension matching. Always test on a copy of your PSD and verify masks, placement, font substitutions, layer order, bleed and color profile in Photoshop before production.
