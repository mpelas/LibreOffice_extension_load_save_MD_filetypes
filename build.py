"""Build the installable .oxt package from the extension/ directory.

Usage:  python build.py
Output: LibreOfficeMarkdownBridge-1.0.0.oxt (repository root)
"""
import os
import zipfile

BASE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE, "extension")
DST = os.path.join(BASE, "LibreOfficeMarkdownBridge-1.0.0.oxt")

FILES = [
    "Addons.xcu",
    "description.xml",
    "markdown_bridge.py",
    "ProtocolHandler.xcu",
    "Settings.xcs",
    "Settings.xcu",
    os.path.join("META-INF", "manifest.xml"),
]

with zipfile.ZipFile(DST, "w", zipfile.ZIP_DEFLATED) as out:
    for rel in FILES:
        full = os.path.join(SRC, rel)
        if not os.path.isfile(full):
            raise SystemExit("missing file: %s" % full)
        out.write(full, rel.replace(os.sep, "/"))

with zipfile.ZipFile(DST) as check:
    bad = check.testzip()
    if bad is not None:
        raise SystemExit("zip integrity failure: %s" % bad)

print("built %s (%d bytes)" % (DST, os.path.getsize(DST)))
