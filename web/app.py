"""
AutoForensic AI — Enterprise Web Dashboard Backend (FastAPI)
============================================================
Provides REST API endpoints and static file serving for the
Digital Media Forensics & AI Vehicle Damage Assessment Dashboard.
"""

import os
import sys
import time
import uuid
import logging
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from datetime import datetime
from pydantic import BaseModel, Field, ValidationError
from zoneinfo import ZoneInfo

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from forensics.pipeline import ForensicPipeline, ForensicVerdict
from forensics.cost_estimator import RepairCostEstimator, DamageItem
from forensics.damage_detector import DamageDetector
from forensics.depth_estimator import DepthEstimator
from forensics.cost_engine import ActuarialCostEngine
from forensics.pricing_schemas import (
    ClaimCostEstimateResponse,
    ClaimCostEstimateRequest,
    DamageItemInput,
    PartPriceLookupRequest,
    VehicleProfile,
)
from forensics.pricing_service import PricingOrchestrator, infer_vehicle_make_model
from web.auth import agent_auth_lifespan, register_agent_auth

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("autoforensic.web")
IST = ZoneInfo("Asia/Kolkata")


def _now_ist() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def _risk_flag_details(risk_flags: list, forensic_details: Optional[dict] = None) -> list:
    """Pair every forensic flag with its observed, human-readable trigger reason."""
    forensic_details = forensic_details or {}
    source_by_prefix = {
        "FILE": forensic_details.get("file_validator") or {},
        "EXIF": forensic_details.get("exif_analysis") or {},
        "ELA": forensic_details.get("ela_analysis") or {},
        "AI": forensic_details.get("ai_detection") or {},
    }
    details = []
    for raw_flag in risk_flags or []:
        flag = str(raw_flag).strip()
        if not flag:
            continue

        code, separator, reason = flag.partition(":")
        reason = reason.strip() if separator else ""
        prefix = code.split("_", 1)[0].split("-", 1)[0]
        source = source_by_prefix.get(prefix, {})
        if not reason:
            if prefix == "FILE":
                reason = source.get("rejection_reason") or "; ".join(source.get("warnings") or [])
            if not reason:
                findings = source.get("risk_flags") or []
                reason = next(
                    (str(finding).partition(":")[2].strip() or str(finding)
                     for finding in findings if str(finding).strip()),
                    "",
                )
        if not reason and code == "DUPLICATE_CLAIM":
            duplicate = forensic_details.get("duplicate_check") or {}
            reason = (
                f"Perceptual hash matched {duplicate.get('match_source') or 'a registered image'} "
                f"at Hamming distance {duplicate.get('hamming_distance', 'unavailable')}."
            )
        if not reason:
            humanized_code = code.replace("_", " ").replace("-", " ").lower()
            reason = f"The forensic result reported {humanized_code}."
        details.append({"flag": flag, "reason": reason})
    return details

# Paths
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
ARTIFACTS_DIR = STATIC_DIR / "artifacts"
TEMPLATES_DIR = BASE_DIR / "templates"

STATIC_DIR.mkdir(parents=True, exist_ok=True)
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

