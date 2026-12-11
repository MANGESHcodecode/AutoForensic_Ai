from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from tests.auth_helpers import authenticated_client

from forensics.cost_estimator import RepairCostEstimator
from forensics.boodmo_catalog import lookup_boodmo_part
from forensics.pipeline import ForensicPipeline
from web import app as web_app


def test_missing_detections_produce_an_empty_estimate():
    report = RepairCostEstimator().estimate(
        claim_id="claim-empty",
        image_name="vehicle-with-damage.jpg",
        part_name="Front Bumper",
        vehicle_model="Honda Jazz",
    ).to_dict()

    assert report["items"] == []
    assert report["subtotal"] == 0
    assert report["tax_amount"] == 0
    assert report["grand_total"] == 0


def test_catalog_estimate_includes_labour_and_gst():
    assert lookup_boodmo_part(
        vehicle_name="Honda City V Petrol",
        part_name="Front Bumper",
    ) is None
    assert lookup_boodmo_part(
        vehicle_name="Honda Jazz",
        part_name="Left Front Door",
    ).boodmo_mrp_inr == 9850

    report = RepairCostEstimator().estimate(
        claim_id="claim-cost",
        detected_damages=[
            {
                "class": "dent",
                "area_cm2": 100,
                "depth_cm": 1.2,
                "confidence": 0.9,
            }
        ],
        part_name="Front Bumper",
        vehicle_model="Honda Jazz",
        vehicle_year="2020",
    ).to_dict()

    item = report["items"][0]
    assert item["labor_hours"] == 1
    assert item["labor_cost"] == 650
    assert item["total_cost"] == 5100
    assert report["total_parts_cost"] == 4450
    assert report["total_labor_cost"] == 650
    assert report["subtotal"] == 5100
    assert report["tax_gst_pct"] == 18
    assert report["tax_amount"] == 918
    assert report["grand_total"] == 6018
    assert report["pricing_complete"] is True
    assert item["catalog_url"].startswith("https://boodmo.com/")


@pytest.mark.parametrize(
    "part_name, expected_price",
    [
        ("Left Rear Door", 9200),
        ("Rear Bumper", 4180),
        ("Wheel / Rim / Tire", 6750),
        ("Windshield / Window Glass", 8950),
    ],
)
def test_screenshot_components_resolve_to_vehicle_catalog_prices(part_name, expected_price):
    part = lookup_boodmo_part(
        vehicle_name="Honda Jazz",
        part_name=part_name,
        vehicle_year="2020",
    )
    assert part is not None
    assert part.boodmo_mrp_inr == expected_price


def test_unknown_year_shows_catalog_price_as_provisional():
    report = RepairCostEstimator().estimate(
        claim_id="claim-year-unverified",
        detected_damages=[{"class": "dent", "area_cm2": 100, "confidence": 0.9}],
        part_name="Rear Bumper",
        vehicle_model="Honda Jazz",
    ).to_dict()

    item = report["items"][0]
    assert item["parts_cost"] == 4180
    assert item["total_cost"] == 4830
    assert item["pricing_note"]
    assert report["pricing_complete"] is False
    assert report["pricing_issues"] == [item["pricing_note"]]


def test_out_of_range_model_year_does_not_use_catalog_price():
    report = RepairCostEstimator().estimate(
        claim_id="claim-year-out-of-range",
        detected_damages=[{"class": "dent", "area_cm2": 100, "confidence": 0.9}],
        part_name="Rear Bumper",
        vehicle_model="Honda Jazz",
        vehicle_year="2025",
    ).to_dict()

    item = report["items"][0]
    assert item["parts_cost"] == 0
    assert "covers 2015-2022" in item["pricing_note"]
    assert report["pricing_complete"] is False


