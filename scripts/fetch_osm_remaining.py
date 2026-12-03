"""Fetch remaining Coimbatore OSM layers (major roads, north local roads, waterways geometry) and sample Mendeley pothole/garbage images."""
import json
import time
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parent.parent
OSM_DIR = ROOT / "data" / "raw" / "openstreetmap"
MENDELEY_DIR = ROOT / "data" / "raw" / "existing_downloads" / "mendeley_zndzygc3p3"
HEADERS = {"User-Agent": "MakkalVoice-CivicPlatform/1.0 (Coimbatore Pilot)"}

s, w, n, e = 10.910, 76.855, 11.110, 77.065
mid_lat = (s + n) / 2
mid_lon = (w + e) / 2

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

queries = {
    "coimbatore_roads_major.json": f"""[out:json][timeout:60];
(
  way["highway"~"motorway|trunk|primary|secondary|tertiary|motorway_link|trunk_link|primary_link|secondary_link"]({s},{w},{n},{e});
);
out geom;""",
    "coimbatore_roads_local_nw.json": f"""[out:json][timeout:60];
(
  way["highway"~"residential|unclassified|living_street"]({mid_lat:.4f},{w},{n},{mid_lon:.4f});
);
out geom;""",
    "coimbatore_roads_local_ne.json": f"""[out:json][timeout:60];
(
  way["highway"~"residential|unclassified|living_street"]({mid_lat:.4f},{mid_lon:.4f},{n},{e});
);
out geom;""",
    "coimbatore_waterways_drains_geom.json": f"""[out:json][timeout:60];
(
  way["waterway"]({s},{w},{n},{e});
  way["man_made"~"pipeline|drain|sewer"]({s},{w},{n},{e});
  way["natural"="water"]({s},{w},{n},{e});
);
out geom;""",
}

for fname, q in queries.items():
    fpath = OSM_DIR / fname
    if fpath.exists() and fpath.stat().st_size > 2000:
        print(f"[CACHED] {fname}")
        continue
    for ep in OVERPASS_ENDPOINTS:
        try:
            r = requests.post(ep, data={"data": q}, headers=HEADERS, timeout=75)
            if r.status_code == 200 and r.text.lstrip().startswith("{"):
                data = r.json()
                elems = len(data.get("elements", []))
                if elems > 0:
                    fpath.write_bytes(r.content)
                    print(f"[OK] {fname}: {elems} elements ({len(r.content):,} bytes) from {ep}")
                    break
            print(f"[RETRY] {fname} on {ep}: HTTP {r.status_code} {r.text[:120]!r}")
        except Exception as exc:
            print(f"[ERR] {fname} on {ep}: {exc}")
        time.sleep(5)
    time.sleep(5)

# Fetch up to 12 pothole and 12 garbage sample images from Mendeley metadata
meta_file = MENDELEY_DIR / "dataset_metadata.json"
if meta_file.exists():
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    files = meta.get("files", [])
    samples_dir = MENDELEY_DIR / "samples"
    for sub in ("pothole_yes", "pothole_no", "garbage_yes", "garbage_no"):
        (samples_dir / sub).mkdir(parents=True, exist_ok=True)
    counts = {"pothole_yes": 0, "pothole_no": 0, "garbage_yes": 0, "garbage_no": 0}
    for f in files:
        fpath_str = (f.get("full_path") or f.get("filename") or "").lower()
        size = f.get("size", 0)
        dl = (f.get("content_details") or {}).get("download_url")
        if not dl or size > 600_000 or size < 4000 or not fpath_str.endswith((".jpg", ".jpeg", ".png")):
            continue
        bucket = None
        if "pothole" in fpath_str and "/yes" in fpath_str:
            bucket = "pothole_yes"
        elif "pothole" in fpath_str and "/no" in fpath_str:
            bucket = "pothole_no"
        elif "garbage" in fpath_str and "/yes" in fpath_str:
            bucket = "garbage_yes"
        elif "garbage" in fpath_str and "/no" in fpath_str:
            bucket = "garbage_no"
        if not bucket or counts[bucket] >= 12:
            continue
        out_img = samples_dir / bucket / f"{counts[bucket]+1:02d}_{Path(f['filename']).name}"
        if not out_img.exists():
            try:
                ir = requests.get(dl, headers=HEADERS, timeout=20)
                if ir.status_code == 200 and len(ir.content) > 2000:
                    out_img.write_bytes(ir.content)
                    counts[bucket] += 1
            except Exception:
                pass
        else:
            counts[bucket] += 1
        if all(v >= 12 for v in counts.values()):
            break
    print("Mendeley sample image counts:", counts)
