import os, sys, json, math, tempfile, shutil
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'tools', 'interop'), os.path.join(ROOT, 'regional', 'india_is'), os.path.join(ROOT, 'regional', 'dewats')):
    if p not in sys.path: sys.path.insert(0, p)
def tmp(): return tempfile.mkdtemp(prefix='cebt_')
def near(a, b, tol=0.0, rel=0.0):
    assert abs(a - b) <= max(tol, rel * abs(b)), f'{a} vs {b} (tol {tol}, rel {rel})'
def brief(name): return json.load(open(os.path.join(ROOT, 'examples', 'briefs', name)))
