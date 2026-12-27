# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
#
# Copyright (C) 2026 mpelas

"""LibreOffice Markdown Bridge.

Opens Markdown files in LibreOffice Writer and exports Writer documents
back to Markdown, using Pandoc for the conversion in both directions.

Open:  Markdown -> Pandoc -> ODT (temp file) -> Writer
Save:  Writer -> ODT (temp file) -> Pandoc -> Markdown

Math equations become native, editable LibreOffice Math objects, and the
original LaTeX source is preserved for the round trip back to Markdown.
"""

import os
import subprocess
import tempfile
import shutil

import uno
import unohelper

from com.sun.star.frame import XDispatchProvider, XDispatch
from com.sun.star.beans import PropertyValue
from com.sun.star.util import XCloseListener

IMPLEMENTATION = "org.libreofficemd.MarkdownBridge"
SERVICE = "com.sun.star.frame.ProtocolHandler"
PROTOCOL = "vnd.libreofficemd:"
CONFIG = "/org.libreofficemd.Settings/Preferences"


def prop(name, value):
    p = PropertyValue()
    p.Name = name
    p.Value = value
    return p


_OPEN_DOCS = {}      # temp dir -> document, while the document is open
_CLOSE_LISTENERS = {}


def _forget_dir(directory):
    _OPEN_DOCS.pop(directory, None)
    _CLOSE_LISTENERS.pop(directory, None)
    shutil.rmtree(directory, ignore_errors=True)


def _cleanup_stale_dirs():
    # Remove temp dirs whose document is gone, plus dirs left behind by
    # previous sessions.  A dir is only removed once its document is
    # confirmed closed: LibreOffice locks the package file while the
    # document is open, so deleting early raises PermissionError and can
    # remove files out from under the open document.
    try:
        for directory, doc in list(_OPEN_DOCS.items()):
            if doc is None:
                continue
            try:
                doc.getURL()
            except Exception:
                _forget_dir(directory)
        for name in os.listdir(tempfile.gettempdir()):
            if not name.startswith("mdbridge-"):
                continue
            path = os.path.join(tempfile.gettempdir(), name)
            if path not in _OPEN_DOCS:
                shutil.rmtree(path, ignore_errors=True)
    except Exception:
        pass


class _TempDirCleaner(unohelper.Base, XCloseListener):
    # Best-effort immediate cleanup when the document closes; the liveness
    # check in _cleanup_stale_dirs is the guarantee.
    def __init__(self, directory):
        self.directory = directory

    def queryClosing(self, event):
        return True

    def notifyClosing(self, event):
        _forget_dir(self.directory)

    def disposing(self, event):
        _forget_dir(self.directory)


