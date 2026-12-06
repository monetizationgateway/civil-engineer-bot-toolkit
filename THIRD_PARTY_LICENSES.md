# Third-party software and data

This toolkit's own code is MIT (see `LICENSE`). It *uses* the packages below; none is bundled in the repository. Licence names come from each
package's published metadata (checked 7 Dec 2026) - confirm against the versions you install.

| Package | Used for | Licence | Note |
|---|---|---|---|
| ezdxf | DXF writing/reading | MIT | |
| shapely | geometry (walls, openings, hidden-line) | BSD-3-Clause | |
| matplotlib | PNG / PDF rendering, 3D preview | Matplotlib (PSF-style) | |
| trimesh, mapbox-earcut | 3D massing, GLB | MIT, ISC | the `triangle` engine is NOT used (non-free) |
| IfcOpenShell | IFC4 writing/reading | LGPL-3.0-or-later | used as an unmodified library from pip |
| **pypdfium2** | PDF rasterisation: page-region crops, OCR page renders (`drawing_set.py`, `drawing_ocr.py`) | **Apache-2.0 / BSD-3-Clause** (plus PDFium's own notices) | permissive; no AGPL |
| **pdfplumber** | PDF text, words, tables (`drawing_set.py`) and vector paths (`drawing_ocr.py`) | **MIT** | |
| **pdfminer.six** | text and layout extraction used by pdfplumber | **MIT** | listed because pdfplumber depends on it |
| numpy, scipy, pandas, pillow, pyproj, openpyxl, lxml, PyYAML, geopandas, fiona | numerics, files | BSD / MIT / MIT-CMU | |
| pytesseract + Tesseract OCR | OCR fallback | Apache-2.0 | Tesseract is installed separately (`apt install tesseract-ocr`) |
| opencv-python-headless | image clean-up for OCR | Apache-2.0 | |
| simplekml | KML export (interop) | LGPL-3.0-or-later | optional |
| PyNiteFEA | frame re-analysis in tests | MIT | optional |
| **xerparser** | verifies the Primavera XER writer in tests only | **GPL-3.0-only** | optional; tests only; do not ship it inside a proprietary product |
| **LibreDWG** | DXF -> DWG conversion | **GPL-3.0** | built from the official GNU tarball by `install.sh --libredwg` and run as a **separate external program** (`dxf2dwg`); never linked or copied into this repo |

## Data and standards
- ASTM A615 bar unit weights, AISC shape properties, NDS design values, ASCE 7 formulas and IRC/IBC provisions are public engineering facts quoted or recomputed in
  code comments; the standards themselves are copyrighted by their publishers and are **not** included. Rows flagged `verify` were not re-read against a licensed copy.
- Regional folder: Indian Standard (IS) clauses are cited by number only; digitised chart values are approximations (see `regional/README`).
- Sasse, L. (1998) *DEWATS*, BORDA: formulas are re-implemented; the PDF is not redistributed.
- Test drawings are synthetic (built by `tests/make_synthetic_set.py`); no third-party drawings are included.
