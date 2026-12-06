"""Builds a small SYNTHETIC US drawing set PDF (fictional 'Sample Residence'), with a sheet index, title blocks, scales and schedules.
No real project data. Used by tests/test_drawing_set.py and tests/test_takeoff.py.

The PDF is written with a tiny Type-1/Helvetica writer (no third-party PDF library) so the fixtures can be built without a third-party PDF library.
"""
W, H = 36 * 72, 24 * 72      # ARCH D landscape


def _esc(s):
    return str(s).replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')


class _Pdf:
    """Minimal PDF writer: Helvetica text, stroked lines and rectangles. Coordinates use a top-left origin (y downward), the same convention as the drawing-set reader."""
    def __init__(self, w, h):
        self.W, self.H = w, h
        self.pages = []

    def new_page(self):
        self.pages.append([])
        return self

    def text(self, x, y, s, size=11):
        self.pages[-1].append(f"BT /F1 {size:g} Tf {x:.2f} {self.H - y:.2f} Td ({_esc(s)}) Tj ET")

    def line(self, x0, y0, x1, y1, width=0.8):
        self.pages[-1].append(f"{width:g} w {x0:.2f} {self.H - y0:.2f} m {x1:.2f} {self.H - y1:.2f} l S")

    def rect(self, x0, y0, x1, y1, width=1.5):
        self.pages[-1].append(f"{width:g} w {x0:.2f} {self.H - y1:.2f} {x1 - x0:.2f} {y1 - y0:.2f} re S")

    def save(self, path):
        n = len(self.pages)
        objects = {
            1: b"<< /Type /Catalog /Pages 2 0 R >>",
            3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        }
        kids = []
        obj_n = 3
        for cmds in self.pages:
            stream = "\n".join(cmds).encode("latin-1")
            obj_n += 1
            cid = obj_n
            objects[cid] = f"<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream"
            obj_n += 1
            pid = obj_n
            kids.append(f"{pid} 0 R")
            objects[pid] = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.W:g} {self.H:g}] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {cid} 0 R >>"
            ).encode("latin-1")
        objects[2] = (
            f"<< /Type /Pages /Count {n} /Kids [{' '.join(kids)}] /MediaBox [0 0 {self.W:g} {self.H:g}] >>"
        ).encode("latin-1")
        out = bytearray(b"%PDF-1.4\n")
        offs = {0: 0}
        for i in range(1, max(objects) + 1):
            offs[i] = len(out)
            out += f"{i} 0 obj\n".encode("latin-1") + objects[i] + b"\nendobj\n"
        xref = len(out)
        nobj = max(objects) + 1
        out += f"xref\n0 {nobj}\n".encode("latin-1")
        out += b"0000000000 65535 f \n"
        for i in range(1, nobj):
            out += f"{offs[i]:010d} 00000 n \n".encode("latin-1")
        out += f"trailer << /Size {nobj} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1")
        open(path, "wb").write(out)
        return path


def table(doc, x, y, headers, rows, colw=90, rowh=26, size=11):
    n = len(headers)
    for r in range(len(rows) + 2):
        doc.line(x, y + r * rowh, x + n * colw, y + r * rowh, width=0.8)
    for c in range(n + 1):
        doc.line(x + c * colw, y, x + c * colw, y + (len(rows) + 1) * rowh, width=0.8)
    for c, h in enumerate(headers):
        doc.text(x + c * colw + 5, y + rowh - 8, h, size=size)
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            doc.text(x + c * colw + 5, y + (r + 2) * rowh - 8, str(v), size=size)


def titleblock(doc, sheet, title, scale):
    x0, y0 = W - 560, H - 190
    doc.rect(x0, y0, W - 20, H - 20, width=1.5)
    doc.text(x0 + 20, y0 + 50, "SAMPLE RESIDENCE (SYNTHETIC TEST SET)", size=14)
    doc.text(x0 + 20, y0 + 100, title, size=20)
    doc.text(x0 + 20, y0 + 135, f"SCALE: {scale}", size=13)
    doc.text(x0 + 400, y0 + 150, sheet, size=36)


def build(path):
    doc = _Pdf(W, H)
    doc.new_page()
    doc.text(100, 100, "COVER SHEET - SHEET INDEX", size=28)
    idx = [("G0.1", "COVER SHEET"), ("A1.1", "FIRST FLOOR PLAN"), ("A2.1", "EXTERIOR ELEVATIONS"),
           ("S1.1", "FOUNDATION PLAN"), ("A9.9", "MISSING SHEET")]
    table(doc, 100, 160, ["SHEET", "TITLE"], idx, colw=260)
    titleblock(doc, "G0.1", "COVER SHEET", "NTS")

    doc.new_page()
    titleblock(doc, "A1.1", "FIRST FLOOR PLAN", '1/4" = 1\'-0"')
    doc.rect(200, 200, 200 + 40 * 18, 200 + 30 * 18, width=2)          # a 40 ft x 30 ft box at 1/4" = 1' (18 pt per ft)
    table(doc, 1400, 200, ["MARK", "WIDTH", "HEIGHT", "TYPE", "QTY"],
          [("D1", "3'-0\"", "6'-8\"", "EXT. SOLID", 1),
           ("D2", "2'-8\"", "6'-8\"", "INT. HOLLOW", 5),
           ("D3", "2'-6\"", "6'-8\"", "BATH", 2)], colw=95)
    doc.text(1400, 180, "DOOR SCHEDULE", size=14)

    doc.new_page()
    titleblock(doc, "A2.1", "EXTERIOR ELEVATIONS", '1/8" = 1\'-0"')
    doc.text(200, 180, "WINDOW SCHEDULE", size=14)
    table(doc, 200, 200, ["MARK", "WIDTH", "HEIGHT", "SILL", "QTY"],
          [("W1", "3'-0\"", "4'-0\"", "3'-0\"", 6),
           ("W2", "2'-0\"", "2'-0\"", "5'-0\"", 2)], colw=95)

    doc.new_page()
    titleblock(doc, "S1.1", "FOUNDATION PLAN", '3/16" = 1\'-0"')
    doc.save(path)
    return path


if __name__ == "__main__":
    import sys
    print(build(sys.argv[1] if len(sys.argv) > 1 else "synthetic_set.pdf"))
