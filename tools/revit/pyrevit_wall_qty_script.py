# -*- coding: utf-8 -*-
"""pyRevit pushbutton script: export wall / floor / structural-framing quantities of the active Revit model to CSV.
Install: put this file as script.py inside  <extension>.extension/MyTools.tab/Quantities.panel/WallQty.pushbutton/
Works on pyRevit 4.8+ (IronPython 2.7 or CPython engine). STATUS: UNTESTED in Revit (no Revit on the box).
Units: Revit internal units are feet; converted to metres here.
"""
from pyrevit import revit, DB, forms, script
import csv, io

doc = revit.doc
FT = 0.3048
cats = [(DB.BuiltInCategory.OST_Walls, 'Walls'), (DB.BuiltInCategory.OST_Floors, 'Floors'),
        (DB.BuiltInCategory.OST_StructuralFraming, 'Framing'), (DB.BuiltInCategory.OST_StructuralColumns, 'Columns')]

def pval(el, bip):
    p = el.get_Parameter(bip)
    return p.AsDouble() if p and p.HasValue else 0.0

rows = []
for bic, label in cats:
    for el in DB.FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
        typ = doc.GetElement(el.GetTypeId())
        tname = DB.Element.Name.GetValue(typ) if typ else ''
        length = pval(el, DB.BuiltInParameter.CURVE_ELEM_LENGTH) * FT
        area = pval(el, DB.BuiltInParameter.HOST_AREA_COMPUTED) * FT * FT
        vol = pval(el, DB.BuiltInParameter.HOST_VOLUME_COMPUTED) * FT ** 3
        lvl = doc.GetElement(el.LevelId).Name if el.LevelId and el.LevelId != DB.ElementId.InvalidElementId else ''
        rows.append([label, tname, el.Id.IntegerValue, lvl, round(length, 3), round(area, 3), round(vol, 4)])

path = forms.save_file(file_ext='csv', default_name='revit_quantities.csv')
if path:
    with io.open(path, 'w', encoding='utf-8') as fh:
        fh.write(u'category,type,element_id,level,length_m,area_m2,volume_m3\n')
        for r in rows:
            fh.write(u'"%s","%s",%s,"%s",%s,%s,%s\n' % tuple(r))
    script.get_output().print_md('**%d elements** written to `%s`' % (len(rows), path))
