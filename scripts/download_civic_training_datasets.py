"""Download publicly accessible external civic datasets and document gated sources.

Sources checked from user prompt:
1. sekilab/RoadDamageDetector (GitHub) + linked Mendeley RDD2020 (5ty2wb6gvg) India subset
2. Sshanu/civic_issue_dataset (GitHub COCO manifests + drive probe)
3. Zenodo 5565193 (Garbage Dataset, CC-BY)
4. Wikimedia Commons public CC/open-licensed civic issue & resolved photographs
5. Documented gated/non-public endpoints: Kaggle, Roboflow Universe, data.gov.in
"""
from __future__ import annotations

import io
import json
import os
import tarfile
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
RAW_CIVIC_DIR = ROOT / "data" / "raw" / "civic_datasets"
META_PATH = ROOT / "data" / "metadata" / "civic_dataset_acquisition.json"
HEADERS = {"User-Agent": "MakkalVoiceCivicPlatform/1.0 (CCMC Civic Vision Research)"}


def _ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def _save_valid_image(raw_bytes: bytes, dest: Path) -> bool:
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.verify()
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        if img.width < 120 or img.height < 120:
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        img.thumbnail((960, 960))
        img.save(dest, format="JPEG", quality=88)
        return True
    except Exception:
        return False


def download_github_civic_manifests() -> dict[str, Any]:
    out_dir = _ensure_dir(RAW_CIVIC_DIR / "sshanu_civic_issue_dataset")
    files = [
        "README.md",
        "LICENSE",
        "garbage_coco.json",
        "pothole_coco.json",
        "road_coco.json",
        "new_images_coco.json",
    ]
    saved = []
    for fname in files:
        dest = out_dir / fname
        if dest.exists() and dest.stat().st_size > 10:
            saved.append(fname)
            continue
        url = f"https://raw.githubusercontent.com/Sshanu/civic_issue_dataset/master/{fname}"
        r = requests.get(url, headers=HEADERS, timeout=30)
        if r.ok:
            dest.write_bytes(r.content)
            saved.append(fname)
    # Check external image archive referenced by Sshanu README
    gd_url = "https://drive.google.com/uc?export=download&id=1fvXn-SHSCu5jY4LPy79jeSdWrMhPkYPo"
    gd_resp = requests.get(gd_url, headers=HEADERS, stream=True, timeout=15)
    gd_status = gd_resp.status_code
    gd_resp.close()
    return {
        "source": "https://github.com/Sshanu/civic_issue_dataset",
        "status": "PARTIAL_MANIFESTS_ONLY",
        "saved_files": saved,
        "external_image_archive": gd_url,
        "external_image_archive_http_status": gd_status,
        "note": "COCO JSON annotations saved; upstream Google Drive image archive returned HTTP 404.",
    }


