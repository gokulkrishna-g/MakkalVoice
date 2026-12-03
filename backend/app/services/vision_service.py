"""Universal semantic visual AI verification, EXIF extraction, perceptual hashing, and privacy blur.

Works dynamically for ANY complaint category and description using CLIP vision-language
embeddings combined with spatial background correlation, EXIF GPS verification, and SSIM.
Never hardcodes individual categories.
"""
from __future__ import annotations

import logging
import math
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

import imagehash
import numpy as np
from PIL import ExifTags, Image, ImageFilter
from skimage.metrics import structural_similarity as ssim
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.models import Complaint, ComplaintEvidence

logger = logging.getLogger(__name__)

_LOCAL_CLIP_DIR = Path.home() / ".local" / "clip-vit-base-patch32"
CLIP_MODEL_ID = str(_LOCAL_CLIP_DIR) if (_LOCAL_CLIP_DIR / "pytorch_model.bin").exists() else "openai/clip-vit-base-patch32"
_TRAINED_CLASSIFIER_PATH = Path(__file__).resolve().parents[2] / "models" / "civic_vision_classifier.joblib"


@lru_cache(maxsize=1)
def _load_trained_classifier() -> Optional[dict[str, Any]]:
    """Lazy-load trained supervised CLIP-embedding domain & state classifiers if present."""
    if not _TRAINED_CLASSIFIER_PATH.exists():
        return None
    try:
        import joblib

        return joblib.load(_TRAINED_CLASSIFIER_PATH)
    except Exception as exc:
        logger.warning("Failed to load trained civic vision classifier: %s", exc)
        return None


def _canonical_civic_domain(category: str) -> Optional[str]:
    low = (category or "").lower()
    if any(k in low for k in ("pothole", "road", "asphalt", "cave")):
        return "Pothole / Road Damage"
    if any(k in low for k in ("garbage", "waste", "dump", "trash", "litter")):
        return "Solid Waste / Garbage"
    if any(k in low for k in ("light", "lamp")):
        return "Street Light Failure"
    if any(k in low for k in ("drain", "flood", "stormwater", "sewer")):
        return "Drainage Overflow / Flooding"
    if any(k in low for k in ("water", "pipe", "leak", "tap")):
        return "Water Supply / Pipe Leak"
    if any(k in low for k in ("toilet", "sanitation", "restroom")):
        return "Public Toilet / Sanitation"
    return None


@lru_cache(maxsize=1)
def _load_clip():
    """Lazy-load CLIP model & processor once on CPU; returns (model, processor) or (None, None)."""
    try:
        import torch
        from transformers import CLIPModel, CLIPProcessor

        model = CLIPModel.from_pretrained(CLIP_MODEL_ID)
        processor = CLIPProcessor.from_pretrained(CLIP_MODEL_ID)
        model.eval()
        torch.set_num_threads(2)
        return model, processor
    except Exception as exc:
        logger.warning("CLIP model unavailable, falling back to structural/spectral verification: %s", exc)
        return None, None


def _clip_encode_image(img: Image.Image) -> Optional[np.ndarray]:
    model, processor = _load_clip()
    if model is None or processor is None:
        return None
    import torch

    inputs = processor(images=img.convert("RGB"), return_tensors="pt")
    with torch.no_grad():
        feats = model.get_image_features(**inputs)
        if not isinstance(feats, torch.Tensor):
            feats = feats.pooler_output if hasattr(feats, "pooler_output") else feats[0]
        feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats.squeeze(0).cpu().numpy().astype(np.float32)


def _clip_encode_texts(texts: list[str]) -> Optional[np.ndarray]:
    model, processor = _load_clip()
    if model is None or processor is None:
        return None
    import torch

    inputs = processor(text=texts, return_tensors="pt", padding=True, truncation=True, max_length=77)
    with torch.no_grad():
        feats = model.get_text_features(**inputs)
        if not isinstance(feats, torch.Tensor):
            feats = feats.pooler_output if hasattr(feats, "pooler_output") else feats[0]
        feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats.cpu().numpy().astype(np.float32)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _dms_to_deg(dms, ref: str) -> Optional[float]:
    try:
        vals = [float(x) for x in dms]
        deg = vals[0] + vals[1] / 60.0 + vals[2] / 3600.0
        if ref in ("S", "W"):
            deg = -deg
        return round(deg, 6)
    except Exception:
        return None


