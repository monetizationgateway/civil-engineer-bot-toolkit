#!/usr/bin/env python3
"""landxml_io.py - LandXML 1.2 TIN surfaces and horizontal alignments (Civil 3D, 12d, OpenRoads, Trimble).

write_surface(path, points, faces=None, name)  points [(E, N, Z)]; faces auto-built with scipy Delaunay if omitted.
write_alignment(path, name, elements)           elements: ('line', (n1, e1), (n2, e2)) | ('curve', start, centre, end, radius, rot 'cw'/'ccw')
read_landxml(path) -> {'surfaces': {name: dict(points, faces, area_2d, volume_above(datum))}, 'alignments': {name: dict(length, elements)}}
Coordinates: LandXML <P> is "northing easting elevation" (N E Z) - handled here.
Units: the writer emits METRIC LandXML (coordinates in metres). US feet / US survey-foot work: convert coordinates first (roadmap: Imperial <Units>).
Civil 3D: Insert > LandXML imports surfaces/alignments; Output > Export to LandXML. NOT tested in Civil 3D.
"""
from lxml import etree
import numpy as np, math, datetime

NS = 'http://www.landxml.org/schema/LandXML-1.2'
def _root():
    r = etree.Element('{%s}LandXML' % NS, nsmap={None: NS}, version='1.2', date=str(datetime.date.today()), time='00:00:00')
    u = etree.SubElement(r, '{%s}Units' % NS)
    etree.SubElement(u, '{%s}Metric' % NS, areaUnit='squareMeter', linearUnit='meter', volumeUnit='cubicMeter',
                     temperatureUnit='celsius', pressureUnit='HPA', angularUnit='decimal degrees', directionUnit='decimal degrees')
    etree.SubElement(r, '{%s}Application' % NS, name='civil-engineer-bot-toolkit landxml_io.py', version='1.0')
    return r

def write(path, surfaces=(), alignments=()):
    r = _root()
    if surfaces:
        ss = etree.SubElement(r, '{%s}Surfaces' % NS)
        for name, pts, faces in surfaces:
            if faces is None:
                from scipy.spatial import Delaunay
                faces = (Delaunay(np.array(pts)[:, :2]).simplices + 1).tolist()
            s = etree.SubElement(ss, '{%s}Surface' % NS, name=name)
            d = etree.SubElement(s, '{%s}Definition' % NS, surfType='TIN')
            pn = etree.SubElement(d, '{%s}Pnts' % NS)
            for i, (e, n, z) in enumerate(pts, 1):
                etree.SubElement(pn, '{%s}P' % NS, id=str(i)).text = f'{n:.4f} {e:.4f} {z:.4f}'
            fs = etree.SubElement(d, '{%s}Faces' % NS)
            for a, b, c in faces: etree.SubElement(fs, '{%s}F' % NS).text = f'{a} {b} {c}'
    if alignments:
        al = etree.SubElement(r, '{%s}Alignments' % NS, name='Alignments')
        for name, elems in alignments:
            total = 0.0; a = etree.SubElement(al, '{%s}Alignment' % NS, name=name, staStart='0')
            cg = etree.SubElement(a, '{%s}CoordGeom' % NS)
            for el in elems:
                if el[0] == 'line':
                    (e1, n1), (e2, n2) = el[1], el[2]; L = math.hypot(e2 - e1, n2 - n1)
                    x = etree.SubElement(cg, '{%s}Line' % NS, length=f'{L:.4f}')
                    etree.SubElement(x, '{%s}Start' % NS).text = f'{n1:.4f} {e1:.4f}'; etree.SubElement(x, '{%s}End' % NS).text = f'{n2:.4f} {e2:.4f}'
                else:
                    _, st, ce, en, R, rot = el
                    a1 = math.atan2(st[1] - ce[1], st[0] - ce[0]); a2 = math.atan2(en[1] - ce[1], en[0] - ce[0])
                    d = (a2 - a1) % (2 * math.pi) if rot == 'ccw' else (a1 - a2) % (2 * math.pi); L = R * d
                    x = etree.SubElement(cg, '{%s}Curve' % NS, rot=rot, radius=f'{R:.4f}', length=f'{L:.4f}')
                    for tag, (e, n) in (('Start', st), ('Center', ce), ('End', en)): etree.SubElement(x, '{%s}%s' % (NS, tag)).text = f'{n:.4f} {e:.4f}'
                total += L
            a.set('length', f'{total:.4f}')
    etree.ElementTree(r).write(path, pretty_print=True, xml_declaration=True, encoding='UTF-8')

def read_landxml(path, datum=None):
    t = etree.parse(path); ns = {'l': t.getroot().nsmap.get(None, NS)}
    out = dict(surfaces={}, alignments={})
    for s in t.iterfind('.//l:Surface', ns):
        pts = {int(p.get('id')): tuple(map(float, p.text.split())) for p in s.iterfind('.//l:Pnts/l:P', ns)}
        faces = [tuple(map(int, f.text.split()[:3])) for f in s.iterfind('.//l:Faces/l:F', ns) if f.get('i') != '1']
        area = vol = 0.0; zmin = min(p[2] for p in pts.values()); dz = zmin if datum is None else datum
        for a, b, c in faces:
            (n1, e1, z1), (n2, e2, z2), (n3, e3, z3) = pts[a], pts[b], pts[c]
            A = abs((e2 - e1) * (n3 - n1) - (e3 - e1) * (n2 - n1)) / 2; area += A; vol += A * ((z1 + z2 + z3) / 3 - dz)
        out['surfaces'][s.get('name')] = dict(points=len(pts), faces=len(faces), area_2d=round(area, 3), volume_above_datum=round(vol, 3), datum=dz)
    for a in t.iterfind('.//l:Alignment', ns):
        els = [(c.tag.split('}')[1], float(c.get('length'))) for c in a.find('l:CoordGeom', ns)]
        out['alignments'][a.get('name')] = dict(length=round(sum(l for _, l in els), 3), elements=els)
    return out