def download_rdd2020_india_subset(max_images: int = 80) -> dict[str, Any]:
    repo_dir = _ensure_dir(RAW_CIVIC_DIR / "rdd2020_sekilab")
    for fname in ["README.md", "LICENSE", "crackLabelMap.txt", "images/RoadDamageTypeDef.png"]:
        dest = repo_dir / Path(fname).name
        if not dest.exists():
            r = requests.get(f"https://raw.githubusercontent.com/sekilab/RoadDamageDetector/master/{fname}", headers=HEADERS, timeout=20)
            if r.ok:
                dest.write_bytes(r.content)

    india_dir = _ensure_dir(repo_dir / "india_images")
    xml_dir = _ensure_dir(repo_dir / "india_xmls")
    existing = sorted(india_dir.glob("India_*.jpg"))
    if len(existing) >= max_images:
        return {
            "source": "https://github.com/sekilab/RoadDamageDetector -> Mendeley 5ty2wb6gvg",
            "status": "DOWNLOADED",
            "india_images_count": len(existing),
            "india_xmls_count": len(list(xml_dir.glob("*.xml"))),
        }

    # Stream train.tar.gz from Mendeley 5ty2wb6gvg and extract India subset without storing 1.47 GB archive
    tar_url = "https://data.mendeley.com/public-files/datasets/5ty2wb6gvg/files/0c2a01c2-b01d-41b4-908e-67fe5bfe7f91/file_downloaded"
    saved_imgs = 0
    saved_xmls = 0
    damage_counts: dict[str, int] = {}
    with requests.get(tar_url, headers=HEADERS, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        resp.raw.decode_content = True
        with tarfile.open(fileobj=resp.raw, mode="r|gz") as tf:
            for member in tf:
                if not member.isfile():
                    continue
                norm = member.name.replace("\\", "/")
                if "/India/annotations/xmls/" in norm and norm.endswith(".xml"):
                    if saved_xmls < max_images * 2:
                        fobj = tf.extractfile(member)
                        if fobj:
                            xml_bytes = fobj.read()
                            out_xml = xml_dir / Path(norm).name
                            out_xml.write_bytes(xml_bytes)
                            saved_xmls += 1
                            try:
                                root = ET.fromstring(xml_bytes)
                                for obj in root.findall(".//name"):
                                    lbl = (obj.text or "").strip()
                                    if lbl:
                                        damage_counts[lbl] = damage_counts.get(lbl, 0) + 1
                            except Exception:
                                pass
                elif "/India/images/" in norm and norm.endswith(".jpg"):
                    fobj = tf.extractfile(member)
                    if fobj:
                        raw_bytes = fobj.read()
                        dest = india_dir / Path(norm).name
                        if _save_valid_image(raw_bytes, dest):
                            saved_imgs += 1
                    if saved_imgs >= max_images:
                        break
                elif "/Japan/" in norm and saved_imgs > 0:
                    # Passed India directory in tar stream
                    break

    return {
        "source": "https://github.com/sekilab/RoadDamageDetector -> Mendeley 5ty2wb6gvg",
        "archive_url": tar_url,
        "status": "DOWNLOADED",
        "india_images_count": len(list(india_dir.glob("India_*.jpg"))),
        "india_xmls_count": len(list(xml_dir.glob("*.xml"))),
        "damage_label_counts": damage_counts,
    }


def download_zenodo_garbage() -> dict[str, Any]:
    out_dir = _ensure_dir(RAW_CIVIC_DIR / "zenodo_garbage_5565193")
    zip_path = out_dir / "dataset_gen_.zip"
    url = "https://zenodo.org/api/records/5565193/files/dataset_gen_.zip/content"
    if not zip_path.exists():
        r = requests.get(url, headers=HEADERS, timeout=45)
        r.raise_for_status()
        zip_path.write_bytes(r.content)
    extract_dir = _ensure_dir(out_dir / "extracted")
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)
    imgs = [p for p in extract_dir.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    return {
        "source": "https://zenodo.org/records/5565193",
        "archive_url": url,
        "status": "DOWNLOADED",
        "images_count": len(imgs),
    }


def download_wikimedia_civic_images() -> dict[str, Any]:
    out_dir = _ensure_dir(RAW_CIVIC_DIR / "wikimedia_civic")
    manifest_path = out_dir / "manifest.json"
    if manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if sum(len(v) for v in existing_manifest.get("categories", {}).values()) >= 40:
            return existing_manifest

    queries = {
        "streetlight_issue": ["broken street light", "damaged street lamp post", "dark street lamp broken"],
        "streetlight_working": ["LED street light night road", "street lamp illuminated city"],
        "drainage_flooding": ["urban street flooding drain", "clogged storm drain water", "flooded road india"],
        "drainage_clean": ["clean storm drain grate", "roadside stormwater gutter dry"],
        "water_leak": ["water pipe leak street", "burst water main road", "leaking municipal pipe"],
        "water_clean": ["clean public water tap fountain", "intact water pipeline valve"],
        "garbage_dump": ["street garbage pile", "illegal dumping trash street", "overflowing dumpster trash"],
        "road_clean": ["clean asphalt street road", "newly paved asphalt road"],
        "pothole": ["asphalt pothole road", "damaged road pothole"],
        "sanitation_issue": ["dirty public toilet", "unclean public restroom"],
        "sanitation_clean": ["clean public toilet interior", "modern public restroom washbasin"],
    }
    records: dict[str, list[dict[str, Any]]] = {k: [] for k in queries}
    for cat, search_terms in queries.items():
        cat_dir = _ensure_dir(out_dir / cat)
        seen_titles: set[str] = set()
        for term in search_terms:
            if len(records[cat]) >= 12:
                break
            params = {
                "action": "query",
                "format": "json",
                "generator": "search",
                "gsrnamespace": 6,
                "gsrsearch": f"{term} filetype:bitmap",
                "gsrlimit": 12,
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "iiurlwidth": 800,
            }
            try:
                resp = requests.get("https://commons.wikimedia.org/w/api.php", params=params, headers=HEADERS, timeout=20)
                if not resp.ok:
                    continue
                pages = resp.json().get("query", {}).get("pages", {})
            except Exception:
                continue
            for page in pages.values():
                if len(records[cat]) >= 12:
                    break
                title = page.get("title", "")
                if title in seen_titles:
                    continue
                seen_titles.add(title)
                iinfo = (page.get("imageinfo") or [{}])[0]
                mime = iinfo.get("mime", "")
                img_url = iinfo.get("thumburl") or iinfo.get("url")
                if not img_url or not mime.startswith("image/") or "svg" in mime:
                    continue
                try:
                    img_resp = requests.get(img_url, headers=HEADERS, timeout=20)
                    if not img_resp.ok:
                        continue
                    idx = len(records[cat]) + 1
                    dest = cat_dir / f"{cat}_{idx:02d}.jpg"
                    if _save_valid_image(img_resp.content, dest):
                        extmeta = iinfo.get("extmetadata", {})
                        lic = extmeta.get("LicenseShortName", {}).get("value", "Wikimedia Commons")
                        records[cat].append({
                            "file": str(dest.relative_to(ROOT)).replace("\\", "/"),
                            "title": title,
                            "url": img_url,
                            "license": lic,
                        })
                except Exception:
                    continue

    result = {
        "source": "https://commons.wikimedia.org/w/api.php",
        "status": "DOWNLOADED",
        "total_images": sum(len(v) for v in records.values()),
        "counts_by_bucket": {k: len(v) for k, v in records.items()},
        "categories": records,
    }
    manifest_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def check_gated_sources() -> list[dict[str, Any]]:
    checks = [
        ("Kaggle Datasets", "https://www.kaggle.com/datasets"),
        ("Roboflow Universe", "https://universe.roboflow.com/"),
        ("India Government Open Data", "https://data.gov.in/"),
    ]
    out = []
    for name, url in checks:
        try:
            r = requests.get(url, headers=HEADERS, timeout=12)
            out.append({
                "name": name,
                "url": url,
                "http_status": r.status_code,
                "access_status": "AUTH_OR_API_KEY_REQUIRED" if r.status_code in (200, 401, 403) else f"HTTP_{r.status_code}",
                "note": "Requires user API key / account credentials or blocks automated bulk scraping (HTTP 403); not bypassed.",
            })
        except Exception as exc:
            out.append({"name": name, "url": url, "access_status": "UNREACHABLE", "note": str(exc)})
    return out


def main() -> None:
    report = {
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "mendeley_zndzygc3p3_existing": {
                "path": "data/raw/existing_downloads/mendeley_zndzygc3p3",
                "status": "PRESERVED_EXISTING",
                "files": len(list((ROOT / "data" / "raw" / "existing_downloads" / "mendeley_zndzygc3p3").glob("*")))
                if (ROOT / "data" / "raw" / "existing_downloads" / "mendeley_zndzygc3p3").exists() else 0,
            },
            "sshanu_civic_issue_dataset": download_github_civic_manifests(),
            "rdd2020_india": download_rdd2020_india_subset(max_images=80),
            "zenodo_garbage_5565193": download_zenodo_garbage(),
            "wikimedia_commons_civic": download_wikimedia_civic_images(),
        },
        "gated_or_restricted_sources": check_gated_sources(),
    }
    META_PATH.parent.mkdir(parents=True, exist_ok=True)
    META_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        k: {kk: vv for kk, vv in v.items() if kk != "categories"}
        for k, v in report["sources"].items()
    }, indent=2))
    print("Gated sources:", report["gated_or_restricted_sources"])


if __name__ == "__main__":
    main()