class MarkdownBridge(unohelper.Base, XDispatchProvider, XDispatch):
    def __init__(self, ctx):
        self.ctx = ctx
        self.desktop = ctx.ServiceManager.createInstanceWithContext(
            "com.sun.star.frame.Desktop", ctx
        )

    def queryDispatch(self, url, target, flags):
        if url.Protocol == PROTOCOL:
            return self
        return None

    def queryDispatches(self, requests):
        return tuple(
            self.queryDispatch(r.FeatureURL, r.FrameName, r.SearchFlags)
            for r in requests
        )

    def addStatusListener(self, listener, url):
        pass

    def removeStatusListener(self, listener, url):
        pass

    def _service(self, name):
        return self.ctx.ServiceManager.createInstanceWithContext(name, self.ctx)

    def _message(self, text, title="LibreOffice Markdown"):
        # Best-effort dialog: a failure here must never propagate into
        # dispatch(), where an escaping exception can destabilize
        # LibreOffice.  createMessageBox takes 5 arguments:
        # (window, type, buttons, title, text).
        try:
            frame = self.desktop.getCurrentFrame()
            window = frame.getContainerWindow() if frame else None
            toolkit = self._service("com.sun.star.awt.Toolkit")
            box = toolkit.createMessageBox(window, "infobox", 1, title, text)
            box.execute()
        except Exception:
            pass

    def _pick(self, save=False, executable=False):
        picker = self._service("com.sun.star.ui.dialogs.FilePicker")
        template = (
            "FILESAVE_SIMPLE" if save else "FILEOPEN_SIMPLE"
        )
        if executable:
            template = "FILEOPEN_SIMPLE"
        value = uno.getConstantByName(
            "com.sun.star.ui.dialogs.TemplateDescription." + template
        )
        picker.initialize((value,))
        if not executable:
            picker.appendFilter("Markdown (*.md)", "*.md")
            picker.setCurrentFilter("Markdown (*.md)")
        if picker.execute() != 1:
            return None
        return uno.fileUrlToSystemPath(picker.getFiles()[0])

    def _settings(self, update=False):
        provider = self._service(
            "com.sun.star.configuration.ConfigurationProvider"
        )
        service = (
            "com.sun.star.configuration.ConfigurationUpdateAccess"
            if update else
            "com.sun.star.configuration.ConfigurationAccess"
        )
        return provider.createInstanceWithArguments(
            service, (prop("nodepath", CONFIG),)
        )

    def _pandoc(self):
        settings = self._settings()
        path = settings.PandocPath
        if path and os.path.isfile(path):
            return path

        path = shutil.which("pandoc")
        if path:
            return path

        self._message(
            "Select the Pandoc executable (pandoc.exe on Windows)."
        )
        path = self._pick(executable=True)
        if not path:
            return None

        if not os.path.isfile(path):
            raise ValueError("Pandoc executable does not exist.")

        result = subprocess.run(
            [path, "--version"],
            capture_output=True, text=True, timeout=15
        )
        if result.returncode != 0 or not result.stdout.startswith("pandoc "):
            raise ValueError("Selected file is not a working Pandoc executable.")

        settings = self._settings(update=True)
        settings.PandocPath = path
        settings.commitChanges()
        return path

    def _convert(self, pandoc, source, destination, source_format=None):
        command = [pandoc, "--standalone", "--from",
                   source_format or "odt", "--to",
                   "odt" if source_format else "markdown",
                   "--output", destination, source]
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=120,
            # Resolve relative resources (e.g. images) against the source
            # file's directory, not LibreOffice's working directory.
            cwd=os.path.dirname(os.path.abspath(source))
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Pandoc failed.")
        return self._warnings(result.stderr)

    @staticmethod
    def _warnings(stderr):
        # Pandoc writes only warnings to stderr; keep multi-line context.
        if "[WARNING]" not in stderr:
            return ""
        return stderr.strip()

    def _show_warnings(self, warnings):
        if not warnings:
            return
        if len(warnings) > 1800:
            warnings = warnings[:1800] + "\n... (truncated)"
        self._message(warnings, "Pandoc warnings")

    def _open(self, pandoc):
        source = self._pick()
        if not source:
            return

        _cleanup_stale_dirs()
        directory = tempfile.mkdtemp(prefix="mdbridge-")
        _OPEN_DOCS[directory] = None
        document = None
        try:
            odt = os.path.join(directory, "document.odt")
            warnings = self._convert(pandoc, source, odt, "markdown")
            document = self.desktop.loadComponentFromURL(
                uno.systemPathToFileUrl(odt),
                "_blank", 0,
                (prop("Hidden", False),)
            )
            if document is None:
                raise RuntimeError("LibreOffice could not open converted ODT.")
            # Keep the temp dir alive while the document is open: LibreOffice
            # locks the package file, so deleting it early raises
            # PermissionError and can remove files out from under the
            # open document.
            _OPEN_DOCS[directory] = document
            document.setModified(True)
        except Exception:
            if document is None:
                _forget_dir(directory)
            raise

        try:
            listener = _TempDirCleaner(directory)
            _CLOSE_LISTENERS[directory] = listener
            document.addCloseListener(listener)
        except Exception:
            # Keep the directory alive regardless; it is cleaned up by
            # _cleanup_stale_dirs once the document is gone.
            pass

        self._show_warnings(warnings)

    def _save(self, pandoc):
        document = self.desktop.getCurrentComponent()
        if not document or not document.supportsService(
            "com.sun.star.text.TextDocument"
        ):
            raise ValueError("Open a Writer document first.")

        destination = self._pick(save=True)
        if not destination:
            return
        if not destination.lower().endswith(".md"):
            destination += ".md"

        with tempfile.TemporaryDirectory() as directory:
            odt = os.path.join(directory, "document.odt")
            output = os.path.join(directory, "document.md")

            document.storeToURL(
                uno.systemPathToFileUrl(odt),
                (prop("FilterName", "writer8"), prop("Overwrite", True))
            )
            warnings = self._convert(pandoc, odt, output)

            if os.path.exists(destination):
                raise FileExistsError(
                    "Destination exists. Choose another filename to avoid "
                    "overwriting existing Markdown."
                )

            shutil.copyfile(output, destination)

        if warnings:
            self._show_warnings(
                "Markdown exported, with warnings:\n\n" + warnings)
        else:
            self._message("Markdown exported successfully.")

    def dispatch(self, url, arguments):
        try:
            pandoc = self._pandoc()
            if not pandoc:
                return
            if url.Path == "open":
                self._open(pandoc)
            elif url.Path == "save":
                self._save(pandoc)
        except Exception as error:
            self._message(str(error), "Markdown error")


g_ImplementationHelper = unohelper.ImplementationHelper()
g_ImplementationHelper.addImplementation(
    MarkdownBridge, IMPLEMENTATION, (SERVICE,)
)
