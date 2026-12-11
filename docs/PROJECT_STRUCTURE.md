# Project structure

- `app.py` — desktop app entry point.
- `shezart/models/project.py` — asset and project data models, JSON persistence.
- `shezart/core/renderer.py` — panel composition and PNG export.
- `shezart/ui/main_window.py` — three-column desktop interface and editor interactions.
- `shezart/services/asset_service.py` — image format validation and metadata.
- `shezart/integrations/photoshop/bridge.py` — Windows Photoshop COM bridge.
- `shezart/integrations/photoshop/jsx_builder.py` — generates Photoshop ExtendScript.
- `assets/templates/` — sample jersey template artwork.
- `config/` — app defaults.
- `docs/` — guides and feature status.
- `tests/` — basic automated tests.
- `examples/` — sample project.