@pytest.mark.parametrize(
    "damage_class,part_name,expected_action,expected_parts,expected_hours",
    [
        ("dent", "Rear Bumper", "REPAIR", 0, 2.5),
        ("glass_shatter", "Windshield / Window Glass", "REPLACE", 8950, 2.0),
    ],
)
def test_assessment_api_uses_one_shared_catalog_actuarial_estimate(
    monkeypatch, tmp_path, damage_class, part_name, expected_action,
    expected_parts, expected_hours, authenticated_client,
):
    class DamageDetectorStub:
        def detect(self, **kwargs):
            return {
                "annotated_path": None,
                "detections": [
                    {"class": damage_class, "area_cm2": 100, "confidence": 0.9}
                ],
                "total_detected": 1,
            }

        def get_masks_for_depth(self, result):
            return []

    class DepthEstimatorStub:
        def estimate_depth(self, **kwargs):
            return {"heatmap_path": None, "depth_map": None}

    image_path = tmp_path / "assessed-part.jpg"
    image_path.write_bytes(b"test")
    claim = {
        "claim_id": "claim-assessment-price",
        "vehicle": {"make_model": "Honda Jazz", "year": "2020"},
        "verified_parts": [
            {
                "part_id": "part-1",
                "part_name": part_name,
                "damage_type": damage_class,
                "filename": image_path.name,
                "raw_path": str(image_path),
                "image_url": f"/static/artifacts/{image_path.name}",
            }
        ],
        "tax_gst_pct": 18,
        "total_parts_cost": 0,
        "total_labor_cost": 0,
        "total_labor_hours": 0,
        "subtotal": 0,
        "tax_gst_amount": 0,
        "grand_total": 0,
        "labor_rate_per_hour": 650,
    }
    monkeypatch.setattr(web_app, "VEHICLE_CLAIMS", {claim["claim_id"]: claim})
    monkeypatch.setattr(web_app, "ARTIFACTS_DIR", tmp_path)
    monkeypatch.setattr(web_app, "damage_detector", DamageDetectorStub())
    monkeypatch.setattr(web_app, "depth_estimator", DepthEstimatorStub())

    response = authenticated_client.post(
        "/api/vehicle-claim/assess-part",
        data={"claim_id": claim["claim_id"], "part_id": "part-1"},
    )

    assert response.status_code == 200
    result = response.json()
    item = result["part_record"]["cost_breakdown"]["items"][0]
    expected_labor = expected_hours * 650
    expected_subtotal = expected_parts + expected_labor
    expected_gst = round(expected_subtotal * 0.18, 2)
    expected_total = expected_subtotal + expected_gst
    assert item["parts_cost"] == expected_parts
    assert item["labor_hours"] == expected_hours
    assert item["labor_cost"] == expected_labor
    assert item["total_cost"] == expected_subtotal
    assert result["vehicle_claim"]["total_parts_cost"] == expected_parts
    assert result["vehicle_claim"]["subtotal"] == expected_subtotal
    assert result["vehicle_claim"]["tax_gst_amount"] == expected_gst
    assert result["vehicle_claim"]["grand_total"] == expected_total
    assert result["vehicle_claim"]["pricing_complete"] is True
    actuarial = result["vehicle_claim"]["actuarial_estimate"]
    assert actuarial["items"][0]["repair_or_replace_action"] == expected_action
    assert actuarial["items"][0]["part_mrp_inr"] == expected_parts
    assert actuarial["subtotal_inr"] == result["vehicle_claim"]["subtotal"]
    assert actuarial["total_gst_inr"] == result["vehicle_claim"]["tax_gst_amount"]
    assert actuarial["gross_total_inr"] == result["vehicle_claim"]["grand_total"]
    assert len(actuarial["estimate_sha256"]) == 64
    assert (
        result["part_record"]["actuarial_estimate_sha256"]
        == result["part_record"]["actuarial_estimate"]["estimate_sha256"]
    )


def test_unpriced_component_uses_labour_and_requires_manual_parts_price():
    report = RepairCostEstimator().estimate(
        claim_id="claim-unpriced",
        detected_damages=[
            {
                "class": "dent",
                "area_cm2": 120,
                "depth_cm": 0.4,
                "confidence": 0.9,
            }
        ],
        part_name="Engine / Mechanical",
        vehicle_model="Honda Jazz",
    ).to_dict()

    assert report["items"][0]["parts_cost"] == 0
    assert report["items"][0]["labor_hours"] == 1.2
    assert report["items"][0]["labor_cost"] == 780
    assert report["requires_manual_surveyor"] is True
    assert report["pricing_provider"] == "Surveyor pricing required"
    assert "parts cost is zero" in report["safety_warnings"][0]


@pytest.mark.parametrize(
    "part_name, expected_type",
    [
        ("Left Rear Door", "door_rear"),
        ("Side Window Glass", None),
        ("Engine / Mechanical", None),
        ("ADAS Sensor", None),
    ],
)
def test_component_resolver_does_not_assign_unrelated_catalog_prices(
    part_name, expected_type
):
    part = lookup_boodmo_part("Honda Jazz", part_name)
    if expected_type is None:
        assert part is None
    else:
        assert part.part_type == expected_type


