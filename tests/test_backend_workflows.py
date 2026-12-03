"""End-to-end backend API & workflow tests for MakkalVoice against PostgreSQL + PostGIS."""
from __future__ import annotations

import io
import os
import secrets
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@127.0.0.1:5432/makkalvoice")

from app.main import app  # noqa: E402

client = TestClient(app)


def _make_test_image(color: tuple[int, int, int], text_label: str) -> bytes:
    img = Image.new("RGB", (320, 240), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 40, 220, 180], fill=(255 - color[0], 30, 30))
    draw.text((20, 20), text_label, fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def _admin_headers() -> dict[str, str]:
    r1 = client.post("/api/auth/admin/login-step1", json={
        "email": "admin@makkalvoice.ccmc.gov.in",
        "password": "Admin@2026",
    })
    assert r1.status_code == 200, r1.text
    otp = r1.json()["demo_otp_preview"]
    r2 = client.post("/api/auth/admin/login-step2", json={
        "email": "admin@makkalvoice.ccmc.gov.in",
        "otp_code": otp,
    })
    assert r2.status_code == 200, r2.text
    return {"Authorization": f"Bearer {r2.json()['access_token']}"}


def _worker_headers(worker_code: str = "WRK-RDS-01") -> dict[str, str]:
    r = client.post("/api/auth/worker/login", json={
        "worker_code": worker_code,
        "password": "Worker@2026",
    })
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_health_and_real_coimbatore_gis():
    h = client.get("/api/health")
    assert h.status_code == 200
    assert "MakkalVoice" in h.json()["product"]

    wards = client.get("/api/gis/wards")
    assert wards.status_code == 200
    assert len(wards.json()["features"]) == 100

    roads = client.get("/api/gis/roads?limit=50")
    assert roads.status_code == 200
    assert len(roads.json()["features"]) == 50

    graph = client.get("/api/gis/ownership-graph")
    assert graph.status_code == 200
    assert graph.json()["node_count"] > 0

    ds = client.get("/api/gis/datasets-status")
    assert ds.status_code == 200
    assert ds.json()["database_counts"]["wards_real"] == 100
    assert ds.json()["database_counts"]["rainfall_days_real"] == 1826


def test_public_registration_rbac_and_full_lifecycle():
    anon_client = TestClient(app)
    assert anon_client.get("/api/admin/overview").status_code == 401

    phone = f"+9198423{secrets.randbelow(90000)+10000}"
    otp_req = client.post("/api/auth/otp/request", json={"identifier": phone, "purpose": "PUBLIC_LOGIN"})
    assert otp_req.status_code == 200
    otp = otp_req.json()["demo_otp_preview"]

    reg = client.post("/api/auth/public/register", json={
        "full_name": "Test Citizen Coimbatore",
        "phone": phone,
        "otp_code": otp,
        "preferred_lang": "ta",
        "ward_number": 23,
    })
    assert reg.status_code == 200, reg.text
    pub_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # RBAC check: public cannot access admin endpoints
    assert client.get("/api/admin/overview", headers=pub_headers).status_code == 403

    # Submit complaint with photo & Coimbatore coordinates (Ward 23 Peelamedu)
    before_bytes = _make_test_image((60, 60, 60), "Pothole Before Test")
    create_r = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Pothole / Road Damage",
            "title": "Test road pothole near Peelamedu",
            "description": "Deep road pothole blocking two-wheelers near Peelamedu junction",
            "latitude": "11.0285",
            "longitude": "77.0125",
            "language": "en",
            "severity": "HIGH",
            "consent_given": "true",
        },
        files={"photo": ("pothole_before.jpg", before_bytes, "image/jpeg")},
    )
    assert create_r.status_code == 201, create_r.text
    comp = create_r.json()
    cid = comp["id"]
    assert comp["ward_number"] is not None
    assert comp["ownership_analysis"]["recommended_department"]["department_code"]

    # Duplicate image upload flags suspicious for human review (never auto-bans)
    dup_r = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Pothole / Road Damage",
            "title": "Duplicate image test",
            "description": "Testing duplicate photo hash detection",
            "latitude": "11.0290",
            "longitude": "77.0130",
            "consent_given": "true",
        },
        files={"photo": ("pothole_dup.jpg", before_bytes, "image/jpeg")},
    )
    assert dup_r.status_code == 201
    assert dup_r.json()["is_flagged_suspicious"] is True

    # Worker RBAC & Ping-Pong Detection (>2 transfers)
    wrk_headers = _worker_headers("WRK-RDS-01")
    assert client.get("/api/admin/overview", headers=wrk_headers).status_code == 403

    depts = client.get("/api/gis/departments").json()
    swd_id = next(d["id"] for d in depts if d["code"] == "CCMC_SWD")
    rds_id = next(d["id"] for d in depts if d["code"] == "CCMC_ROADS")

    for i in range(3):
        tr = client.post(
            f"/api/complaints/{cid}/worker-action",
            headers=wrk_headers,
            json={
                "action_type": "TRANSFER" if i < 2 else "REJECTION",
                "to_department_id": swd_id if i % 2 == 0 else rds_id,
                "reason": f"Jurisdiction transfer check #{i+1} along drain corridor",
            },
        )
        assert tr.status_code == 200, tr.text
    assert tr.json()["is_ping_pong_flagged"] is True

    # Admin 2FA resolves ownership dispute
    adm_headers = _admin_headers()
    disputes = client.get("/api/admin/disputes?status=OPEN", headers=adm_headers).json()
    target_d = next((d for d in disputes if d["complaint_id"] == cid), None)
    assert target_d is not None

    res_d = client.post(
        f"/api/admin/disputes/{target_d['id']}/resolve",
        headers=adm_headers,
        json={
            "decision": "APPROVED",
            "admin_decision_note": "Approved AI recommendation after reviewing nearby road asset",
        },
    )
    assert res_d.status_code == 200, res_d.text

    # Multi-department assignment: add supporting dept, verify cannot close before supporting finishes
    multi = client.post(
        f"/api/complaints/{cid}/assign",
        headers=adm_headers,
        json={
            "lead_department_id": rds_id,
            "lead_subtask": "Patch bitumen pothole",
            "supporting_departments": [
                {"department_id": swd_id, "role_type": "SUPPORTING", "subtask_title": "Clear side drain"}
            ],
        },
    )
    assert multi.status_code == 200

    # Lead worker uploads distinct after-repair image
    after_bytes = _make_test_image((200, 210, 200), "Repaired Smooth Surface")
    proof_r = client.post(
        f"/api/complaints/{cid}/repair-proof",
        headers=wrk_headers,
        data={"notes": "Bitumen patch completed"},
        files={"after_photo": ("repaired.jpg", after_bytes, "image/jpeg")},
    )
    assert proof_r.status_code == 200, proof_r.text
    assert proof_r.json()["verification"]["verification_result"] == "ELIGIBLE_FOR_VERIFICATION"

    # Supporting subtask still incomplete -> citizen confirmation should return 400
    early_conf = client.post(
        f"/api/complaints/{cid}/confirm",
        headers=pub_headers,
        json={"confirmed": True, "rating": 5, "feedback": "Looks fixed"},
    )
    assert early_conf.status_code == 400

    # Supporting worker completes their subtask
    swd_headers = _worker_headers("WRK-SWD-01")
    proof_swd = client.post(
        f"/api/complaints/{cid}/repair-proof",
        headers=swd_headers,
        data={"notes": "Side drain cleared"},
        files={"after_photo": ("drain_cleared.jpg", after_bytes, "image/jpeg")},
    )
    assert proof_swd.status_code == 200
    assert proof_swd.json()["all_subtasks_completed"] is True

    # Now citizen confirmation succeeds -> VERIFIED_CLOSED
    final_conf = client.post(
        f"/api/complaints/{cid}/confirm",
        headers=pub_headers,
        json={"confirmed": True, "rating": 5, "feedback": "Both road and drain fixed"},
    )
    assert final_conf.status_code == 200
    assert final_conf.json()["status"] == "VERIFIED_CLOSED"


