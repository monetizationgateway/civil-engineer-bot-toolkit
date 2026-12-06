#!/usr/bin/env python3
"""mesh_io.py - OBJ / DAE (Collada) / STL / glTF via trimesh: the open exchange route to SketchUp.
SketchUp: File > Import accepts DAE (all versions) and OBJ (Pro 2023+?) - check your version; File > Export > 3D Model
writes DAE/OBJ (Pro). The native .skp format has NO open-source reader/writer (only the SketchUp C SDK, free but
licence-restricted and Windows/macOS) - so .skp must be exported to DAE/OBJ in SketchUp first. NOT tested in SketchUp.
"""
import trimesh, numpy as np

def box_building(L=12.0, W=8.0, H=2.7, t=0.15, partitions=(5.0,)):
    """Generic schematic building (metres): slab, four walls and interior partitions at the given x positions - a test model for exports."""
    parts = [trimesh.creation.box((L, W, 0.15)).apply_translation((L / 2, W / 2, 0.075))]
    for x in (t / 2, L - t / 2):
        parts.append(trimesh.creation.box((t, W, H)).apply_translation((x, W / 2, H / 2)))
    for y in (t / 2, W - t / 2):
        parts.append(trimesh.creation.box((L, t, H)).apply_translation((L / 2, y, H / 2)))
    for x in partitions:
        parts.append(trimesh.creation.box((0.1, W - 2 * t, H - 0.1)).apply_translation((x, W / 2, H / 2)))
    return trimesh.util.concatenate(parts)

def export(mesh, path): mesh.export(path); return path

def load_stats(path):
    m = trimesh.load(path, force='mesh')
    return dict(vertices=len(m.vertices), faces=len(m.faces), bounds=np.round(m.bounds, 3).tolist(),
                extents=np.round(m.extents, 3).tolist(), area=round(float(m.area), 3))
