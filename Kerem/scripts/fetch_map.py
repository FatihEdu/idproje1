"""One-time fetch on an internet-connected computer. Runtime is fully local."""
from pathlib import Path
from urllib.request import urlopen
import json, unicodedata
ROOT=Path(__file__).resolve().parents[1]
URL='https://raw.githubusercontent.com/theaiagent/turkiye_iller_geojson/main/turkiye_iller.geojson'
def key(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.replace('ı','i').replace('I','i').replace('İ','i')) if unicodedata.category(c)!='Mn').lower().strip()
with urlopen(URL,timeout=40) as r: raw=r.read(20_000_001)
if len(raw)>20_000_000: raise ValueError('Too large')
d=json.loads(raw); expected={key(n) for n in json.loads((ROOT/'assets/cities.json').read_text(encoding='utf-8'))}
actual=[key(f['properties']['il_adi']) for f in d['features']]
if len(actual)!=81 or set(actual)!=expected or not all(f['geometry']['type'] in ('Polygon','MultiPolygon') for f in d['features']): raise ValueError('81 province names/geometries do not match')
(ROOT/'assets/turkiye_iller.geojson').write_bytes(raw)
print('81 province GeoJSON saved. Source: OpenStreetMap contributors / cihadturhan/tr-geojson / theaiagent/turkiye_iller_geojson, ODbL 1.0.')