def test_citizen_sla_and_citizen_before_after_verification():
    phone = f"+9198424{secrets.randbelow(90000)+10000}"
    otp = client.post("/api/auth/otp/request", json={"identifier": phone, "purpose": "PUBLIC_LOGIN"}).json()["demo_otp_preview"]
    reg = client.post("/api/auth/public/register", json={
        "full_name": "Citizen Before After Tester",
        "phone": phone,
        "otp_code": otp,
        "preferred_lang": "en",
        "ward_number": 45,
    })
    assert reg.status_code == 200
    pub_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    before_bytes = _make_test_image((50, 50, 50), "Citizen Before Photo")
    create_r = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Solid Waste / Garbage",
            "title": "Garbage dump at Cross Cut Rd",
            "description": "Overflowing waste heap near Cross Cut Road corner",
            "latitude": "11.0185",
            "longitude": "76.9685",
            "consent_given": "true",
        },
        files={"photo": ("before.jpg", before_bytes, "image/jpeg")},
    )
    assert create_r.status_code == 201
    comp = create_r.json()
    cid = comp["id"]
    assert comp["expected_resolution_hours"] >= 24
    assert comp["expected_resolution_at"] is not None

    # Citizen uploads their own After photo and verifies it
    after_bytes = _make_test_image((215, 225, 210), "Citizen After Clean Photo")
    after_r = client.post(
        f"/api/complaints/{cid}/citizen-after-proof",
        headers=pub_headers,
        data={"notes": "Area cleared, verified by citizen"},
        files={"after_photo": ("after.jpg", after_bytes, "image/jpeg")},
    )
    assert after_r.status_code == 200, after_r.text
    assert after_r.json()["verification"]["verification_result"] == "ELIGIBLE_FOR_VERIFICATION"

    detail = client.get(f"/api/complaints/{cid}", headers=pub_headers).json()
    assert detail["repair_proofs"][0]["submitted_by_role"] == "PUBLIC"
    assert detail["expected_resolution_hours"] >= 24
    assert all(f"/complaints/{cid}/" in ev["file_url"] for ev in detail["evidence"])

    conf = client.post(
        f"/api/complaints/{cid}/confirm",
        headers=pub_headers,
        json={"confirmed": True, "rating": 5, "feedback": "Verified with my before/after photos"},
    )
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "VERIFIED_CLOSED"