@pytest.mark.parametrize("score, registered", [(64.9, False), (65.0, True)])
def test_vehicle_hash_registry_requires_65_percent_and_records_ist(
    monkeypatch, tmp_path, score, registered, authenticated_client
):
    class HashRecorder:
        def __init__(self):
            self.registered = []

        def register_hash(self, value, source):
            self.registered.append((value, source))

        def unregister_hash(self, value):
            pass

    class PipelineStub:
        def __init__(self):
            self.phash_hasher = HashRecorder()

        def verify(self, *args, **kwargs):
            return SimpleNamespace(
                verdict="SUSPICIOUS_REVIEW",
                overall_score=score,
                risk_flags=["EXIF: NO_CAMERA_HARDWARE: Camera make/model metadata is absent."],
                file_validation={"is_valid": True, "warnings": []},
                exif_analysis={
                    "risk_flags": [
                        "NO_CAMERA_HARDWARE: Camera make/model metadata is absent."
                    ]
                },
                ela_analysis={"risk_flags": []},
                duplicate_check=None,
                ai_detection={"risk_flags": []},
                phash_result={"hash_hex": "1234567890abcdef"},
                image_sha256="a" * 64,
                ela_heatmap_path=None,
                ela_composite_path=None,
                ai_heatmap_path=None,
            )

    pipeline_stub = PipelineStub()
    claim = {
        "claim_id": "claim-hash-filter",
        "customer": {"name": "Example", "policy_no": "P-1", "contact": ""},
        "vehicle": {"registration_no": "XX", "make_model": "Honda Jazz", "year": ""},
        "created_at": web_app._now_ist(),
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
        "labor_rate_per_hour": 650.0,
        "authenticity_percentage": None,
    }
    monkeypatch.setattr(web_app, "pipeline", pipeline_stub)
    monkeypatch.setattr(web_app, "VEHICLE_CLAIMS", {claim["claim_id"]: claim})
    monkeypatch.setattr(web_app, "HASH_REGISTRY", [])
    monkeypatch.setattr(web_app, "ARTIFACTS_DIR", tmp_path)

    response = authenticated_client.post(
        "/api/vehicle-claim/verify-part",
        data={"claim_id": claim["claim_id"], "part_name": "Front Bumper", "damage_type": "dent"},
        files={"file": ("bumper.jpg", b"test image", "image/jpeg")},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["part_record"]["authenticity_percentage"] == score
    assert result["vehicle_claim"]["authenticity_percentage"] == score
    assert bool(web_app.HASH_REGISTRY) is registered
    assert bool(pipeline_stub.phash_hasher.registered) is registered
    assert result["part_record"]["verified_at"].endswith(" IST")
    if registered:
        assert web_app.HASH_REGISTRY[0]["timestamp"].endswith(" IST")
    assert result["part_record"]["risk_flag_details"][0]["reason"] == (
        "NO_CAMERA_HARDWARE: Camera make/model metadata is absent."
    )


def test_pipeline_report_timestamp_has_ist_offset():
    report = ForensicPipeline(save_artifacts=False).verify(b"not an image")

    report_time = datetime.fromisoformat(report.timestamp)
    assert report_time.utcoffset() == timedelta(hours=5, minutes=30)


def test_analytics_starts_empty_and_preserves_endpoint_shape(monkeypatch, authenticated_client):
    monkeypatch.setattr(web_app, "AUDIT_RECORDS", {})
    monkeypatch.setattr(web_app, "HASH_REGISTRY", [])
    monkeypatch.setattr(web_app, "VEHICLE_CLAIMS", {})

    client = authenticated_client
    response = client.get("/api/analytics")

    assert response.status_code == 200
    analytics = response.json()
    assert analytics["total_submissions"] == 0
    assert analytics["fraud_count"] == 0
    assert analytics["fraud_vectors"] == []
    assert analytics["layer_performance"] == []
    assert analytics["component_risk"] == []
    assert analytics["fraud_records"] == []
    assert analytics["loss_prevention_summary"]["total_prevented_inr"] == "No data available"

    stats = client.get("/api/stats").json()
    assert stats["total_claims_processed"] == 0
    assert stats["fraud_attempts_blocked"] == 0
    assert stats["estimated_fraud_loss_prevented_inr"] == "No data available"

    demos = client.get("/api/demo-samples").json()
    assert demos == {"samples": []}

    dashboard = client.get("/").text
    assert "Claims Analyzed" not in dashboard
    assert "actuarialEstimatePanel" not in dashboard
    assert 'id="vehicleCostTableBody"' in dashboard
    assert 'id="vehCostInsurerPayable"' in dashboard
    assert 'id="vehCostPolicyholderPayable"' in dashboard
    assert 'id="regStatTotal">0</div>' in dashboard
    assert 'id="regStatAuthentic">0</div>' in dashboard
    assert 'id="regStatDuplicates">0</div>' in dashboard
    assert 'id="regStatReviews">0</div>' in dashboard
    for category in (
        "Exterior / Body Panels",
        "Glass & Mirrors",
        "Lighting",
        "Bumpers & Grilles",
        "Doors & Trunk",
        "Wheels & Tires",
        "Engine & Mechanical",
        "Suspension & Steering",
        "Interior",
        "Electrical / Sensors",
    ):
        assert category in dashboard


def test_manual_cost_uses_shared_estimate_and_excludes_parts_for_repair(monkeypatch, authenticated_client):
    claim = {
        "claim_id": "claim-manual",
        "verified_parts": [{"part_id": "part-1", "part_name": "Front Bumper"}],
    }
    monkeypatch.setattr(web_app, "VEHICLE_CLAIMS", {claim["claim_id"]: claim})
    client = authenticated_client

    response = client.post(
        "/api/vehicle-claim/manual-cost",
        data={
            "claim_id": claim["claim_id"],
            "part_id": "part-1",
            "parts_cost": "500",
            "labor_hours": "2",
        },
    )

    assert response.status_code == 200
    result = response.json()["vehicle_claim"]
    assert result["total_labor_cost"] == 1300
    assert result["total_parts_cost"] == 0
    assert result["subtotal"] == 1300
    assert result["tax_gst_amount"] == 234
    assert result["grand_total"] == 1534
    manual_actuarial_item = result["actuarial_estimate"]["items"][0]
    assert manual_actuarial_item["part_mrp_inr"] == 0
    assert manual_actuarial_item["labor_hours"] == 2
    assert manual_actuarial_item["price_source"] == "NO_REPLACEMENT_PART"


def test_manual_replacement_uses_entered_parts_price_in_shared_estimate(monkeypatch, authenticated_client):
    claim = {
        "claim_id": "claim-manual-replacement",
        "verified_parts": [{"part_id": "part-1", "part_name": "Front Bumper"}],
    }
    monkeypatch.setattr(web_app, "VEHICLE_CLAIMS", {claim["claim_id"]: claim})
    response = authenticated_client.post(
        "/api/vehicle-claim/manual-cost",
        data={
            "claim_id": claim["claim_id"],
            "part_id": "part-1",
            "damage_type": "dent",
            "recommended_action": "Replace bumper",
            "parts_cost": "500",
            "labor_hours": "2",
        },
    )

    assert response.status_code == 200
    result = response.json()["vehicle_claim"]
    item = result["actuarial_estimate"]["items"][0]
    assert item["repair_or_replace_action"] == "REPLACE"
    assert item["part_mrp_inr"] == 500
    assert item["price_source"] == "MANUAL_USER_INPUT"
    assert result["grand_total"] == 2124


def test_analytics_uses_recorded_claim_verdicts(monkeypatch, authenticated_client):
    audit = {
        "claim_id": "claim-recorded",
        "image_label": "Front Bumper",
        "verdict": "FRAUD_REJECTED",
        "overall_score": 23.5,
        "timestamp": "2026-12-09 12:00:00 UTC",
        "risk_flags": ["AI_DETECT: generated content"],
    }
    monkeypatch.setattr(web_app, "AUDIT_RECORDS", {"claim-recorded": audit})
    monkeypatch.setattr(web_app, "HASH_REGISTRY", [])
    monkeypatch.setattr(web_app, "VEHICLE_CLAIMS", {})

    analytics = authenticated_client.get("/api/analytics").json()

    assert analytics["total_submissions"] == 1
    assert analytics["fraud_count"] == 1
    assert analytics["fraud_rate_pct"] == 100
    assert analytics["ai_inpainting_count"] == 1
    assert analytics["fraud_records"][0]["authenticity_score"] == 23.5
    assert analytics["fraud_records"][0]["risk_flag_details"][0]["reason"] == (
        "generated content"
    )
