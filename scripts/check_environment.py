import sys
print("Python:",sys.version)
try:
 import PIL;print("Pillow:",PIL.__version__)
except Exception as e:print("Pillow missing:",e)
try:
 import win32com.client;print("pywin32: available")
except Exception:print("pywin32: optional / unavailable")
