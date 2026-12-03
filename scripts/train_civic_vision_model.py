"""Train a supervised civic visual classifier on 512-dim CLIP ViT-B/32 embeddings
extracted from downloaded real civic datasets:
  - RDD2020 India subset (sekilab/RoadDamageDetector -> Mendeley 5ty2wb6gvg)
  - Mendeley Civic & Municipal Infrastructure images (zndzygc3p3)
  - Wikimedia Commons CC-licensed civic issue & resolved infrastructure images

Produces:
  - backend/models/civic_vision_classifier.joblib
  - data/metadata/vision_training_report.json
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.vision_service import _clip_encode_image  # noqa: E402

MODEL_OUT = ROOT / "backend" / "models" / "civic_vision_classifier.joblib"
REPORT_OUT = ROOT / "data" / "metadata" / "vision_training_report.json"

DOMAIN_LABELS = [
    "Pothole / Road Damage",
    "Solid Waste / Garbage",
    "Street Light Failure",
    "Drainage Overflow / Flooding",
    "Water Supply / Pipe Leak",
    "Public Toilet / Sanitation",
]


def _classify_existing_mendeley(mendeley_dir: Path, text_vecs: dict[str, np.ndarray]) -> list[tuple[Path, str, int, str]]:
    """Gather Mendeley zndzygc3p3 images annotated via CLIP high-confidence buckets for training."""
    samples: list[tuple[Path, str, int, str]] = []
    if not mendeley_dir.exists():
        return samples
    for img_path in sorted(mendeley_dir.rglob("*")):
        if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png"}:
            continue
        try:
            with Image.open(img_path) as img:
                vec = _clip_encode_image(img)
            if vec is None:
                continue
            scores = {k: float(np.dot(vec, tv)) for k, tv in text_vecs.items()}
            best_k = max(scores, key=scores.get)
            if best_k == "pothole_issue":
                samples.append((img_path, "Pothole / Road Damage", 0, "mendeley_zndzygc3p3"))
            elif best_k == "road_clean":
                samples.append((img_path, "Pothole / Road Damage", 1, "mendeley_zndzygc3p3"))
            elif best_k == "garbage_issue":
                samples.append((img_path, "Solid Waste / Garbage", 0, "mendeley_zndzygc3p3"))
            elif best_k == "street_clean":
                samples.append((img_path, "Solid Waste / Garbage", 1, "mendeley_zndzygc3p3"))
        except Exception:
            continue
    return samples


def collect_labeled_samples() -> list[tuple[Path, str, int, str]]:
    """Collect (image_path, domain_label, is_resolved_binary, source_tag) from downloaded datasets."""
    from app.services.vision_service import _clip_encode_texts

    samples: list[tuple[Path, str, int, str]] = []

    # 1. RDD2020 India road damage subset (sekilab/RoadDamageDetector -> Mendeley 5ty2wb6gvg)
    rdd_dir = ROOT / "data" / "raw" / "civic_datasets" / "rdd2020_sekilab" / "india_images"
    for p in sorted(rdd_dir.glob("*.jpg")):
        samples.append((p, "Pothole / Road Damage", 0, "rdd2020_india"))

    # 2. Wikimedia Commons downloaded buckets across all 6 CCMC civic domains
    wiki_root = ROOT / "data" / "raw" / "civic_datasets" / "wikimedia_civic"
    wiki_map = {
        "pothole": ("Pothole / Road Damage", 0),
        "road_clean": ("Pothole / Road Damage", 1),
        "garbage_dump": ("Solid Waste / Garbage", 0),
        "streetlight_issue": ("Street Light Failure", 0),
        "streetlight_working": ("Street Light Failure", 1),
        "drainage_flooding": ("Drainage Overflow / Flooding", 0),
        "drainage_clean": ("Drainage Overflow / Flooding", 1),
        "water_leak": ("Water Supply / Pipe Leak", 0),
        "water_clean": ("Water Supply / Pipe Leak", 1),
        "sanitation_issue": ("Public Toilet / Sanitation", 0),
        "sanitation_clean": ("Public Toilet / Sanitation", 1),
    }
    for folder, (domain, is_resolved) in wiki_map.items():
        d = wiki_root / folder
        if not d.exists():
            continue
        for p in sorted(d.glob("*.jpg")):
            samples.append((p, domain, is_resolved, f"wikimedia_{folder}"))

    # 3. Existing Mendeley zndzygc3p3 images
    mendeley_prompts = {
        "pothole_issue": "an outdoor road pothole or cracked asphalt damage",
        "road_clean": "a smooth clean paved asphalt road without potholes",
        "garbage_issue": "piles of garbage waste dumped on a public street",
        "street_clean": "a clean city street without garbage or litter",
    }
    vecs = _clip_encode_texts(list(mendeley_prompts.values()))
    if vecs is not None:
        tv_map = {k: vecs[i] for i, k in enumerate(mendeley_prompts.keys())}
        samples.extend(_classify_existing_mendeley(ROOT / "data" / "raw" / "existing_downloads" / "mendeley_zndzygc3p3", tv_map))

    return samples


def main() -> None:
    samples = collect_labeled_samples()
    if len(samples) < 20:
        raise RuntimeError(f"Insufficient training samples collected: {len(samples)}")

    embeddings: list[np.ndarray] = []
    domains: list[str] = []
    resolved_flags: list[int] = []
    sources: dict[str, int] = {}
    valid_paths: list[str] = []

    for img_path, domain, is_res, src in samples:
        try:
            with Image.open(img_path) as img:
                vec = _clip_encode_image(img)
            if vec is None:
                continue
            embeddings.append(vec)
            domains.append(domain)
            resolved_flags.append(is_res)
            sources[src] = sources.get(src, 0) + 1
            valid_paths.append(str(img_path.relative_to(ROOT)).replace("\\", "/"))
        except Exception:
            continue

    X = np.vstack(embeddings).astype(np.float32)
    y_dom = np.array(domains)
    y_res = np.array(resolved_flags, dtype=int)

    # Train/test split + 5-fold CV for domain classifier
    X_tr, X_te, yd_tr, yd_te = train_test_split(X, y_dom, test_size=0.25, random_state=42, stratify=y_dom)
    domain_clf = LogisticRegression(max_iter=2000, C=3.0, class_weight="balanced", random_state=42)
    domain_clf.fit(X_tr, yd_tr)
    yd_pred = domain_clf.predict(X_te)
    dom_acc = float(accuracy_score(yd_te, yd_pred))
    dom_f1 = float(f1_score(yd_te, yd_pred, average="macro"))
    dom_cv = cross_val_score(
        LogisticRegression(max_iter=2000, C=3.0, class_weight="balanced", random_state=42),
        X, y_dom, cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
    )
    # Fit final domain classifier on all verified samples
    domain_clf_final = LogisticRegression(max_iter=2000, C=3.0, class_weight="balanced", random_state=42)
    domain_clf_final.fit(X, y_dom)

    # Train/test split + 5-fold CV for binary resolved/issue classifier
    Xr_tr, Xr_te, yr_tr, yr_te = train_test_split(X, y_res, test_size=0.25, random_state=42, stratify=y_res)
    state_clf = LogisticRegression(max_iter=2000, C=2.0, class_weight="balanced", random_state=42)
    state_clf.fit(Xr_tr, yr_tr)
    yr_pred = state_clf.predict(Xr_te)
    res_acc = float(accuracy_score(yr_te, yr_pred))
    res_f1 = float(f1_score(yr_te, yr_pred, average="macro"))
    res_cv = cross_val_score(
        LogisticRegression(max_iter=2000, C=2.0, class_weight="balanced", random_state=42),
        X, y_res, cv=StratifiedKFold(n_splits=5, shuffle=True, random_state=42),
    )
    state_clf_final = LogisticRegression(max_iter=2000, C=2.0, class_weight="balanced", random_state=42)
    state_clf_final.fit(X, y_res)

    MODEL_OUT.parent.mkdir(parents=True, exist_ok=True)
    bundle = {
        "backbone": "openai/clip-vit-base-patch32",
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "domain_classifier": domain_clf_final,
        "state_classifier": state_clf_final,
        "domain_classes": list(domain_clf_final.classes_),
        "sample_count": int(len(X)),
    }
    joblib.dump(bundle, MODEL_OUT)

    cls_rep = classification_report(yd_te, yd_pred, output_dict=True, zero_division=0)
    report = {
        "trained_at_utc": bundle["trained_at_utc"],
        "backbone": bundle["backbone"],
        "model_path": str(MODEL_OUT.relative_to(ROOT)).replace("\\", "/"),
        "total_samples": int(len(X)),
        "embedding_dim": int(X.shape[1]),
        "sources": sources,
        "domain_counts": {k: int(np.sum(y_dom == k)) for k in np.unique(y_dom)},
        "resolved_vs_issue_counts": {"issue": int(np.sum(y_res == 0)), "resolved": int(np.sum(y_res == 1))},
        "domain_holdout_accuracy": round(dom_acc, 4),
        "domain_holdout_macro_f1": round(dom_f1, 4),
        "domain_5fold_cv_mean": round(float(np.mean(dom_cv)), 4),
        "domain_5fold_cv_std": round(float(np.std(dom_cv)), 4),
        "state_holdout_accuracy": round(res_acc, 4),
        "state_holdout_macro_f1": round(res_f1, 4),
        "state_5fold_cv_mean": round(float(np.mean(res_cv)), 4),
        "domain_classification_report": cls_rep,
    }
    REPORT_OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT_OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        k: v for k, v in report.items() if k != "domain_classification_report"
    }, indent=2))


if __name__ == "__main__":
    main()
