"""brief.py - the structured design brief: defaults, validation, loading (JSON / YAML), editing with --set.

A brief is a plain dict. Keys (all lengths in feet, areas in square feet):
  name            short id used for output folders
  building_type   "single_family" | "multifamily"            (duplex/townhouse: roadmap, see README)
  style           "ranch" | "colonial" | "traditional" | "modern" | "craftsman"   (roof pitch, label only)
  stories         1 or 2
  target_sqft     conditioned living area, all levels (multifamily: ignored, use units.sqft)
  bedrooms, bathrooms   (bathrooms may be 2.5 = two full + one powder)
  garage          {"type": "attached"|"none", "cars": 1|2}
  ceiling_height_ft   default 8
  lot             {"width_ft", "depth_ft", "setbacks": {"front","rear","side"}}   street is on the south (bottom)
  rooms           per-room overrides by id/kind: {"master": {"min_w": 16, "min_sf": 250}}  (min_w = clear width in ft, min_sf = clear area; the house grows if the row cannot hold it)
  adjacencies     [["kitchen","living","open"], ["master","ensuite","door"], ["garage","laundry","door"]]  (checked and reported)
  units           multifamily: {"count": 4, "bedrooms": 2, "bathrooms": 1, "sqft": 900, "per_floor": 2}
  roof_pitch      rise per 12 (default from style)
The skill turns the owner's words into this dict and asks follow-up questions for anything missing (see REQUIRED).
"""
import json, copy

REQUIRED = ['building_type', 'stories', 'bedrooms', 'bathrooms']
STYLE_PITCH = {'ranch': 4, 'colonial': 8, 'traditional': 6, 'modern': 2, 'craftsman': 6}

DEFAULTS = dict(name='concept', building_type='single_family', style='traditional', stories=1, target_sqft=1800, bedrooms=3, bathrooms=2,
                garage=dict(type='attached', cars=2), ceiling_height_ft=8.0,
                lot=dict(width_ft=80, depth_ft=130, setbacks=dict(front=25, rear=20, side=7.5)), rooms={}, adjacencies=[],
                units=dict(count=4, bedrooms=2, bathrooms=1, sqft=900, per_floor=2))

def deep_update(a, b):
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict): deep_update(a[k], v)
        else: a[k] = copy.deepcopy(v)
    return a

def load(path):
    txt = open(path).read()
    if path.endswith(('.yml', '.yaml')):
        import yaml; return yaml.safe_load(txt)
    return json.loads(txt)

def apply_sets(brief, sets):
    """--set rooms.master.min_w=16  --set bedrooms=4   (values parsed as JSON when possible)"""
    b = copy.deepcopy(brief)
    for s in sets or []:
        k, v = s.split('=', 1)
        try: v = json.loads(v)
        except Exception: pass
        cur = b; parts = k.split('.')
        for p in parts[:-1]: cur = cur.setdefault(p, {})
        cur[parts[-1]] = v
    return b

def resolve(brief):
    """Fill defaults; return (full_brief, questions) - questions lists anything REQUIRED that is missing."""
    questions = [f'Please give: {k}' for k in REQUIRED if k not in brief]
    b = deep_update(copy.deepcopy(DEFAULTS), brief)
    if b['building_type'] not in ('single_family', 'multifamily'):
        questions.append(f"building_type '{b['building_type']}' is not generated yet (single_family and multifamily only)")
    b.setdefault('roof_pitch', STYLE_PITCH.get(b['style'], 6))
    if brief.get('roof_pitch') is None: b['roof_pitch'] = STYLE_PITCH.get(b['style'], 6)
    if b['stories'] not in (1, 2): questions.append('stories must be 1 or 2')
    if b['building_type'] == 'single_family' and not 1 <= b['bedrooms'] <= 5: questions.append('bedrooms must be 1-5')
    return b, questions
