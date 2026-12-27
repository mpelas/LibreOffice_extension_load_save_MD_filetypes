# LibreOffice Markdown Bridge

Open Markdown files in **LibreOffice Writer**, edit them with the full
 Writer toolset, and export back to Markdown — with **mathematical
equations rendered as native, editable LibreOffice Math objects** and
their original LaTeX source preserved for the round trip.

Conversion in both directions is powered by [Pandoc](https://pandoc.org).

```
Open:   file.md ──Pandoc──> temporary ODT ──> Writer document
Export: Writer document ──> temporary ODT ──Pandoc──> file.md
```

## Features

- Opens `.md` files in Writer with headings, lists, tables, bold/italic,
  links and images intact.
- **Math support:** `$...$` and `$$...$$` equations become embedded,
  double-click-editable LibreOffice Math objects. The original LaTeX is
  kept inside each formula object, so exporting back to Markdown
  restores your equations as LaTeX.
- Relative image paths (`images/pic.png`) are resolved against the
  Markdown file's own folder.
- Pandoc warnings (unconvertible equations, missing images, ...) are
  shown in a dialog instead of failing silently.
- Safe temporary-file handling: the converted ODT lives in a temp folder
  that is kept while the document is open and cleaned up automatically
  afterwards.

## Requirements

- **LibreOffice** 7.6 or later (developed and tested on LibreOffice
  26.8 / Windows; the extension uses the Python-UNO bridge bundled with
  LibreOffice, so **no separate Python installation is needed**).
- **Pandoc** installed separately — the extension shells out to the
  `pandoc` executable. Install it from
  <https://pandoc.org/installing.html>, e.g. on Windows:

  ```powershell
  winget install JohnMacFarlane.Pandoc
  ```

## Installation

1. Download `LibreOfficeMarkdownBridge-1.0.0.oxt` (from this repository
   or the Releases page).
2. In LibreOffice: **Tools → Extension Manager → Add...**, select the
   `.oxt` file, then restart LibreOffice.
3. A **Markdown** menu appears in the menu bar.

### Pandoc setup

On first use the extension looks for `pandoc` on your `PATH`. If it is
not found, a dialog asks you to pick the Pandoc executable once; the
path is then remembered in the extension's settings
(`org.libreofficemd.Settings/Preferences`, key `PandocPath`).

## Usage

- **Open:** **Markdown → Open Markdown...**, pick a `.md` file. It
  opens as a normal Writer document.
- **Edit** freely in Writer — including double-clicking equations to
  edit them in LibreOffice Math.
- **Export:** **Markdown → Export Markdown...**, choose a destination
  `.md` file. Existing files are never overwritten — pick a new name.

> **Note:** `.md` files are *not* associated with double-clicking.
> Double-clicking a `.md` file opens it as plain text. Always open
> Markdown through the **Markdown** menu — the extension registers a
> menu command, not a file-type association.

## Known limitations

- Inline math `$...$` may come back as display math `$$...$$` after an
  open/export round trip (a Pandoc ODT-reader limitation); the LaTeX
  content itself is preserved.
- TeX constructs Pandoc cannot convert (unknown macros, unsupported
  packages) fall back to raw text and are reported in the warnings
  dialog.
- Headings may gain a small anchor artifact (e.g. `[]{#anchor}`) after
  a round trip.
- Export focuses on text, structure and math; images embedded in Writer
  are not written out as separate files on export.
- The temporary ODT folder is intentionally kept while the document is
  open (LibreOffice locks the file) and is removed automatically when
  the document closes or on the next open.

## Development

The extension source lives in [`extension/`](extension/). To rebuild the
installable package:

```powershell
python build.py
```

This zips `extension/` into `LibreOfficeMarkdownBridge-1.0.0.oxt`.
Loading the extension for testing requires LibreOffice to be restarted
after each reinstall (`unopkg remove org.libreofficemd.bridge` followed
by `unopkg add <file.oxt>` works while LibreOffice is closed).

## License

[Mozilla Public License 2.0](LICENSE) — Copyright (C) 2026 mpelas.

Built with [Pandoc](https://pandoc.org) and the LibreOffice
[Python-UNO](https://api.libreoffice.org/docs/idl/ref/namespacecom_1_1sun_1_1star.html)
bridge.
