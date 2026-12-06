# Dynamo Python Script node (Dynamo for Revit 2.x/3.x, CPython3 engine).
# Places structural framing (e.g. beams or studs) between point pairs read from a CSV exported by
# this toolkit (columns: x1,y1,x2,y2,z  in metres).  STATUS: UNTESTED in Revit/Dynamo.
# Inputs:  IN[0] = CSV file path (File Path node)   IN[1] = Structural framing FamilyType (Family Types node)
#          IN[2] = Level (Levels node)
import clr, csv
clr.AddReference('RevitAPI'); clr.AddReference('RevitServices'); clr.AddReference('RevitNodes')
from Autodesk.Revit.DB import XYZ, Line, Structure
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
import Revit; clr.ImportExtensions(Revit.Elements)

doc = DocumentManager.Instance.CurrentDBDocument
path, ftype, level = IN[0], UnwrapElement(IN[1]), UnwrapElement(IN[2])
M2FT = 1 / 0.3048
created = []
TransactionManager.Instance.EnsureInTransaction(doc)
if not ftype.IsActive: ftype.Activate()
with open(path) as fh:
    for r in csv.DictReader(fh):
        p1 = XYZ(float(r['x1']) * M2FT, float(r['y1']) * M2FT, float(r.get('z', 0)) * M2FT)
        p2 = XYZ(float(r['x2']) * M2FT, float(r['y2']) * M2FT, float(r.get('z', 0)) * M2FT)
        beam = doc.Create.NewFamilyInstance(Line.CreateBound(p1, p2), ftype, level, Structure.StructuralType.Beam)
        created.append(beam.ToDSType(False))
TransactionManager.Instance.TransactionTaskDone()
OUT = created