def test_cross_complaint_isolation_and_semantic_rejection():
    """Test real photos across multiple categories, cross-complaint isolation, unresolved, and mismatched evidence."""
    phone = f"+9198425{secrets.randbelow(90000)+10000}"
    otp = client.post("/api/auth/otp/request", json={"identifier": phone, "purpose": "PUBLIC_LOGIN"}).json()["demo_otp_preview"]
    reg = client.post("/api/auth/public/register", json={
        "full_name": "Semantic Verification Tester",
        "phone": phone,
        "otp_code": otp,
        "preferred_lang": "en",
        "ward_number": 23,
    })
    assert reg.status_code == 200
    pub_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    wrk_headers = _worker_headers("WRK-RDS-01")

    samples_root = ROOT / "data" / "raw" / "existing_downloads" / "mendeley_zndzygc3p3" / "samples"
    pothole_img = next((samples_root / "class_c_1004").glob("*.jpg")).read_bytes()
    clean_img = next((samples_root / "class_d_713").glob("*.jpg")).read_bytes()
    garbage_img = (samples_root / "garbage_yes_or_pothole" / "03_img (100).jpg").read_bytes()

    # 1. File Pothole complaint -> verify real pothole photo is accepted & strictly scoped to cid_a
    r_a = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Pothole / Road Damage",
            "title": "Deep road pothole on Avinashi Road",
            "description": "Large crater pothole on asphalt road damaging vehicles",
            "latitude": "11.0285",
            "longitude": "77.0125",
            "consent_given": "true",
        },
        files={"photo": ("pothole_real.jpg", pothole_img, "image/jpeg")},
    )
    assert r_a.status_code == 201
    cid_a = r_a.json()["id"]

    # 2. File Streetlight complaint with NO photo -> verify it does NOT borrow cid_a's pothole photo
    r_b = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Street Light Failure",
            "title": "Broken LED streetlight pole dark street",
            "description": "Streetlight lamp not working at night near junction",
            "latitude": "11.0210",
            "longitude": "76.9610",
            "consent_given": "true",
        },
    )
    assert r_b.status_code == 201
    cid_b = r_b.json()["id"]

    det_a = client.get(f"/api/complaints/{cid_a}", headers=pub_headers).json()
    det_b = client.get(f"/api/complaints/{cid_b}", headers=pub_headers).json()
    assert len(det_a["evidence"]) == 1
    assert f"/complaints/{cid_a}/" in det_a["evidence"][0]["file_url"]
    assert len(det_b["evidence"]) == 0
    assert det_b["media_urls"] == []

    # 3. Worker uploads same pothole photo as AFTER -> NOT_RESOLVED (and cannot VERIFIED_CLOSED)
    same_proof = client.post(
        f"/api/complaints/{cid_a}/repair-proof",
        headers=wrk_headers,
        data={"notes": "Unresolved test"},
        files={"after_photo": ("still_pothole.jpg", pothole_img, "image/jpeg")},
    )
    assert same_proof.status_code == 200
    assert same_proof.json()["verification"]["verification_result"] == "NOT_RESOLVED"
    assert same_proof.json()["verification"]["problem_resolution_result"] == "NOT_RESOLVED"
    assert client.post(f"/api/complaints/{cid_a}/confirm", headers=pub_headers, json={"confirmed": True, "rating": 5, "feedback": "try"}).status_code == 400

    # 4. Worker uploads completely unrelated garbage photo for Pothole -> REJECTED
    wrong_cat_proof = client.post(
        f"/api/complaints/{cid_a}/repair-proof",
        headers=wrk_headers,
        data={"notes": "Unrelated garbage photo test"},
        files={"after_photo": ("garbage_wrong.jpg", garbage_img, "image/jpeg")},
    )
    assert wrong_cat_proof.status_code == 200
    assert wrong_cat_proof.json()["verification"]["verification_result"] == "REJECTED"
    assert wrong_cat_proof.json()["verification"]["image_match_result"] in ("CATEGORY_MISMATCH", "UNRELATED_SCENE")
    assert client.post(f"/api/complaints/{cid_a}/confirm", headers=pub_headers, json={"confirmed": True, "rating": 5, "feedback": "try"}).status_code == 400

    # 5. Worker uploads after image for Streetlight with NO before photo -> MANUAL_REVIEW
    manual_proof = client.post(
        f"/api/complaints/{cid_b}/repair-proof",
        headers=wrk_headers,
        data={"notes": "No before photo uploaded"},
        files={"after_photo": ("clean.jpg", clean_img, "image/jpeg")},
    )
    assert manual_proof.status_code == 200
    assert manual_proof.json()["verification"]["verification_result"] in ("MANUAL_REVIEW", "REJECTED")

    # 6. Wrong complaint category at intake: uploading a pothole image for a Garbage complaint -> REJECTED at intake
    r_mismatch = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Solid Waste / Garbage",
            "title": "Garbage heap on street",
            "description": "Plastic waste and garbage pile on roadside",
            "latitude": "11.0190",
            "longitude": "76.9680",
            "consent_given": "true",
        },
        files={"photo": ("pothole_wrong_cat.jpg", pothole_img, "image/jpeg")},
    )
    assert r_mismatch.status_code == 201
    assert r_mismatch.json()["verification_status"] == "REJECTED"


