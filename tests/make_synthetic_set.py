"""Builds a small SYNTHETIC US drawing set PDF (fictional 'Sample Residence'), with a sheet index, title blocks, scales and schedules.
No real project data. Used by tests/test_drawing_set.py and tests/test_takeoff.py."""
import pymupdf

W, H = 36 * 72, 24 * 72      # ARCH D landscape

def table(page, x, y, headers, rows, colw=90, rowh=26, size=11):
    n = len(headers)
    for r in range(len(rows) + 2): page.draw_line((x, y + r * rowh), (x + n * colw, y + r * rowh), width=0.8)
    for c in range(n + 1): page.draw_line((x + c * colw, y), (x + c * colw, y + (len(rows) + 1) * rowh), width=0.8)
    for c, h in enumerate(headers): page.insert_text((x + c * colw + 5, y + rowh - 8), h, fontsize=size, fontname='helv')
    for r, row in enumerate(rows):
        for c, v in enumerate(row): page.insert_text((x + c * colw + 5, y + (r + 2) * rowh - 8), str(v), fontsize=size, fontname='helv')

def titleblock(page, sheet, title, scale):
    x0, y0 = W - 560, H - 190
    page.draw_rect((x0, y0, W - 20, H - 20), width=1.5)
    page.insert_text((x0 + 20, y0 + 50), 'SAMPLE RESIDENCE (SYNTHETIC TEST SET)', fontsize=14, fontname='helv')
    page.insert_text((x0 + 20, y0 + 100), title, fontsize=20, fontname='helv')
    page.insert_text((x0 + 20, y0 + 135), f'SCALE: {scale}', fontsize=13, fontname='helv')
    page.insert_text((x0 + 400, y0 + 150), sheet, fontsize=36, fontname='helv')

def build(path):
    doc = pymupdf.open()
    p = doc.new_page(width=W, height=H); p.insert_text((100, 100), 'COVER SHEET - SHEET INDEX', fontsize=28)
    idx = [('G0.1', 'COVER SHEET'), ('A1.1', 'FIRST FLOOR PLAN'), ('A2.1', 'EXTERIOR ELEVATIONS'), ('S1.1', 'FOUNDATION PLAN'), ('A9.9', 'MISSING SHEET')]
    table(p, 100, 160, ['SHEET', 'TITLE'], idx, colw=260); titleblock(p, 'G0.1', 'COVER SHEET', 'NTS')
    p = doc.new_page(width=W, height=H); titleblock(p, 'A1.1', 'FIRST FLOOR PLAN', '1/4" = 1\'-0"')
    p.draw_rect((200, 200, 200 + 40 * 18, 200 + 30 * 18), width=2)              # a 40 ft x 30 ft box at 1/4" = 1' (18 pt per ft)
    table(p, 1400, 200, ['MARK', 'WIDTH', 'HEIGHT', 'TYPE', 'QTY'], [('D1', "3'-0\"", "6'-8\"", 'EXT. SOLID', 1), ('D2', "2'-8\"", "6'-8\"", 'INT. HOLLOW', 5), ('D3', "2'-6\"", "6'-8\"", 'BATH', 2)], colw=95)
    p.insert_text((1400, 180), 'DOOR SCHEDULE', fontsize=14)
    p = doc.new_page(width=W, height=H); titleblock(p, 'A2.1', 'EXTERIOR ELEVATIONS', '1/8" = 1\'-0"')
    p.insert_text((200, 180), 'WINDOW SCHEDULE', fontsize=14)
    table(p, 200, 200, ['MARK', 'WIDTH', 'HEIGHT', 'SILL', 'QTY'], [('W1', "3'-0\"", "4'-0\"", "3'-0\"", 6), ('W2', "2'-0\"", "2'-0\"", "5'-0\"", 2)], colw=95)
    p = doc.new_page(width=W, height=H); titleblock(p, 'S1.1', 'FOUNDATION PLAN', '3/16" = 1\'-0"')
    doc.save(path); return path

if __name__ == '__main__':
    import sys; print(build(sys.argv[1] if len(sys.argv) > 1 else 'synthetic_set.pdf'))