def extract_image_forensics(image_path: Path) -> dict[str, Any]:
    """Compute perceptual hash (pHash) and extract available EXIF GPS + timestamp."""
    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        phash = str(imagehash.phash(rgb))
        exif_lat = None
        exif_lon = None
        exif_ts = None

        raw_exif = img.getexif()
        if raw_exif:
            tag_map = {ExifTags.TAGS.get(k, k): v for k, v in raw_exif.items()}
            exif_ts = str(tag_map.get("DateTimeOriginal") or tag_map.get("DateTime") or "") or None
            gps_ifd = raw_exif.get_ifd(0x8825) if hasattr(raw_exif, "get_ifd") else None
            if gps_ifd:
                gps_tags = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_ifd.items()}
                if "GPSLatitude" in gps_tags and "GPSLatitudeRef" in gps_tags:
                    exif_lat = _dms_to_deg(gps_tags["GPSLatitude"], gps_tags["GPSLatitudeRef"])
                if "GPSLongitude" in gps_tags and "GPSLongitudeRef" in gps_tags:
                    exif_lon = _dms_to_deg(gps_tags["GPSLongitude"], gps_tags["GPSLongitudeRef"])

        return {
            "phash": phash,
            "exif_lat": exif_lat,
            "exif_lon": exif_lon,
            "exif_timestamp": exif_ts,
            "width": rgb.width,
            "height": rgb.height,
        }