def test_fake_complaint_plagiarism_strike_reduces_focus_and_shows_in_profile():
    phone = f"+9198425{secrets.randbelow(90000)+10000}"
    otp = client.post("/api/auth/otp/request", json={"identifier": phone, "purpose": "PUBLIC_LOGIN"}).json()["demo_otp_preview"]
    reg = client.post("/api/auth/public/register", json={
        "full_name": "Plagiarism Test Citizen",
        "phone": phone,
        "otp_code": otp,
        "preferred_lang": "en",
        "ward_number": 23,
    })
    assert reg.status_code == 200
    pub_headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    assert reg.json()["user"]["plagiarism_strikes"] == 0
    assert reg.json()["user"]["focus_priority_score"] == 1.0

    # Citizen submits a fake/flagged complaint
    fake_img = _make_test_image((90, 90, 90), "Fake Report Photo")
    c_fake = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Pothole / Road Damage",
            "title": "Test road pothole fake report",
            "description": "Submitting an unverifiable fake complaint for plagiarism test",
            "latitude": "11.0280",
            "longitude": "77.0120",
            "severity": "CRITICAL",
            "consent_given": "true",
        },
        files={"photo": ("fake.jpg", fake_img, "image/jpeg")},
    )
    assert c_fake.status_code == 201
    fake_id = c_fake.json()["id"]
    assert c_fake.json()["priority_weight"] == 1.0

    # Admin Officer marks the complaint as FAKE_PLAGIARISM
    adm_headers = _admin_headers()
    rev = client.post(
        f"/api/admin/complaints/{fake_id}/review",
        headers=adm_headers,
        params={"verdict": "FAKE_PLAGIARISM", "note": "Verified fabricated complaint"},
    )
    assert rev.status_code == 200, rev.text
    rj = rev.json()
    assert rj["status"] == "CLOSED_REJECTED"
    assert rj["is_marked_fake_plagiarism"] is True
    assert rj["citizen_plagiarism_strikes"] == 1
    assert rj["citizen_focus_priority_score"] == 0.65

    # Citizen profile (/api/auth/me) reflects plagiarism strike and reduced focus priority
    me = client.get("/api/auth/me", headers=pub_headers)
    assert me.status_code == 200
    assert me.json()["plagiarism_strikes"] == 1
    assert me.json()["focus_priority_score"] == 0.65
    assert "Verified fabricated complaint" in (me.json()["plagiarism_note"] or "")

    # Subsequent complaint submitted by same citizen receives reduced focus priority & capped severity
    c_next = client.post(
        "/api/complaints",
        headers=pub_headers,
        data={
            "category": "Pothole / Road Damage",
            "title": "Test road pothole follow-up",
            "description": "Future complaint after plagiarism strike",
            "latitude": "11.0282",
            "longitude": "77.0122",
            "severity": "CRITICAL",
            "consent_given": "true",
        },
    )
    assert c_next.status_code == 201
    nxt = c_next.json()
    assert nxt["priority_weight"] == 0.65
    assert nxt["severity"] == "MEDIUM"
    assert "Reduced triage focus: 65%" in nxt["verification_notes"]


