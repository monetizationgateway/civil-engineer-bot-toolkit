"""Locates the repository's tools/ folder so design_from_brief can import the shared helpers."""
import os, sys, math
TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
if TOOLS not in sys.path: sys.path.insert(0, TOOLS)

def ftin_stair(ftf_ft, tread_in=10.0, max_riser=7.75):
    """Stair run in feet for a floor-to-floor height (IRC R311.7.5: riser <= 7 3/4 in, tread >= 10 in)."""
    n = math.ceil(ftf_ft * 12 / max_riser - 1e-9)
    return (n - 1) * tread_in / 12.0