# Initialize application
app = FastAPI(
    title="AutoForensic AI Dashboard",
    description="Automated Vehicle Damage Assessment & Digital Media Forensics Engine",
    version="2.0.0",
    lifespan=agent_auth_lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Development No-Cache Middleware for Static Assets & HTML
@app.middleware("http")
async def add_no_cache_headers(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
    return response


register_agent_auth(app)


# Initialize Forensic Pipeline & Cost Estimator
pipeline = ForensicPipeline(
    output_dir=ARTIFACTS_DIR,
    save_artifacts=True,
)
cost_estimator = RepairCostEstimator()
pricing_orchestrator = PricingOrchestrator()
actuarial_cost_engine = ActuarialCostEngine(pricing_orchestrator)

# ── ML Model Inference Engines (loaded lazily on first use) ──
damage_detector = DamageDetector(
    model_path=str(PROJECT_ROOT / "Model" / "best.pt"),
    confidence_threshold=0.35,
)
depth_estimator = DepthEstimator(
    model_type="MiDaS_small",
    depth_scale=0.12,
)

# Session audit registry and vehicle claim objects
AUDIT_RECORDS = {}
VEHICLE_CLAIMS = {}

class CreateVehicleClaimRequest(BaseModel):
    customer_name: str
    policy_no: str
    contact: Optional[str] = ""
    vehicle_reg: str
    vehicle_model: str
    model_year: Optional[str] = ""
    vehicle_make: Optional[str] = ""
    vehicle_model_name: Optional[str] = ""
    vehicle_segment: Optional[
        Literal[
            "Hatchback",
            "Compact Sedan / Sub-4m SUV",
            "Mid-Size Sedan / SUV",
            "Premium SUV / MPV",
            "Luxury",
        ]
    ] = None
    engine_cc: Optional[int] = Field(default=None, gt=0, le=20000)
    vehicle_age_years: Optional[float] = Field(default=None, ge=0, le=100)
    has_zero_dep: bool = False
    current_ncb_percent: Literal[0, 20, 25, 35, 45, 50] = 0
    annual_od_premium_inr: Optional[float] = Field(default=None, ge=0)

HASH_REGISTRY = []

# Mount static files
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    """Serve the main AutoForensic AI dashboard."""
    index_file = TEMPLATES_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="Dashboard template not found")
    with open(index_file, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/api/demo-samples")
async def get_demo_samples():
    """Keep the legacy route available; demos are disabled until real examples exist."""
    return {"samples": []}


def _claim_vehicle_profile(claim_obj: dict) -> VehicleProfile:
    vehicle = claim_obj.get("vehicle") or {}
    full_name = str(vehicle.get("make_model") or "").strip()
    inferred_make, inferred_model = infer_vehicle_make_model(full_name)
    year_text = str(vehicle.get("year") or "").strip()
    year = int(year_text) if year_text.isdigit() else None
    return VehicleProfile(
        make=str(vehicle.get("make") or inferred_make or "Unspecified"),
        model=str(vehicle.get("model") or inferred_model or full_name or "Unspecified"),
        year=year,
        segment=vehicle.get("segment"),
        engine_cc=int(vehicle.get("engine_cc") or 1197),
        vehicle_age_years=vehicle.get("vehicle_age_years"),
        has_zero_dep=bool(vehicle.get("has_zero_dep", False)),
        current_ncb_percent=vehicle.get("current_ncb_percent", 0),
        annual_od_premium_inr=vehicle.get("annual_od_premium_inr"),
    )


@app.get("/api/v1/pricing/catalog/vehicles")
async def get_pricing_catalog():
    """Return real local catalog coverage plus supported segment/category choices."""
    return pricing_orchestrator.catalog_vehicles()


@app.post("/api/v1/pricing/lookup")
def lookup_part_price(request: PartPriceLookupRequest):
    """Resolve one part using the configured cache-aside pricing providers."""
    result = pricing_orchestrator.resolve_part_price(
        make=request.make,
        model=request.model,
        year=request.year,
        segment=request.segment,
        part_category=request.part_category,
    )
    response = result.to_dict()
    response["pricing_tier"] = result.price_source or "PRICE_UNAVAILABLE"
    response["cache_hit"] = result.cache_status == "HIT"
    return response


@app.post(
    "/api/v1/pricing/estimate",
    response_model=ClaimCostEstimateResponse,
)
def create_actuarial_estimate(request: ClaimCostEstimateRequest):
    """Return an itemized indicative repair estimate with an audit digest."""
    return actuarial_cost_engine.estimate(
        vehicle=request.vehicle,
        damages=request.damages,
        claim_id=request.claim_id,
    )


@app.post("/api/analyze")
async def analyze_claim_image(
    file: Optional[UploadFile] = File(None),
    demo_id: Optional[str] = Form(None),
):
    """
    Execute full forensic verification and preliminary repair cost reasoning
    on an uploaded vehicle damage image.
    """
    if not file:
        raise HTTPException(status_code=400, detail="Please upload an image file")

    claim_id = f"CLM-{int(time.time())}-{uuid.uuid4().hex[:6].upper()}"

    try:
        filename = file.filename or "upload"
        safe_filename = f"{claim_id}_{Path(filename).name.replace(' ', '_')}"
        dest_path = ARTIFACTS_DIR / safe_filename
        contents = await file.read()
        with open(dest_path, "wb") as f:
            f.write(contents)
        image_label = filename
        original_display_url = f"/static/artifacts/{safe_filename}"

        # ── 1. Execute Unified Forensic Security Pipeline ──
        report = pipeline.verify(
            str(dest_path),
            source_label=claim_id,
            check_duplicates=True,
            register_hash=False,
        )
        if report.overall_score >= 65:
            phash = (report.phash_result or {}).get("hash_hex")
            if phash:
                pipeline.phash_hasher.register_hash(phash, source=claim_id)

        # ── 2. Relative URLs for Artifacts ──
        ela_heatmap_url = None
        ela_composite_url = None
        ai_heatmap_url = None

        if report.ela_heatmap_path and os.path.exists(report.ela_heatmap_path):
            ela_heatmap_url = f"/static/artifacts/{Path(report.ela_heatmap_path).name}"
        if report.ela_composite_path and os.path.exists(report.ela_composite_path):
            ela_composite_url = f"/static/artifacts/{Path(report.ela_composite_path).name}"
        if report.ai_heatmap_path and os.path.exists(report.ai_heatmap_path):
            ai_heatmap_url = f"/static/artifacts/{Path(report.ai_heatmap_path).name}"

        # ── 3. Execute Preliminary Repair Cost Reasoning ──
        cost_report = cost_estimator.estimate(
            claim_id=claim_id,
            image_name=image_label,
            part_name=image_label,
            vehicle_model="",
        )

        duplicate_check = report.duplicate_check or {}
        comp_scores = {
            "file_validation": 100.0 if (report.file_validation or {}).get("is_valid") else 0.0,
            "exif_analysis": (report.exif_analysis or {}).get("authenticity_score"),
            "ela_analysis": (report.ela_analysis or {}).get("authenticity_score"),
            "phash_check": (
                0.0 if duplicate_check["is_duplicate"] else 100.0
            ) if "is_duplicate" in duplicate_check else None,
            "ai_detection": (report.ai_detection or {}).get("overall_ai_score"),
        }
        comp_details = {
            "file_validator": report.file_validation,
            "exif_analysis": report.exif_analysis,
            "ela_analysis": report.ela_analysis,
            "phash_result": report.phash_result,
            "duplicate_check": report.duplicate_check,
            "ai_detection": report.ai_detection,
        }
        risk_flag_details = _risk_flag_details(report.risk_flags, comp_details)

        response_data = {
            "claim_id": claim_id,
            "image_label": image_label,
            "verdict": report.verdict,
            "overall_score": round(report.overall_score, 1),
            "processing_time_ms": round(report.processing_time_ms, 1),
            "image_sha256": report.image_sha256,
            "risk_flags": report.risk_flags,
            "risk_flag_details": risk_flag_details,
            "component_scores": comp_scores,
            "component_details": comp_details,
            "images": {
                "original": original_display_url,
                "ela_heatmap": ela_heatmap_url,
                "ai_heatmap": ai_heatmap_url,
                "ela_composite": ela_composite_url,
            },
            "cost_estimation": cost_report.to_dict(),
            "timestamp": _now_ist(),
        }

        # Store in audit cache
        AUDIT_RECORDS[claim_id] = response_data
        return response_data

    except Exception as e:
        logger.exception("Error analyzing claim image: %s", e)
        raise HTTPException(status_code=500, detail=f"Forensic analysis failed: {str(e)}")


@app.get("/api/stats")
async def get_system_stats():
    """Return metrics computed from actual in-memory audit and claim records."""
    records = list(AUDIT_RECORDS.values()) + list(HASH_REGISTRY)
    records.extend(
        attempt
        for claim in VEHICLE_CLAIMS.values()
        for attempt in claim.get("rejected_attempts", [])
    )
    total_claims = len(records)
    fraud_blocked = sum(r.get("verdict") == "FRAUD_REJECTED" for r in records)
    surveyor_reviews = sum(r.get("verdict") == "SUSPICIOUS_REVIEW" for r in records)
    authentic_passed = sum(r.get("verdict") == "PASSED_AUTHENTIC" for r in records)
    latencies = [
        float(r["processing_time_ms"])
        for r in records
        if r.get("processing_time_ms") is not None
    ]
    
    return {
        "total_claims_processed": total_claims,
        "fraud_attempts_blocked": fraud_blocked,
        "surveyor_reviews_queued": surveyor_reviews,
        "authentic_passed": authentic_passed,
        "avg_audit_latency_ms": round(sum(latencies) / len(latencies), 1) if latencies else 0,
        "fraud_prevention_rate_pct": round((fraud_blocked / total_claims) * 100, 1) if total_claims else 0,
        "estimated_fraud_loss_prevented_inr": "No data available",
    }


@app.get("/api/export-report/{claim_id}")
async def export_audit_report(claim_id: str):
    """Export complete certified forensic audit report as JSON."""
    if claim_id in VEHICLE_CLAIMS:
        return VEHICLE_CLAIMS[claim_id]
    if claim_id in AUDIT_RECORDS:
        return AUDIT_RECORDS[claim_id]
    raise HTTPException(status_code=404, detail="Claim ID not found in current audit registry")


# ══════════════════════════════════════════════════════════════
# VEHICLE CLAIM OBJECT & MULTI-PART FORENSIC VERIFICATION
# ══════════════════════════════════════════════════════════════

@app.post("/api/vehicle-claim/create")
async def create_vehicle_claim(req: CreateVehicleClaimRequest):
    """
    Initialize a customer vehicle claim object.
    Holds verified damage parts only after they pass forensic gatekeeping.
    """
    claim_id = f"CLM-{int(time.time())}-{uuid.uuid4().hex[:6].upper()}"
    inferred_make, inferred_model = infer_vehicle_make_model(req.vehicle_model)
    claim_obj = {
        "claim_id": claim_id,
        "customer": {
            "name": req.customer_name.strip(),
            "policy_no": req.policy_no.strip(),
            "contact": (req.contact or "").strip(),
        },
        "vehicle": {
            "registration_no": req.vehicle_reg.strip().upper(),
            "make_model": req.vehicle_model.strip(),
            "year": (req.model_year or "").strip(),
            "make": (req.vehicle_make or inferred_make or "Unspecified").strip(),
            "model": (req.vehicle_model_name or inferred_model or req.vehicle_model).strip(),
            "segment": req.vehicle_segment,
            "engine_cc": req.engine_cc or 1197,
            "vehicle_age_years": req.vehicle_age_years,
            "has_zero_dep": req.has_zero_dep,
            "current_ncb_percent": req.current_ncb_percent,
            "annual_od_premium_inr": req.annual_od_premium_inr,
        },
        "created_at": _now_ist(),
        "status": "ACTIVE_INTAKE",
        "verified_parts": [],
        "rejected_attempts": [],
        "total_parts_cost": 0.0,
        "total_labor_cost": 0.0,
        "total_labor_hours": 0.0,
        "subtotal": 0.0,
        "tax_gst_pct": 18.0,
        "tax_gst_amount": 0.0,
        "grand_total": 0.0,
        "labor_rate_per_hour": cost_estimator.labor_rate,
        "authenticity_percentage": None,
        "pricing_complete": True,
        "pricing_issues": [],
    }
    VEHICLE_CLAIMS[claim_id] = claim_obj
    return claim_obj


@app.get("/api/vehicle-claim/{claim_id}")
async def get_vehicle_claim(claim_id: str):
    """Retrieve state of an active vehicle claim object."""
    if claim_id not in VEHICLE_CLAIMS:
        raise HTTPException(status_code=404, detail="Vehicle claim object not found")
    return VEHICLE_CLAIMS[claim_id]


@app.get("/api/vehicle-claims")
async def list_all_vehicle_claims():
    """Return all registered vehicle claims for history display."""
    claims_list = []
    for cid, obj in VEHICLE_CLAIMS.items():
        claims_list.append({
            "claim_id": obj["claim_id"],
            "customer_name": obj["customer"]["name"],
            "policy_no": obj["customer"]["policy_no"],
            "vehicle_reg": obj["vehicle"]["registration_no"],
            "make_model": obj["vehicle"]["make_model"],
            "year": obj["vehicle"].get("year", "N/A"),
            "status": obj["status"],
            "created_at": obj["created_at"],
            "verified_parts_count": len(obj["verified_parts"]),
            "rejected_count": len(obj.get("rejected_attempts", [])),
            "grand_total": obj["grand_total"],
        })
    return {"total": len(claims_list), "claims": claims_list}



@app.post("/api/vehicle-claim/verify-part")
async def verify_vehicle_part(
    claim_id: str = Form(...),
    part_name: str = Form(...),
    damage_type: str = Form("dent"),
    file: UploadFile = File(...),
):
    """
    Forensic Gatekeeper: Before adding a damage photo to the vehicle object,
    it executes a full 5-layer forensic verification.
    - If PASSED / SUSPICIOUS: Validated, repair cost calculated, added to vehicle object & hash registry.
    - If FRAUD_REJECTED: Excluded from vehicle object, logged in security audit list.
    """
    claim_obj = VEHICLE_CLAIMS.get(claim_id)
    if claim_obj is None:
        claim_obj = {
            "claim_id": claim_id,
            "customer": {"name": "", "policy_no": "", "contact": ""},
            "vehicle": {"registration_no": "", "make_model": "", "year": ""},
            "created_at": _now_ist(),
            "status": "ACTIVE_INTAKE",
            "verified_parts": [],
            "rejected_attempts": [],
            "total_parts_cost": 0.0,
            "total_labor_cost": 0.0,
            "total_labor_hours": 0.0,
            "subtotal": 0.0,
            "tax_gst_pct": 18.0,
            "tax_gst_amount": 0.0,
            "grand_total": 0.0,
            "labor_rate_per_hour": cost_estimator.labor_rate,
            "authenticity_percentage": None,
            "pricing_complete": True,
            "pricing_issues": [],
        }
        VEHICLE_CLAIMS[claim_id] = claim_obj

    import re
    filename = file.filename or f"{part_name.lower().replace(' ', '_')}.jpg"
    safe_part = re.sub(r'[^a-zA-Z0-9_\-]', '_', part_name.lower().replace(' ', '_'))
    safe_file = re.sub(r'[^a-zA-Z0-9_.\-]', '_', Path(filename).name)
    safe_filename = f"{claim_id}_{safe_part}_{safe_file}"
    dest_path = ARTIFACTS_DIR / safe_filename
    contents = await file.read()
    with open(dest_path, "wb") as f:
        f.write(contents)

    # 1. Run Complete 5-Layer Forensic Security Pipeline
    report = pipeline.verify(
        str(dest_path),
        source_label=f"{claim_id}_{part_name}",
        check_duplicates=True,
        register_hash=False,
    )

    # 2. Gatekeeper Decision: Check for fraud or tampering
    if report.verdict == "FRAUD_REJECTED":
        risk_flag_details = _risk_flag_details(
            report.risk_flags,
            {
                "file_validator": report.file_validation,
                "exif_analysis": report.exif_analysis,
                "ela_analysis": report.ela_analysis,
                "duplicate_check": report.duplicate_check,
                "ai_detection": report.ai_detection,
            },
        )
        rejection_item = {
            "part_name": part_name,
            "damage_type": damage_type,
            "filename": filename,
            "verdict": report.verdict,
            "overall_score": round(report.overall_score, 1),
            "risk_flags": report.risk_flags,
            "timestamp": _now_ist(),
            "sha256": report.image_sha256,
            "risk_flag_details": risk_flag_details,
        }
        claim_obj["rejected_attempts"].insert(0, rejection_item)
        return JSONResponse(
            status_code=200,
            content={
                "is_valid": False,
                "verdict": report.verdict,
                "overall_score": round(report.overall_score, 1),
                "risk_flags": report.risk_flags,
                "risk_flag_details": risk_flag_details,
                "part_name": part_name,
                "message": f"Forensic check failed: Image for '{part_name}' was identified as fraudulent or tampered and was NOT added to the vehicle object.",
                "vehicle_claim": claim_obj,
            }
        )

    # 3. Image is VALID (Authentic or Suspicious/Review) -> Register and add to object
    phash_hex = (report.phash_result or {}).get("hash_hex", "")
    authenticity_percentage = round(report.overall_score, 1)
    if phash_hex and authenticity_percentage >= 65:
        pipeline.phash_hasher.register_hash(phash_hex, source=f"{claim_id}_{part_name}")

    # Visual heatmap URLs from forensic gatekeeper
    ela_heatmap_url = f"/static/artifacts/{Path(report.ela_heatmap_path).name}" if report.ela_heatmap_path and os.path.exists(report.ela_heatmap_path) else None
    ela_composite_url = f"/static/artifacts/{Path(report.ela_composite_path).name}" if report.ela_composite_path and os.path.exists(report.ela_composite_path) else None
    ai_heatmap_url = f"/static/artifacts/{Path(report.ai_heatmap_path).name}" if report.ai_heatmap_path and os.path.exists(report.ai_heatmap_path) else None

    part_id = f"PART-{len(claim_obj['verified_parts']) + 1:02d}"
    risk_flag_details = _risk_flag_details(
        report.risk_flags,
        {
            "file_validator": report.file_validation,
            "exif_analysis": report.exif_analysis,
            "ela_analysis": report.ela_analysis,
            "duplicate_check": report.duplicate_check,
            "ai_detection": report.ai_detection,
        },
    )
    part_record = {
        "part_id": part_id,
        "part_name": part_name,
        "damage_type": damage_type,
        "filename": filename,
        "image_url": f"/static/artifacts/{safe_filename}",
        "raw_path": str(dest_path),
        "verdict": report.verdict,
        "authenticity_score": authenticity_percentage,
        "authenticity_percentage": authenticity_percentage,
        "hash_registered": bool(phash_hex and authenticity_percentage >= 65),
        "risk_flags": report.risk_flags,
        "risk_flag_details": risk_flag_details,
        "phash": phash_hex,
        "sha256": report.image_sha256,
        "ela_heatmap_url": ela_heatmap_url,
        "ela_composite_url": ela_composite_url,
        "ai_heatmap_url": ai_heatmap_url,
        # Damage Assessment & Cost state (Pending assessment on separate page)
        "assessed": False,
        "damage_overlay_url": None,
        "depth_heatmap_url": None,
        "detection_details": [],
        "depth_details": [],
        "total_detections": 0,
        "cost_breakdown": None,
        "estimated_cost": 0.0,
        "needs_manual_cost": False,
        "is_manual_cost": False,
        "verified_at": _now_ist(),
    }

    # Add verified damage part to the vehicle claim object
    claim_obj["verified_parts"].append(part_record)
    claim_obj["authenticity_percentage"] = round(
        sum(p["authenticity_percentage"] for p in claim_obj["verified_parts"])
        / len(claim_obj["verified_parts"]),
        1,
    )

    if phash_hex and authenticity_percentage >= 65:
        reg_entry = {
            "registry_id": f"REG-{len(HASH_REGISTRY) + 1001}",
            "part_id": part_id,
            "claim_id": claim_id,
            "timestamp": _now_ist(),
            "customer_name": claim_obj["customer"]["name"],
            "policy_no": claim_obj["customer"]["policy_no"],
            "vehicle_reg": claim_obj["vehicle"]["registration_no"],
            "vehicle_model": claim_obj["vehicle"]["make_model"],
            "damage_part": part_name,
            "damage_type": damage_type,
            "phash": phash_hex,
            "sha256": report.image_sha256,
            "verdict": report.verdict,
            "authenticity_score": authenticity_percentage,
            "status": "VERIFIED_AUTHENTIC" if report.verdict == "PASSED_AUTHENTIC" else "SURVEYOR_REVIEW",
            "notes": f"Verified image for {part_name} added to Vehicle Object.",
            "risk_flags": report.risk_flags,
            "risk_flag_details": risk_flag_details,
        }
        HASH_REGISTRY.insert(0, reg_entry)

    return {
        "is_valid": True,
        "verdict": report.verdict,
        "overall_score": authenticity_percentage,
        "part_record": part_record,
        "vehicle_claim": claim_obj,
        "message": f"Photo for '{part_name}' verified authentic ({round(report.overall_score, 1)}%) and added to vehicle object.",
    }


def _legacy_cost_breakdown_from_actuarial(estimate: dict, claim_id: str) -> dict:
    """Project the canonical estimate onto the existing claim API field names."""
    source_labels = {
        "LOCAL_OEM_CATALOG": "OEM Spare Parts Catalog",
        "CACHED_BOODMO_INDEX": "Boodmo Search Index (Cached)",
        "LIVE_BOODMO_INDEX": "Boodmo Search Index",
        "SEGMENT_ESTIMATE": "Segment Estimate",
        "MANUAL_USER_INPUT": "Manual estimate",
        "NO_REPLACEMENT_PART": "No replacement part required",
    }
    items = []
    sources = []
    pricing_issues = list(estimate.get("unpriced_replacement_parts") or [])
    for item in estimate.get("items") or []:
        source = item.get("price_source")
        label = source_labels.get(source, "Manual estimate required")
        if source and source not in sources:
            sources.append(source)
        if item.get("pricing_note") and source is None:
            pricing_issues.append(item["pricing_note"])
        items.append({
            "damage_id": item.get("damage_id"),
            "damage_class": item.get("damage_class"),
            "confidence": item.get("confidence", 0.0),
            "surface_area_cm2": item.get("area_cm2") or 0.0,
            "estimated_depth_cm": item.get("depth_delta_z_cm") or 0.0,
            "severity": item.get("severity"),
            "recommended_action": item.get("repair_or_replace_action"),
            "parts_cost": item.get("part_mrp_inr") or 0.0,
            "depreciation_cost": item.get("depreciation_deduction_inr") or 0.0,
            "labor_hours": item.get("labor_hours") or 0.0,
            "labor_cost": item.get("labor_cost_inr") or 0.0,
            "gst_amount": item.get("gst_18_inr") or 0.0,
            "total_cost": item.get("subtotal_inr") or 0.0,
            "total_with_gst": item.get("total_line_inr") or 0.0,
            "is_safety_critical": bool(item.get("manual_survey_required")),
            "is_manual": source == "MANUAL_USER_INPUT",
            "pricing_source": label,
            "catalog_url": item.get("boodmo_verify_url") if source not in {
                None, "NO_REPLACEMENT_PART", "MANUAL_USER_INPUT"
            } else None,
            "pricing_note": item.get("pricing_note"),
            "notes": item.get("notes") or [],
        })

    if not sources or sources == ["NO_REPLACEMENT_PART"]:
        provider = "No replacement part required"
    elif len(sources) == 1:
        provider = source_labels.get(sources[0], "Manual estimate required")
    else:
        provider = "Multiple pricing sources"

    pricing_issues.extend(estimate.get("manual_review_reasons") or [])
    return {
        "claim_id": claim_id,
        "items": items,
        "total_parts_cost": estimate.get("parts_cost_inr", 0.0),
        "total_labor_cost": estimate.get("labor_cost_inr", 0.0),
        "subtotal": estimate.get("subtotal_inr", 0.0),
        "tax_gst_pct": 18.0,
        "tax_amount": estimate.get("total_gst_inr", 0.0),
        "grand_total": estimate.get("gross_total_inr", 0.0),
        "labor_rate_per_hour": actuarial_cost_engine.labor_rate_per_hour_inr,
        "requires_manual_surveyor": estimate.get("requires_manual_review", False),
        "safety_warnings": estimate.get("manual_review_reasons") or [],
        "pricing_provider": provider,
        "pricing_complete": estimate.get("pricing_complete", False),
        "pricing_issues": list(dict.fromkeys(pricing_issues)),
    }


def _recalculate_claim_financials(claim_obj: dict):
    """Recalculate claim totals exclusively from the actuarial estimate."""
    actuarial_estimates = [
        part["actuarial_estimate"]
        for part in claim_obj.get("verified_parts", [])
        if part.get("actuarial_estimate")
    ]
    if actuarial_estimates:
        estimate = actuarial_cost_engine.aggregate(
            _claim_vehicle_profile(claim_obj),
            actuarial_estimates,
            claim_obj["claim_id"],
        )
        claim_obj["actuarial_estimate"] = estimate
    else:
        estimate = None
        claim_obj.pop("actuarial_estimate", None)

    tax_pct = 18.0
    total_parts = float(estimate.get("parts_cost_inr", 0.0)) if estimate else 0.0
    total_labor = float(estimate.get("labor_cost_inr", 0.0)) if estimate else 0.0
    total_hours = (
        sum(float(item.get("labor_hours", 0.0)) for item in estimate.get("items", []))
        if estimate else 0.0
    )
    subtotal = float(estimate.get("subtotal_inr", 0.0)) if estimate else 0.0
    tax_gst = float(estimate.get("total_gst_inr", 0.0)) if estimate else 0.0
    grand_total = float(estimate.get("gross_total_inr", 0.0)) if estimate else 0.0
    pricing_complete = bool(estimate.get("pricing_complete", True)) if estimate else True
    pricing_issues = []
    for part in claim_obj.get("verified_parts", []):
        if part.get("assessed") and not part.get("actuarial_estimate"):
            breakdown = part.get("cost_breakdown") or {}
            if breakdown.get("pricing_complete") is False:
                pricing_complete = False
                pricing_issues.extend(breakdown.get("pricing_issues") or [])
    if estimate:
        pricing_issues.extend(estimate.get("unpriced_replacement_parts") or [])
        pricing_issues.extend(estimate.get("manual_review_reasons") or [])

    claim_obj["total_parts_cost"] = round(total_parts, 2)
    claim_obj["total_labor_cost"] = round(total_labor, 2)
    claim_obj["total_labor_hours"] = round(total_hours, 1)
    claim_obj["subtotal"] = round(subtotal, 2)
    claim_obj["tax_gst_pct"] = tax_pct
    claim_obj["tax_gst_amount"] = round(tax_gst, 2)
    claim_obj["grand_total"] = round(grand_total, 2)
    claim_obj["pricing_complete"] = pricing_complete
    claim_obj["pricing_issues"] = list(dict.fromkeys(pricing_issues))
    estimate_digests = {}
    for part in claim_obj.get("verified_parts", []):
        estimate = part.get("actuarial_estimate")
        digest = estimate.get("estimate_sha256") if estimate else None
        if digest:
            part["actuarial_estimate_sha256"] = digest
            estimate_digests[part.get("part_id")] = digest
        else:
            part.pop("actuarial_estimate_sha256", None)
    for registry_record in HASH_REGISTRY:
        if registry_record.get("claim_id") != claim_obj.get("claim_id"):
            continue
        digest = estimate_digests.get(registry_record.get("part_id"))
        if digest:
            registry_record["actuarial_estimate_sha256"] = digest
        else:
            registry_record.pop("actuarial_estimate_sha256", None)


def _run_assessment_for_part(part: dict, claim_obj: dict):
    """
    Executes YOLOv8-Seg damage detection, MiDaS depth estimation,
    surface area calculation, and actuarial cost estimation for a single verified part.
    If model fails to detect damage (0 detections), DOES NOT ADD COST, and flags for manual user input.
    """
    raw_path_str = part.get("raw_path")
    if raw_path_str and os.path.exists(raw_path_str):
        dest_path = Path(raw_path_str)
    else:
        dest_path = ARTIFACTS_DIR / Path(part["image_url"]).name

    damage_overlay_url = None
    depth_heatmap_url = None
    detection_details = []
    depth_details = []

    try:
        yolo_result = damage_detector.detect(
            image_path=str(dest_path),
            output_dir=str(ARTIFACTS_DIR),
            save_overlay=True,
        )

        if yolo_result["annotated_path"] and os.path.exists(yolo_result["annotated_path"]):
            damage_overlay_url = f"/static/artifacts/{Path(yolo_result['annotated_path']).name}"

        detection_details = yolo_result.get("detections", [])

        # MiDaS Depth Estimation & Per-Damage Indentation
        if yolo_result["total_detected"] > 0:
            try:
                depth_result = depth_estimator.estimate_depth(
                    image_path=str(dest_path),
                    output_dir=str(ARTIFACTS_DIR),
                    save_heatmap=True,
                )

                if depth_result["heatmap_path"] and os.path.exists(depth_result["heatmap_path"]):
                    depth_heatmap_url = f"/static/artifacts/{Path(depth_result['heatmap_path']).name}"

                mask_pairs = damage_detector.get_masks_for_depth(yolo_result)
                if mask_pairs:
                    indent_results = depth_estimator.compute_all_indentations(
                        depth_result["depth_map"], mask_pairs
                    )
                    depth_details = indent_results
            except Exception as depth_err:
                logger.warning("MiDaS depth estimation skipped: %s", depth_err)

    except Exception as yolo_err:
        logger.warning("YOLOv8 damage detection skipped: %s", yolo_err)

    part["damage_overlay_url"] = damage_overlay_url
    part["depth_heatmap_url"] = depth_heatmap_url
    part["detection_details"] = detection_details
    part["depth_details"] = depth_details
    part["total_detections"] = len(detection_details)
    part["assessed"] = True
    part.pop("actuarial_estimate", None)

    # ── Canonical Actuarial Cost Logic ──
    # Replacement parts, labour, GST, and claim totals all come from this estimate.
    if detection_details and len(detection_details) > 0:
        supported_damage_classes = {
            "dent", "scratch", "crack", "glass_shatter", "lamp_broken", "tire_flat"
        }
        actuarial_damages = []
        for idx, detection in enumerate(detection_details):
            damage_class = str(detection.get("class") or "").strip().lower()
            if damage_class not in supported_damage_classes:
                logger.warning(
                    "Skipping actuarial line for unsupported damage class %r.",
                    damage_class,
                )
                continue
            depth = 0.0
            if idx < len(depth_details):
                depth = max(0.0, float(depth_details[idx].get("delta_z_cm") or 0.0))
            raw_severity = str(detection.get("severity") or "").strip().lower()
            if raw_severity not in {"minor", "moderate", "severe"}:
                raw_severity = (
                    "severe" if depth >= 3.5
                    else "moderate" if float(detection.get("area_cm2") or 0.0) >= 50
                    else "minor"
                )
            try:
                actuarial_damages.append(
                    DamageItemInput(
                        part_category=part.get("part_name", ""),
                        part_id=part.get("part_id"),
                        damage_class=damage_class,
                        area_cm2=detection.get("area_cm2"),
                        depth_delta_z_cm=depth,
                        severity=raw_severity,
                    )
                )
            except ValidationError as validation_error:
                logger.warning(
                    "Skipping invalid actuarial damage result: %s",
                    validation_error,
                )
        if actuarial_damages:
            estimate = actuarial_cost_engine.estimate(
                vehicle=_claim_vehicle_profile(claim_obj),
                damages=actuarial_damages,
                claim_id=claim_obj["claim_id"],
            )
            part["actuarial_estimate"] = estimate
            part["cost_breakdown"] = _legacy_cost_breakdown_from_actuarial(
                estimate, claim_obj["claim_id"]
            )
            part["estimated_cost"] = estimate["gross_total_inr"]
            part["needs_manual_cost"] = (
                not estimate.get("pricing_complete", True)
                or estimate.get("requires_manual_review", False)
            )
            part["is_manual_cost"] = False
    else:
        # ZERO DETECTIONS: No cost added. Prompt surveyor to review photo and input cost manually!
        part["cost_breakdown"] = {
            "claim_id": claim_obj["claim_id"],
            "items": [],
            "total_parts_cost": 0.0,
            "total_labor_cost": 0.0,
            "subtotal": 0.0,
            "tax_gst_pct": 18.0,
            "tax_amount": 0.0,
            "grand_total": 0.0,
            "requires_manual_surveyor": True,
            "safety_warnings": ["No visual damage detected by model. Cost was NOT added. Please review photo and enter manual cost if repair is needed."],
            "pricing_complete": False,
            "pricing_issues": [
                f"No damage assessment was produced for {part.get('part_name', 'the selected component')}."
            ],
        }
        part["estimated_cost"] = 0.0
        part["needs_manual_cost"] = True
        part["is_manual_cost"] = False


@app.post("/api/vehicle-claim/assess-part")
async def assess_single_part(
    claim_id: str = Form(...),
    part_id: str = Form(...),
):
    """Execute AI damage detection, depth estimation, and costing on a single verified part."""
    if claim_id not in VEHICLE_CLAIMS:
        raise HTTPException(status_code=404, detail="Vehicle claim not found")
    claim_obj = VEHICLE_CLAIMS[claim_id]
    part = next((p for p in claim_obj["verified_parts"] if p["part_id"] == part_id), None)
    if not part:
        raise HTTPException(status_code=404, detail="Part not found in vehicle claim")

    await run_in_threadpool(_run_assessment_for_part, part, claim_obj)
    _recalculate_claim_financials(claim_obj)

    return {
        "success": True,
        "part_record": part,
        "vehicle_claim": claim_obj,
    }


@app.post("/api/vehicle-claim/assess-all")
async def assess_all_parts(
    claim_id: str = Form(...),
):
    """Execute AI damage detection, depth estimation, and costing across ALL verified parts in the claim."""
    if claim_id not in VEHICLE_CLAIMS:
        raise HTTPException(status_code=404, detail="Vehicle claim not found")
    claim_obj = VEHICLE_CLAIMS[claim_id]

    for part in claim_obj.get("verified_parts", []):
        await run_in_threadpool(_run_assessment_for_part, part, claim_obj)

    _recalculate_claim_financials(claim_obj)

    return {
        "success": True,
        "vehicle_claim": claim_obj,
        "message": f"Assessment completed for {len(claim_obj.get('verified_parts', []))} part(s).",
    }


@app.post("/api/vehicle-claim/manual-cost")
async def set_manual_part_cost(
    claim_id: str = Form(...),
    part_id: str = Form(...),
    damage_type: str = Form("custom_repair"),
    recommended_action: str = Form(""),
    parts_cost: float = Form(0.0),
    labor_hours: float = Form(0.0),
    labor_cost: Optional[float] = Form(None),
    notes: Optional[str] = Form(""),
):
    """
    Surveyor Manual Cost Override / Entry:
    When the model fails to detect damage, or when the surveyor adjusts assessment,
    this endpoint adds user-specified repair and parts costs.
    """
    if claim_id not in VEHICLE_CLAIMS:
        raise HTTPException(status_code=404, detail="Vehicle claim not found")
    claim_obj = VEHICLE_CLAIMS[claim_id]
    part = next((p for p in claim_obj["verified_parts"] if p["part_id"] == part_id), None)
    if not part:
        raise HTTPException(status_code=404, detail="Part not found in vehicle claim")
    if parts_cost < 0 or labor_hours < 0 or labor_hours > 500:
        raise HTTPException(
            status_code=422,
            detail="Parts cost and labour hours must be non-negative; labour hours cannot exceed 500.",
        )
    if labor_cost is not None and labor_cost < 0:
        raise HTTPException(status_code=422, detail="Labour cost cannot be negative.")

    supported_damage_classes = {
        "dent", "scratch", "crack", "glass_shatter", "lamp_broken", "tire_flat"
    }
    actuarial_damage_class = (
        damage_type.lower()
        if damage_type.lower() in supported_damage_classes
        else "dent"
    )
    action_override = (
        "REPLACE"
        if "replace" in (recommended_action or "").lower()
        else "REPAIR"
        if "repair" in (recommended_action or "").lower()
        else None
    )
    manual_part_price = float(parts_cost) if float(parts_cost) > 0 else None
    if manual_part_price is not None:
        catalog_sources = {
            "LOCAL_OEM_CATALOG",
            "CACHED_BOODMO_INDEX",
            "LIVE_BOODMO_INDEX",
            "SEGMENT_ESTIMATE",
        }
        for existing_item in (part.get("actuarial_estimate") or {}).get("items", []):
            existing_price = existing_item.get("part_mrp_inr")
            if (
                existing_item.get("repair_or_replace_action") == "REPLACE"
                and existing_item.get("price_source") in catalog_sources
                and existing_price is not None
                and abs(float(existing_price) - manual_part_price) < 0.01
            ):
                manual_part_price = None
                break
    estimate = actuarial_cost_engine.estimate(
        vehicle=_claim_vehicle_profile(claim_obj),
        damages=[
            DamageItemInput(
                part_category=part.get("part_name", ""),
                part_id=part.get("part_id"),
                damage_class=actuarial_damage_class,
                severity="moderate",
                labor_hours=float(labor_hours),
                manual_labor_cost_inr=(
                    float(labor_cost) if labor_cost is not None else None
                ),
                manual_part_price_inr=manual_part_price,
                action_override=action_override,
                surveyor_notes=notes,
            )
        ],
        claim_id=claim_id,
    )
    part["actuarial_estimate"] = estimate
    part["cost_breakdown"] = _legacy_cost_breakdown_from_actuarial(
        estimate, claim_id
    )
    part["cost_breakdown"]["is_manual_entry"] = True
    part["estimated_cost"] = estimate["gross_total_inr"]
    part["needs_manual_cost"] = (
        not estimate.get("pricing_complete", True)
        or estimate.get("requires_manual_review", False)
    )
    part["is_manual_cost"] = True

    _recalculate_claim_financials(claim_obj)

    return {
        "success": True,
        "part_record": part,
        "vehicle_claim": claim_obj,
        "message": (
            f"Manual repair estimate of ₹{estimate['gross_total_inr']:,.2f} "
            f"successfully applied to {part['part_name']}."
        ),
    }


@app.post("/api/vehicle-claim/delete-part")
async def delete_vehicle_part(
    claim_id: str = Form(...),
    part_id: str = Form(...),
):
    """
    Remove an image/part from a vehicle claim object and completely purge its
    hash entry from the Hash Registry Ledger and the Perceptual Hasher.
    """
    if claim_id not in VEHICLE_CLAIMS:
        raise HTTPException(status_code=404, detail="Vehicle claim not found")

    claim_obj = VEHICLE_CLAIMS[claim_id]
    verified_parts = claim_obj.get("verified_parts", [])

    # Find target part
    target_part = None
    target_idx = -1
    for idx, p in enumerate(verified_parts):
        if p.get("part_id") == part_id:
            target_part = p
            target_idx = idx
            break

    if target_part is None:
        raise HTTPException(status_code=404, detail=f"Part '{part_id}' not found in claim")

    # Remove from verified_parts list
    removed_part = verified_parts.pop(target_idx)
    claim_obj["verified_parts_count"] = len(verified_parts)

    part_name = removed_part.get("part_name", "Part")
    target_phash = removed_part.get("phash", "")
    target_sha256 = removed_part.get("sha256", "")
    hash_registered = removed_part.get(
        "hash_registered",
        float(removed_part.get("authenticity_percentage", 0) or 0) >= 65,
    )

    # 1. Purge from HASH_REGISTRY
    purged_registry_count = 0
    global HASH_REGISTRY
    new_registry = []
    for reg in HASH_REGISTRY:
        is_match = (
            reg.get("part_id") == part_id
            or (
                not reg.get("part_id")
                and reg.get("claim_id") == claim_id
                and (
                    (target_phash and reg.get("phash") == target_phash)
                    or (target_sha256 and reg.get("sha256") == target_sha256)
                )
            )
        )
        if is_match:
            purged_registry_count += 1
        else:
            new_registry.append(reg)
    HASH_REGISTRY.clear()
    HASH_REGISTRY.extend(new_registry)

    # 2. Purge from PerceptualHasher in-memory duplicate detector
    if hash_registered and target_phash and hasattr(pipeline, "phash_hasher"):
        pipeline.phash_hasher.unregister_hash(target_phash)

    remaining_parts = claim_obj.get("verified_parts", [])
    claim_obj["authenticity_percentage"] = (
        round(
            sum(float(p.get("authenticity_percentage", p.get("authenticity_score", 0)) or 0)
                for p in remaining_parts) / len(remaining_parts),
            1,
        )
        if remaining_parts else None
    )

    # 3. Recalculate financial totals
    _recalculate_claim_financials(claim_obj)

    # 4. Optional: Remove artifact files if created
    try:
        raw_path = removed_part.get("raw_path")
        if raw_path and os.path.exists(raw_path):
            p_raw = Path(raw_path)
            if ARTIFACTS_DIR in p_raw.parents:
                os.remove(p_raw)
    except Exception as clean_err:
        logger.warning("Could not delete artifact file: %s", clean_err)

    logger.info(
        "Deleted part %s (%s) from claim %s and purged %d hash registry entries.",
        part_id, part_name, claim_id, purged_registry_count
    )

    return {
        "success": True,
        "message": f"Part '{part_name}' removed from claim and purged from Hash Registry.",
        "deleted_part_id": part_id,
        "purged_registry_count": purged_registry_count,
        "vehicle_claim": claim_obj,
    }


# ══════════════════════════════════════════════════════════════
# HASH REGISTRY LEDGER & DUPLICATE CHECKER ENDPOINTS
# ══════════════════════════════════════════════════════════════

@app.get("/api/registry/records")
async def get_hash_registry_records():
    """Return all entries in the immutable hash registry."""
    return {
        "total": len(HASH_REGISTRY),
        "records": HASH_REGISTRY,
    }


@app.delete("/api/registry/records")
async def clear_all_registry_records():
    """Clear all entries from the hash registry and reset the pHash detector."""
    count = len(HASH_REGISTRY)
    HASH_REGISTRY.clear()
    pipeline.phash_hasher._registry.clear()
    return {"message": f"Cleared {count} records from hash registry", "cleared": count}


@app.delete("/api/registry/records/{registry_id}")
async def delete_registry_record(registry_id: str):
    """Delete a single record from the hash registry by its registry_id."""
    for i, item in enumerate(HASH_REGISTRY):
        if item.get("registry_id") == registry_id:
            removed = HASH_REGISTRY.pop(i)
            # Also remove from pHash detector
            phash_val = removed.get("phash", "")
            if phash_val and phash_val in pipeline.phash_hasher._registry:
                del pipeline.phash_hasher._registry[phash_val]
            return {"message": f"Deleted registry entry {registry_id}", "deleted": removed}
    raise HTTPException(status_code=404, detail=f"Registry entry '{registry_id}' not found")

@app.post("/api/registry/check")
async def check_hash_registry(
    file: Optional[UploadFile] = File(None),
    query: Optional[str] = Form(None),
):
    """
    Search or check an image against the Hash Registry using 2D-DCT
    Hamming distance matching and SHA-256 digests.
    """
    import hashlib

    target_phash = None
    target_sha256 = None

    if file:
        contents = await file.read()
        target_sha256 = hashlib.sha256(contents).hexdigest()
        temp_path = ARTIFACTS_DIR / f"lookup_{uuid.uuid4().hex[:6]}_{Path(file.filename or 'img.jpg').name}"
        with open(temp_path, "wb") as f:
            f.write(contents)
        try:
            phash_res = pipeline.phash_hasher.compute_hash(temp_path)
            target_phash = phash_res.hash_hex
        finally:
            if temp_path.exists():
                os.remove(temp_path)
    elif query:
        query_clean = query.strip().lower()
        if len(query_clean) == 16 and all(c in "0123456789abcdef" for c in query_clean):
            target_phash = query_clean
        elif len(query_clean) == 64 and all(c in "0123456789abcdef" for c in query_clean):
            target_sha256 = query_clean
        else:
            matches = [
                r for r in HASH_REGISTRY
                if query_clean in r["claim_id"].lower()
                or query_clean in r["vehicle_reg"].lower()
                or query_clean in r["customer_name"].lower()
                or query_clean in r["policy_no"].lower()
            ]
            return {
                "mode": "text_search",
                "query": query,
                "match_count": len(matches),
                "matches": matches,
            }
    else:
        raise HTTPException(status_code=400, detail="Provide an image file or query hash")

    best_match = None
    min_distance = 65

    for item in HASH_REGISTRY:
        reg_phash = item.get("phash", "")
        reg_sha256 = item.get("sha256", "")

        if target_sha256 and reg_sha256 and target_sha256.lower() == reg_sha256.lower():
            return {
                "mode": "exact_sha256",
                "status": "EXACT_DUPLICATE_FOUND",
                "hamming_distance": 0,
                "similarity_pct": 100.0,
                "query_sha256": target_sha256,
                "query_phash": target_phash or reg_phash,
                "matched_record": item,
            }

        if target_phash and reg_phash:
            dist = pipeline.phash_hasher.hamming_distance(target_phash, reg_phash)
            if dist < min_distance:
                min_distance = dist
                best_match = item

    similarity_pct = round((1.0 - min_distance / 64.0) * 100.0, 1) if min_distance <= 64 else 0.0

    if min_distance <= 5:
        status = "DUPLICATE_FOUND"
    elif min_distance <= 10:
        status = "VARIANT_FOUND"
    elif min_distance <= 15:
        status = "POSSIBLY_RELATED"
    else:
        status = "UNIQUE_NO_MATCH"

    return {
        "mode": "perceptual_hash",
        "status": status,
        "query_phash": target_phash,
        "query_sha256": target_sha256,
        "hamming_distance": min_distance if min_distance <= 64 else None,
        "similarity_pct": similarity_pct,
        "matched_record": best_match if (best_match and min_distance <= 15) else None,
        "is_duplicate": min_distance <= 5,
    }


# ══════════════════════════════════════════════════════════════
# ENTERPRISE AUDIT POLICIES & FRAUD ANALYTICS ENDPOINTS
# ══════════════════════════════════════════════════════════════

FORENSIC_POLICIES = {
    "layer1_magic_bytes": "STRICT",
    "layer2_exif_messaging_mode": "RELAXED_REVIEW",
    "layer3_ela_sensitivity": "MEDIUM",
    "layer4_phash_hamming_cutoff": 5,
    "layer5_ai_inpainting_threshold": 75,
    "routing_auto_approve_floor": 80,
    "routing_surveyor_review_floor": 50,
    "alert_notifications_enabled": True,
}


@app.get("/api/policies")
async def get_policies():
    """Retrieve active forensic gatekeeper and routing policies."""
    return FORENSIC_POLICIES


@app.post("/api/policies")
async def update_policies(new_policies: dict):
    """Update active forensic gatekeeper policies."""
    FORENSIC_POLICIES.update(new_policies)
    return {"status": "success", "policies": FORENSIC_POLICIES}


@app.get("/api/analytics")
async def get_fraud_analytics():
    """Aggregate fraud analytics from actual audits and current claim records."""
    records = [
        {
            "claim_id": audit.get("claim_id"),
            "part": audit.get("image_label") or "Uploaded image",
            "verdict": audit.get("verdict"),
            "authenticity_score": audit.get("overall_score"),
            "timestamp": audit.get("timestamp"),
            "processing_time_ms": audit.get("processing_time_ms"),
            "risk_flags": audit.get("risk_flags") or [],
            "risk_flag_details": audit.get("risk_flag_details") or _risk_flag_details(
                audit.get("risk_flags") or [],
                audit.get("component_details"),
            ),
        }
        for audit in AUDIT_RECORDS.values()
    ]
    records.extend(
        {
            "claim_id": entry.get("claim_id"),
            "part": entry.get("damage_part"),
            "verdict": entry.get("verdict"),
            "authenticity_score": entry.get("authenticity_score"),
            "timestamp": entry.get("timestamp"),
            "risk_flags": entry.get("risk_flags") or [],
            "risk_flag_details": entry.get("risk_flag_details") or _risk_flag_details(
                entry.get("risk_flags") or [],
                {
                    "duplicate_check": {
                        "match_source": entry.get("claim_id"),
                    },
                },
            ),
        }
        for entry in HASH_REGISTRY
    )
    records.extend(
        {
            "claim_id": claim.get("claim_id"),
            "part": attempt.get("part_name"),
            "verdict": attempt.get("verdict"),
            "authenticity_score": attempt.get("overall_score"),
            "timestamp": attempt.get("timestamp"),
            "risk_flags": attempt.get("risk_flags") or [],
            "risk_flag_details": attempt.get("risk_flag_details") or _risk_flag_details(
                attempt.get("risk_flags") or [],
            ),
        }
        for claim in VEHICLE_CLAIMS.values()
        for attempt in claim.get("rejected_attempts", [])
    )

    total = len(records)
    fraudulent = sum(record["verdict"] == "FRAUD_REJECTED" for record in records)
    fraud_rate = round(fraudulent * 100 / total, 1) if total else 0

    vector_patterns = {
        "AI Inpainting / Diffusion": ("AI_DETECT",),
        "Duplicate Claim (pHash Match)": ("DUPLICATE_CLAIM",),
        "Photoshop / Pixel Splicing": ("ELA:", "EXIF:"),
        "Polyglot / Script Payload": ("FILE_REJECTED",),
    }
    fraud_vectors = []
    vector_counts = {}
    for label, patterns in vector_patterns.items():
        count = sum(
            any(
                pattern in flag
                for pattern in patterns
                for flag in record["risk_flags"]
            )
            for record in records
        )
        vector_counts[label] = count
        if count:
            fraud_vectors.append({
                "vector": label,
                "count": count,
                "percentage": round(count * 100 / total, 1) if total else 0,
                "severity": (
                    "HIGH" if count * 100 / total >= 50
                    else "MEDIUM" if count else "LOW"
                ) if total else "LOW",
            })

    layer_patterns = [
        ("Layer 1: Magic-Byte Sanitization", ("FILE_REJECTED",)),
        ("Layer 2: EXIF Hardware Sensor", ("EXIF:",)),
        ("Layer 3: Error Level Analysis (ELA)", ("ELA:",)),
        ("Layer 4: 2D-DCT Perceptual Hash", ("DUPLICATE_CLAIM",)),
        ("Layer 5: PRNU Noise Residual & AI", ("AI_DETECT",)),
    ]
    layer_performance = [
        {
            "layer": label,
            "flagged": sum(
                any(
                    pattern in flag
                    for pattern in patterns
                    for flag in record["risk_flags"]
                )
                for record in records
            ),
            "status": f"Analyzed {total} submission(s)" if total else "No analysis data available",
        }
        for label, patterns in layer_patterns
    ]

    components = {}
    for record in records:
        component = record["part"] or "Unspecified component"
        component_stats = components.setdefault(
            component,
            {"claim_ids": set(), "fraud_claim_ids": set()},
        )
        claim_id = record["claim_id"]
        if claim_id:
            component_stats["claim_ids"].add(claim_id)
            if record["verdict"] == "FRAUD_REJECTED":
                component_stats["fraud_claim_ids"].add(claim_id)

    component_risk = []
    for component, values in sorted(components.items()):
        claims = len(values["claim_ids"])
        fraud_count = len(values["fraud_claim_ids"])
        rate = fraud_count / claims if claims else 0
        component_risk.append({
            "part": component,
            "claims": claims,
            "fraud_count": fraud_count,
            "risk_level": "HIGH" if rate >= 0.5 else "MEDIUM" if rate > 0 else "LOW",
            "est_exposure": "No data available",
        })

    processing_times = [
        float(record["processing_time_ms"])
        for record in records
        if record.get("processing_time_ms") is not None
    ]
    return {
        "total_submissions": total,
        "fraud_count": fraudulent,
        "fraud_rate_pct": fraud_rate,
        "ai_inpainting_count": vector_counts["AI Inpainting / Diffusion"],
        "duplicate_count": vector_counts["Duplicate Claim (pHash Match)"],
        "fraud_vectors": fraud_vectors,
        "layer_performance": layer_performance if total else [],
        "component_risk": component_risk,
        "fraud_records": sorted(
            records,
            key=lambda record: record.get("timestamp") or "",
            reverse=True,
        ),
        "loss_prevention_summary": {
            "total_prevented_inr": "No data available",
            "false_positive_rate": "No data available",
            "avg_latency_ms": (
                round(sum(processing_times) / len(processing_times), 1)
                if processing_times else None
            ),
            "iso_compliance": "No data available",
        },
    }


if __name__ == "__main__":
    import uvicorn
    print("=" * 70)
    print("  AutoForensic — Enterprise Claims Verification Server Starting")
    print("  Access Portal: http://127.0.0.1:8000")
    print("=" * 70)
    uvicorn.run("web.app:app", host="0.0.0.0", port=8000, reload=True)