@pytest.fixture(scope="module", autouse=True)
def _cleanup_synthetic_test_tickets():
    yield
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.fix_existing_complaint_evidence import main as cleanup_and_restore
    cleanup_and_restore()


def test_admin_analytics_clustering_budget_predictive_and_export():
    adm = _admin_headers()

    cl = client.post("/api/admin/clusters/run", headers=adm)
    assert cl.status_code == 200
    assert cl.json()["clusters_generated"] >= 1

    sim = client.post("/api/admin/budget/simulate", headers=adm, json={
        "total_budget_inr": 200000,
        "prioritize_by": "impact_per_rupee",
    })
    assert sim.status_code == 200
    assert sim.json()["allocated_inr"] <= 200000
    assert sim.json()["complaints_potentially_addressed"] >= 1

    pred = client.get("/api/admin/predictive-analysis", headers=adm)
    assert pred.status_code == 200
    assert len(pred.json()["ward_risks"]) == 100

    audit = client.get("/api/admin/fraud-equity-audit", headers=adm)
    assert audit.status_code == 200
    assert "service_inequality_ratio" in audit.json()

    hm = client.get("/api/admin/heatmap", headers=adm)
    assert hm.status_code == 200
    assert hm.json()["count"] >= 40

    csv_r = client.get("/api/admin/export/complaints.csv", headers=adm)
    assert csv_r.status_code == 200
    assert "MV-CBE-2026-" in csv_r.text