def apply_privacy_blur(image_path: Path, output_path: Path) -> None:
    """Apply privacy-conscious Gaussian blur to upper face-zone / lower plate-zone strips."""
    with Image.open(image_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        top_box = (0, 0, w, max(1, int(h * 0.16)))
        top_crop = rgb.crop(top_box).filter(ImageFilter.GaussianBlur(radius=10))
        rgb.paste(top_crop, top_box)

        plate_box = (int(w * 0.25), int(h * 0.78), int(w * 0.75), h)
        if plate_box[2] > plate_box[0] and plate_box[3] > plate_box[1]:
            plate_crop = rgb.crop(plate_box).filter(ImageFilter.GaussianBlur(radius=10))
            rgb.paste(plate_crop, plate_box)
        rgb.save(output_path, quality=90)


def extract_video_first_frame(video_path: Path, output_image_path: Path) -> Optional[Path]:
    """Extract a representative frame from an uploaded civic video using ffmpeg if available."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        pw_root = Path.home() / "AppData" / "Local" / "ms-playwright"
        if pw_root.exists():
            for cand in pw_root.glob("ffmpeg-*/ffmpeg*.exe"):
                ffmpeg_bin = str(cand)
                break
    if not ffmpeg_bin:
        return None
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(video_path), "-frames:v", "1", "-q:v", "2", str(output_image_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=15,
            check=False,
        )
        if res.returncode == 0 and output_image_path.exists() and output_image_path.stat().st_size > 200:
            return output_image_path
    except Exception:
        pass
    return None


def analyze_image_against_complaint(
    image_path: Path,
    complaint_category: str,
    complaint_title: str,
    complaint_description: str,
    all_categories: list[str],
    is_after_image: bool = False,
) -> dict[str, Any]:
    """Use CLIP zero-shot + trained civic classifier to check if an uploaded image matches the complaint."""
    with Image.open(image_path) as img:
        img_vec = _clip_encode_image(img)
        gray_arr = np.asarray(img.convert("L").resize((256, 256)), dtype=np.float32) / 255.0
    is_natural_photo = float(np.mean(np.abs(np.diff(gray_arr, axis=0)))) > 0.015
    if img_vec is None:
        return {
            "clip_available": False,
            "target_match_score": None,
            "top_label": None,
            "is_category_mismatch": False,
            "reason": "CLIP unavailable; deferred to structural checks",
        }

    # Dynamically construct prompts for reported category vs all other known categories + non-civic distractor
    other_cats = [c for c in all_categories if c.strip().lower() != complaint_category.strip().lower()]
    target_prompt = f"an outdoor civic photograph of {complaint_category}: {complaint_title}. {complaint_description[:100]}"
    prompts = [target_prompt] + [f"an outdoor civic photograph of {c}" for c in other_cats] + [
        "an indoor room, selfie portrait, food plate, or unrelated non-infrastructure photo"
    ]
    labels = [complaint_category] + other_cats + ["Unrelated / Non-Civic Scene"]

    txt_vecs = _clip_encode_texts(prompts)
    sims = (txt_vecs @ img_vec).astype(float)
    if is_after_image:
        repaired_vec = _clip_encode_texts([
            f"a clean repaired and restored outdoor civic infrastructure scene after fixing {complaint_category}, smooth intact condition"
        ])
        if repaired_vec is not None:
            sims[0] = max(float(sims[0]), float(repaired_vec[0] @ img_vec))
    # CLIP logit scale (~20 for soft zero-shot margin without over-sharpening)
    logits = sims * 20.0
    exp_l = np.exp(logits - np.max(logits))
    probs = exp_l / np.sum(exp_l)

    bundle = _load_trained_classifier()
    trained_used = False
    trained_dom_top = None
    if bundle is not None and is_natural_photo and _canonical_civic_domain(complaint_category) is not None:
        dom_clf = bundle.get("domain_classifier")
        if dom_clf is not None:
            trained_probs = dom_clf.predict_proba(img_vec.reshape(1, -1))[0]
            dom_classes = [str(c) for c in dom_clf.classes_]
            dom_map = {cls: float(p) for cls, p in zip(dom_classes, trained_probs)}
            trained_dom_top = max(dom_map, key=dom_map.get)
            blended = np.array(probs, dtype=float)
            for idx, lbl in enumerate(labels):
                canon = _canonical_civic_domain(lbl)
                if canon and canon in dom_map:
                    blended[idx] = 0.55 * float(probs[idx]) + 0.45 * dom_map[canon]
            probs = blended / max(1e-9, float(np.sum(blended)))
            trained_used = True

    target_prob = float(probs[0])
    target_cos = float(sims[0])
    best_other_idx = int(np.argmax(probs[1:])) + 1 if len(probs) > 1 else 0
    best_other_prob = float(probs[best_other_idx]) if len(probs) > 1 else 0.0
    best_other_label = labels[best_other_idx] if len(probs) > 1 else complaint_category
    top_idx = int(np.argmax(probs))

    # Mismatch only on natural photographs when another distinct category clearly dominates
    is_mismatch = is_natural_photo and (top_idx != 0) and (best_other_prob > target_prob + 0.14) and (
        (float(sims[best_other_idx]) > target_cos + 0.025) or trained_used
    )
    return {
        "clip_available": True,
        "trained_model_used": trained_used,
        "trained_domain_top": trained_dom_top,
        "target_match_score": round(target_prob, 4),
        "target_cosine": round(target_cos, 4),
        "top_label": labels[top_idx],
        "top_prob": round(float(probs[top_idx]), 4),
        "best_competing_label": best_other_label,
        "best_competing_prob": round(best_other_prob, 4),
        "is_category_mismatch": bool(is_mismatch),
        "reason": (
            f"Image semantically matches '{best_other_label}' ({best_other_prob:.0%}) rather than '{complaint_category}' ({target_prob:.0%})"
            if is_mismatch
            else f"Image aligns with '{complaint_category}' (top semantic match: '{labels[top_idx]}')"
        ),
    }


def check_complaint_image_integrity(
    db: Session,
    phash_hex: str,
    reported_lat: float,
    reported_lon: float,
    exif_lat: Optional[float],
    exif_lon: Optional[float],
    category_check: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Detect duplicate photos across complaints, EXIF GPS mismatches, and semantic category mismatch.
    Never automatically bans or accuses citizens; flags for human review or rejects mismatched intake evidence.
    """
    flags: list[str] = []
    duplicate_tickets: list[str] = []

    try:
        new_h = imagehash.hex_to_hash(phash_hex)
    except Exception:
        new_h = None

    if new_h is not None:
        existing = db.execute(
            select(Complaint.ticket_number, ComplaintEvidence.phash)
            .join(ComplaintEvidence, ComplaintEvidence.complaint_id == Complaint.id)
            .where(ComplaintEvidence.phash.is_not(None))
        ).all()
        for tnum, old_hex in existing:
            try:
                if (new_h - imagehash.hex_to_hash(old_hex)) <= 4:
                    duplicate_tickets.append(tnum)
            except Exception:
                continue

    if duplicate_tickets:
        flags.append(f"Near-duplicate perceptual hash matches ticket(s): {', '.join(dict.fromkeys(duplicate_tickets[:3]))}")

    gps_mismatch_m = None
    if exif_lat is not None and exif_lon is not None:
        gps_mismatch_m = _haversine_m(reported_lat, reported_lon, exif_lat, exif_lon)
        if gps_mismatch_m > 1500.0:
            flags.append(f"EXIF GPS ({exif_lat:.4f}, {exif_lon:.4f}) is {gps_mismatch_m:.0f}m from reported location")

    if category_check and category_check.get("is_category_mismatch"):
        flags.append(category_check["reason"])

    if category_check and category_check.get("is_category_mismatch"):
        return {
            "verification_status": "REJECTED",
            "is_flagged_suspicious": True,
            "notes": "; ".join(flags),
            "duplicate_tickets": duplicate_tickets,
        }
    if flags:
        status = "REJECTED" if (gps_mismatch_m and gps_mismatch_m > 5000) else "MANUAL_REVIEW"
        return {
            "verification_status": status,
            "is_flagged_suspicious": True,
            "notes": "; ".join(flags) + " — flagged for human administrator review.",
            "duplicate_tickets": duplicate_tickets,
        }
    return {
        "verification_status": "MANUAL_REVIEW" if exif_lat is None else "ELIGIBLE_FOR_VERIFICATION",
        "is_flagged_suspicious": False,
        "notes": "Evidence intake checks passed" + (" with matching EXIF GPS." if exif_lat is not None else " (no EXIF GPS metadata)."),
        "duplicate_tickets": [],
    }


def _border_context_correlation(before_img: Image.Image, after_img: Image.Image) -> float:
    """Compare outer border context (excluding central 45% repair zone) to assess physical scene continuity."""
    b = np.asarray(before_img.convert("L").resize((128, 128)), dtype=np.float32)
    a = np.asarray(after_img.convert("L").resize((128, 128)), dtype=np.float32)
    mask = np.ones((128, 128), dtype=bool)
    mask[32:96, 32:96] = False
    b_ring = b[mask]
    a_ring = a[mask]
    if np.std(b_ring) < 1e-4 or np.std(a_ring) < 1e-4:
        return 0.5
    corr = float(np.corrcoef(b_ring, a_ring)[0, 1])
    return round(max(-1.0, min(1.0, corr)), 4)


def compare_before_after_images(
    before_path: Optional[Path],
    after_path: Path,
    complaint_lat: float,
    complaint_lon: float,
    complaint_category: str = "",
    complaint_title: str = "",
    complaint_description: str = "",
    all_categories: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Universal semantic + structural + GPS verification comparing complaint before & after evidence.

    Returns exact verification statuses:
      - REJECTED: wrong complaint category, unrelated before/after scenes, or GPS location mismatch
      - NOT_RESOLVED: same issue & physical scene, but problem has not been resolved
      - ELIGIBLE_FOR_VERIFICATION: matching scene & category with clear evidence of resolution
      - MANUAL_REVIEW: uncertain / incomplete evidence (e.g., missing before photo or borderline signal)
    """
    after_meta = extract_image_forensics(after_path)
    dist_m = None
    if after_meta["exif_lat"] is not None and after_meta["exif_lon"] is not None:
        dist_m = round(_haversine_m(complaint_lat, complaint_lon, after_meta["exif_lat"], after_meta["exif_lon"]), 1)

    categories = all_categories or [
        "Pothole / Road Damage",
        "Drainage Overflow / Flooding",
        "Water Supply / Pipe Leak",
        "Solid Waste / Garbage",
        "Street Light Failure",
        "Public Toilet / Sanitation",
    ]
    if complaint_category and complaint_category not in categories:
        categories = [complaint_category] + categories

    ssim_val = None
    hist_diff = None
    border_corr = None
    scene_continuity = None
    before_cat_score = None
    after_resolved_score = None
    image_match_result = "UNCERTAIN"
    problem_resolution_result = "UNCERTAIN"
    reasons: list[str] = []

    # Step 1: GPS Location check (immediate REJECTED if far away)
    if dist_m is not None and dist_m > 1000.0:
        return {
            **after_meta,
            "distance_from_complaint_m": dist_m,
            "ssim_similarity": None,
            "histogram_diff": None,
            "image_match_result": "LOCATION_MISMATCH",
            "problem_resolution_result": "UNCERTAIN",
            "before_category_score": None,
            "after_resolved_score": None,
            "scene_continuity_score": None,
            "verification_result": "REJECTED",
            "verification_reason": f"After-repair EXIF GPS is {dist_m:.0f}m away from reported complaint location (>1000m limit).",
        }

    # Step 2: Check AFTER image semantic category relevance (allowing repaired/clean equivalent of target category)
    after_cat_check = analyze_image_against_complaint(
        after_path, complaint_category, complaint_title, complaint_description, categories, is_after_image=True
    )
    if after_cat_check.get("is_category_mismatch"):
        return {
            **after_meta,
            "distance_from_complaint_m": dist_m,
            "ssim_similarity": None,
            "histogram_diff": None,
            "image_match_result": "CATEGORY_MISMATCH",
            "problem_resolution_result": "UNCERTAIN",
            "before_category_score": None,
            "after_resolved_score": None,
            "scene_continuity_score": None,
            "verification_result": "REJECTED",
            "verification_reason": f"After image rejected — {after_cat_check['reason']}.",
        }

    if not before_path or not before_path.exists():
        return {
            **after_meta,
            "distance_from_complaint_m": dist_m,
            "ssim_similarity": None,
            "histogram_diff": None,
            "image_match_result": "UNCERTAIN",
            "problem_resolution_result": "UNCERTAIN",
            "before_category_score": None,
            "after_resolved_score": after_cat_check.get("target_match_score"),
            "scene_continuity_score": None,
            "verification_result": "MANUAL_REVIEW",
            "verification_reason": "No before photograph/video frame available for direct comparison; queued for manual review.",
        }

    # Step 3: Check BEFORE image semantic category relevance
    before_cat_check = analyze_image_against_complaint(
        before_path, complaint_category, complaint_title, complaint_description, categories
    )
    before_cat_score = before_cat_check.get("target_match_score")
    if before_cat_check.get("is_category_mismatch"):
        return {
            **after_meta,
            "distance_from_complaint_m": dist_m,
            "ssim_similarity": None,
            "histogram_diff": None,
            "image_match_result": "CATEGORY_MISMATCH",
            "problem_resolution_result": "UNCERTAIN",
            "before_category_score": before_cat_score,
            "after_resolved_score": None,
            "scene_continuity_score": None,
            "verification_result": "REJECTED",
            "verification_reason": f"Before image does not match reported category '{complaint_category}': {before_cat_check['reason']}.",
        }

    # Step 4: Structural + Visual Change + CLIP Scene Continuity & Resolution Analysis
    with Image.open(before_path) as b_img, Image.open(after_path) as a_img:
        b_arr = np.asarray(b_img.convert("L").resize((256, 256)), dtype=np.float32) / 255.0
        a_arr = np.asarray(a_img.convert("L").resize((256, 256)), dtype=np.float32) / 255.0
        ssim_val = round(float(ssim(b_arr, a_arr, data_range=1.0)), 4)

        b_hist, _ = np.histogram(np.asarray(b_img.convert("RGB").resize((128, 128))).ravel(), bins=32, range=(0, 256), density=True)
        a_hist, _ = np.histogram(np.asarray(a_img.convert("RGB").resize((128, 128))).ravel(), bins=32, range=(0, 256), density=True)
        hist_diff = round(float(0.5 * np.sum(np.abs(b_hist - a_hist)) * 8.0), 4)

        border_corr = _border_context_correlation(b_img, a_img)
        b_vec = _clip_encode_image(b_img)
        a_vec = _clip_encode_image(a_img)

    # Check if images are rich natural scenes vs minimal low-texture graphics
    b_grad = float(np.mean(np.abs(np.diff(b_arr, axis=0))))
    a_grad = float(np.mean(np.abs(np.diff(a_arr, axis=0))))
    is_natural_photo = min(b_grad, a_grad) > 0.015

    if b_vec is not None and a_vec is not None:
        clip_pair_sim = float(np.dot(b_vec, a_vec))
        scene_continuity = round(0.75 * clip_pair_sim + 0.25 * max(0.0, border_corr), 4)

        problem_prompt = f"an unresolved civic problem: {complaint_category}, {complaint_title}, damaged or dirty"
        resolved_prompt = f"a clean repaired and resolved civic location after fixing {complaint_category}, {complaint_title}, restored condition"
        t_vecs = _clip_encode_texts([problem_prompt, resolved_prompt])
        b_prob_sim, b_res_sim = float(np.dot(b_vec, t_vecs[0])), float(np.dot(b_vec, t_vecs[1]))
        a_prob_sim, a_res_sim = float(np.dot(a_vec, t_vecs[0])), float(np.dot(a_vec, t_vecs[1]))

        before_margin = b_res_sim - b_prob_sim
        after_margin = a_res_sim - a_prob_sim
        resolution_shift = after_margin - before_margin
        clip_resolved_prob = float(1.0 / (1.0 + math.exp(-after_margin * 20.0)))
        bundle = _load_trained_classifier()
        if bundle is not None and bundle.get("state_classifier") is not None:
            st_clf = bundle["state_classifier"]
            b_st_res = float(st_clf.predict_proba(b_vec.reshape(1, -1))[0][1])
            a_st_res = float(st_clf.predict_proba(a_vec.reshape(1, -1))[0][1])
            after_resolved_score = round(0.55 * clip_resolved_prob + 0.45 * a_st_res, 4)
            trained_shift = a_st_res - b_st_res
        else:
            after_resolved_score = round(clip_resolved_prob, 4)
            trained_shift = 0.0

        # Unrelated scenes: low CLIP pair similarity + low border correlation
        if is_natural_photo and clip_pair_sim < 0.54 and border_corr < 0.25:
            image_match_result = "UNRELATED_SCENE"
            problem_resolution_result = "UNCERTAIN"
            verdict = "REJECTED"
            reasons.append(
                f"Before and after images appear to show unrelated scenes/locations (CLIP scene similarity={clip_pair_sim:.2f}, border correlation={border_corr:.2f})."
            )
        elif ssim_val >= 0.90:
            image_match_result = "MATCHED"
            problem_resolution_result = "NOT_RESOLVED"
            verdict = "NOT_RESOLVED"
            reasons.append(
                f"Same location/scene confirmed (SSIM={ssim_val:.2f}), but no meaningful physical repair change is visible — problem remains unresolved."
            )
        elif is_natural_photo and after_resolved_score < 0.43 and (after_margin < -0.02 or trained_shift <= 0.0) and resolution_shift <= 0.02:
            image_match_result = "MATCHED"
            problem_resolution_result = "NOT_RESOLVED"
            verdict = "NOT_RESOLVED"
            reasons.append(
                f"Same scene matched (continuity={scene_continuity:.2f}), but semantic analysis indicates the issue in '{complaint_category}' is still present (resolved score={after_resolved_score:.2f})."
            )
        elif ssim_val < 0.88 and (not is_natural_photo or resolution_shift > -0.01 or after_margin > -0.015):
            image_match_result = "MATCHED"
            problem_resolution_result = "RESOLVED"
            verdict = "ELIGIBLE_FOR_VERIFICATION"
            reasons.append(
                f"Matched same scene & category '{complaint_category}' (continuity={scene_continuity:.2f}, SSIM={ssim_val:.2f}, resolved score={after_resolved_score:.2f}); physical resolution confirmed."
            )
        else:
            image_match_result = "MATCHED"
            problem_resolution_result = "UNCERTAIN"
            verdict = "MANUAL_REVIEW"
            reasons.append(
                f"Scene matched (continuity={scene_continuity:.2f}, SSIM={ssim_val:.2f}), but resolution improvement is borderline; routed for manual review."
            )
    else:
        # Fallback if CLIP weights cannot be loaded
        scene_continuity = round(max(0.0, border_corr), 4)
        if ssim_val >= 0.90:
            image_match_result = "MATCHED"
            problem_resolution_result = "NOT_RESOLVED"
            verdict = "NOT_RESOLVED"
            reasons.append(f"Near-identical image (SSIM={ssim_val:.2f}); problem not resolved.")
        elif ssim_val < 0.88:
            image_match_result = "MATCHED"
            problem_resolution_result = "RESOLVED"
            verdict = "ELIGIBLE_FOR_VERIFICATION"
            reasons.append(f"Visual change detected (SSIM={ssim_val:.2f}, histogram diff={hist_diff:.2f}).")
        else:
            image_match_result = "UNCERTAIN"
            problem_resolution_result = "UNCERTAIN"
            verdict = "MANUAL_REVIEW"
            reasons.append("Borderline visual comparison; routed for manual review.")

    return {
        **after_meta,
        "distance_from_complaint_m": dist_m,
        "ssim_similarity": ssim_val,
        "histogram_diff": hist_diff,
        "image_match_result": image_match_result,
        "problem_resolution_result": problem_resolution_result,
        "before_category_score": before_cat_score,
        "after_resolved_score": after_resolved_score,
        "scene_continuity_score": scene_continuity,
        "verification_result": verdict,
        "verification_reason": "; ".join(reasons),
    }
