#!/usr/bin/env python3
"""gis_io.py - shapefile / GeoJSON / GeoPackage / KML for site plans (geopandas + fiona + simplekml).
Typical use: site boundary, building footprint, driveway and a utility line, exported for QGIS / Google Earth.
Coordinates: WGS84 (EPSG:4326) for KML/GeoJSON; areas and lengths are computed in the UTM zone of the site (chosen from the longitude).
The default origin below is a PLACEHOLDER (central USA) - NOT surveyed; pass the real lon/lat.
"""
import geopandas as gpd, simplekml, fiona, json
from shapely.geometry import Polygon, LineString, Point
from shapely import affinity

def utm_crs(lon, lat):
    zone = int((lon + 180) // 6) + 1
    return f'EPSG:{32600 + zone if lat >= 0 else 32700 + zone}'

def local_to_wgs(geom_m, origin_lonlat=(-97.0, 38.0), crs_m=None):
    crs_m = crs_m or utm_crs(*origin_lonlat)
    o = gpd.GeoSeries([Point(origin_lonlat)], crs='EPSG:4326').to_crs(crs_m).iloc[0]
    g = affinity.translate(geom_m, o.x, o.y)
    return gpd.GeoSeries([g], crs=crs_m).to_crs('EPSG:4326').iloc[0]

def site_layers(origin=(-97.0, 38.0)):
    feats = [('Building 12x8 m', 'building', Polygon([(0, 0), (12, 0), (12, 8), (0, 8)])),
             ('Driveway', 'paving', Polygon([(3, -12), (6.5, -12), (6.5, 0), (3, 0)])),
             ('Water service', 'pipe', LineString([(9, 0), (9, -12)]))]
    return gpd.GeoDataFrame({'name': [f[0] for f in feats], 'kind': [f[1] for f in feats]},
                            geometry=[local_to_wgs(f[2], origin) for f in feats], crs='EPSG:4326')

def write_all(gdf, stem):
    out = []
    for gt, sub in gdf.groupby(gdf.geom_type):          # shapefiles hold one geometry type each
        sub.to_file(f'{stem}_{gt.lower()}.shp'); out.append(f'{stem}_{gt.lower()}.shp')
    gdf.to_file(stem + '.geojson', driver='GeoJSON'); gdf.to_file(stem + '.gpkg', driver='GPKG')
    k = simplekml.Kml()
    for _, r in gdf.iterrows():
        if r.geometry.geom_type == 'Polygon':
            p = k.newpolygon(name=r['name'], outerboundaryis=list(r.geometry.exterior.coords)); p.style.polystyle.color = '7f00a5ff'
        else:
            k.newlinestring(name=r['name'], coords=list(r.geometry.coords))
    k.save(stem + '.kml')
    return out + [stem + e for e in ('.geojson', '.gpkg', '.kml')]

def read_stats(path):
    if path.endswith('.kml'):
        fiona.drvsupport.supported_drivers['KML'] = 'rw'; fiona.drvsupport.supported_drivers['LIBKML'] = 'rw'
    g = gpd.read_file(path); c = g.geometry.union_all().centroid; m = g.to_crs(utm_crs(c.x, c.y))
    return dict(features=len(g), names=g['name' if 'name' in g else 'Name'].tolist(),
                areas_m2=[round(a, 2) for a in m.area], lengths_m=[round(l, 2) for l in m.length])
