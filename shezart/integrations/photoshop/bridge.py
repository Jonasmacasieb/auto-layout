
import sys,tempfile
from pathlib import Path
from .jsx_builder import build_jsx

def _photoshop_connection_error(error):
    detail=str(error).strip()
    return RuntimeError(
        "Adobe Photoshop is unavailable for Windows automation. "
        "Install or launch the desktop Adobe Photoshop app, confirm that it is licensed, "
        "and retry. Photoshop Web/browser versions do not provide this COM integration. "
        "If Photoshop is already installed, repair or reinstall it and then run "
        "py -m pip install --force-reinstall pywin32. "
        "Original Photoshop automation error: "+detail
    )

def _run_jsx(script):
    if not sys.platform.startswith("win"): raise RuntimeError("Photoshop automation requires Windows.")
    try:
        import win32com.client
        import pywintypes
    except ImportError as e: raise RuntimeError("Install Photoshop bridge: py -m pip install pywin32") from e
    script_path=Path(tempfile.gettempdir())/"shezart_action.jsx"
    script_path.write_text(script,encoding="utf-8")
    try:
        ps=win32com.client.Dispatch("Photoshop.Application")
    except pywintypes.com_error as e:
        raise _photoshop_connection_error(e) from e
    try:
        ps.DoJavaScriptFile(str(script_path))
    except pywintypes.com_error as e:
        raise RuntimeError(
            "Photoshop opened but rejected the automation script. "
            "Confirm that a Photoshop document is open and that the active document is not protected. "
            "Original Photoshop automation error: "+str(e).strip()
        ) from e

def export_to_photoshop(project,output):
    _run_jsx(build_jsx(project,output))

