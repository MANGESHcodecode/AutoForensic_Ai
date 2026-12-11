import hashlib
import json
import pytest
from tests.auth_helpers import authenticated_client

from forensics.cost_engine import ActuarialCostEngine, _depreciation_percent
from forensics.pricing_schemas import DamageItemInput, VehicleProfile
from forensics.pricing_service import (
    BoodmoSearchIndexProvider,
    PricingOrchestrator,
    SQLitePriceCache,
)
from web import app as web_app


def test_local_catalog_price_wins_before_search(tmp_path, monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    pricing = PricingOrchestrator(cache=SQLitePriceCache(str(tmp_path / "cache.sqlite3")))

    result = pricing.resolve_part_price(
        "Honda", "Jazz", 2020, "Hatchback", "front_bumper"
    )

    assert result.price_inr == 4450
    assert result.price_source == "LOCAL_OEM_CATALOG"
    assert result.matched_url.startswith("https://boodmo.com/catalog/")


def test_catalog_does_not_treat_front_glass_or_alloy_price_as_exact_tire_fitment(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    pricing = PricingOrchestrator(cache=SQLitePriceCache(str(tmp_path / "cache.sqlite3")))

    rear_glass = pricing.resolve_part_price(
        "Honda", "Jazz", 2020, "Hatchback", "rear_windshield"
    )
    tire = pricing.resolve_part_price(
        "Honda", "Jazz", 2020, "Hatchback", "tire"
    )

    assert rear_glass.price_source == "SEGMENT_ESTIMATE"
    assert tire.price_source == "SEGMENT_ESTIMATE"


def test_serper_price_is_written_to_cache_and_reused(tmp_path, monkeypatch):
    monkeypatch.setenv("SERPER_API_KEY", "test-key")
    cache = SQLitePriceCache(str(tmp_path / "cache.sqlite3"))
    provider = BoodmoSearchIndexProvider()
    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(
                {
                    "organic": [
                        {
                            "title": "Kia Sonet Front Bumper OEM",
                            "snippet": "Listed price ₹12,000",
                            "link": "https://boodmo.com/catalog/part-front-bumper/",
                        }
                    ]
                }
            ).encode()

    def fake_urlopen(request, timeout):
        calls.append((request, timeout))
        return FakeResponse()

    monkeypatch.setattr("forensics.pricing_service.urlopen", fake_urlopen)
    pricing = PricingOrchestrator(cache=cache, search_provider=provider)

    live = pricing.resolve_part_price(
        "Kia", "Sonet", 2022, "Compact Sedan / Sub-4m SUV", "front_bumper"
    )
    cached = pricing.resolve_part_price(
        "Kia", "Sonet", 2022, "Compact Sedan / Sub-4m SUV", "front_bumper"
    )

    assert live.price_inr == 12000
    assert live.price_source == "LIVE_BOODMO_INDEX"
    assert cached.price_inr == live.price_inr
    assert cached.price_source == "CACHED_BOODMO_INDEX"
    assert cached.cache_status == "HIT"
    assert len(calls) == 1
    assert calls[0][1] <= 4


def test_segment_fallback_uses_catalog_observations_and_unpriced_category_stays_empty(
    tmp_path, monkeypatch
):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    pricing = PricingOrchestrator(cache=SQLitePriceCache(str(tmp_path / "cache.sqlite3")))

    estimated = pricing.resolve_part_price(
        "Kia", "Sonet", 2024, "Hatchback", "front_bumper"
    )
    unavailable = pricing.resolve_part_price(
        "Kia", "Sonet", 2024, "Hatchback", "engine_mechanical"
    )

    assert estimated.price_source == "SEGMENT_ESTIMATE"
    assert estimated.price_inr is not None
    assert "derived from the median local catalog price" in estimated.note
    assert unavailable.price_inr is None
    assert unavailable.price_source is None


def test_segment_multiplier_is_applied_to_the_catalog_derived_base(tmp_path, monkeypatch):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    pricing = PricingOrchestrator(cache=SQLitePriceCache(str(tmp_path / "cache.sqlite3")))

    hatchback = pricing.resolve_part_price(
        "Kia", "Sonet", 2024, "Hatchback", "front_bumper"
    )
    luxury = pricing.resolve_part_price(
        "Kia", "Sonet", 2024, "Luxury", "front_bumper"
    )

    assert luxury.price_inr == round(hatchback.price_inr * 3.5, 2)


@pytest.mark.parametrize(
    "age, expected",
    [
        (0.5, 0),
        (0.75, 5),
        (1.5, 10),
        (2.5, 15),
        (3.5, 25),
        (4.5, 35),
        (6, 40),
        (11, 50),
    ],
)
def test_metal_depreciation_schedule(age, expected):
    assert _depreciation_percent("metal", age, False) == expected


def test_material_depreciation_zero_dep_override_and_actuarial_totals(tmp_path):
    assert _depreciation_percent("plastic_rubber", 2, False) == 50
    assert _depreciation_percent("glass", 8, False) == 0
    assert _depreciation_percent("metal", 8, True) == 0

    vehicle = VehicleProfile(
        make="Honda",
        model="Jazz",
        year=2020,
        segment="Hatchback",
        engine_cc=1200,
        vehicle_age_years=6,
        current_ncb_percent=20,
        annual_od_premium_inr=10000,
    )
    engine = ActuarialCostEngine(
        PricingOrchestrator(
            cache=SQLitePriceCache(str(tmp_path / "glass-cache.sqlite3"))
        )
    )
    estimate = engine.estimate(
        vehicle,
        [
            DamageItemInput(
                part_category="Front Windshield",
                damage_class="glass_shatter",
                severity="severe",
            )
        ],
        claim_id="claim-glass",
    )

    line = estimate["items"][0]
    assert line["price_source"] == "LOCAL_OEM_CATALOG"
    assert line["part_mrp_inr"] == 8950
    assert line["depreciation_percent"] == 0
    assert estimate["subtotal_inr"] == 10250
    assert estimate["total_gst_inr"] == 1845
    assert estimate["gross_total_inr"] == 12095
    assert estimate["compulsory_deductible_inr"] == 1000
    assert estimate["insurer_payable_inr"] == 11095
    assert estimate["policyholder_payable_inr"] == 1000
    assert estimate["estimated_ncb_loss_inr"] == 2000
    assert estimate["claim_recommendation"] == "CLAIM_RECOMMENDED"
    assert len(estimate["estimate_sha256"]) == 64


def test_replacement_estimate_applies_depreciation_once_and_flags_structural_damage(
    tmp_path,
):
    vehicle = VehicleProfile(
        make="Honda",
        model="Jazz",
        year=2020,
        segment="Hatchback",
        engine_cc=1600,
        vehicle_age_years=6,
        has_zero_dep=False,
    )
    estimate = ActuarialCostEngine(
        PricingOrchestrator(
            cache=SQLitePriceCache(str(tmp_path / "replacement-cache.sqlite3"))
        )
    ).estimate(
        vehicle,
        [
            DamageItemInput(
                part_category="Front Bumper",
                damage_class="dent",
                severity="severe",
                depth_delta_z_cm=4.2,
                labor_hours=2,
                manual_part_price_inr=10000,
            )
        ],
    )
    line = estimate["items"][0]

    assert line["recommended_action"] == "MANUAL_SURVEY_REQUIRED"
    assert line["repair_or_replace_action"] == "REPLACE"
    assert line["depreciation_deduction_inr"] == 5000
    assert line["subtotal_inr"] == 11300
    assert line["gst_18_inr"] == 2034
    assert line["total_line_inr"] == 13334
    assert estimate["gross_total_inr"] == 13334
    assert estimate["insurer_payable_inr"] == 6334


def test_missing_vehicle_age_does_not_assume_zero_metal_depreciation(tmp_path):
    estimate = ActuarialCostEngine(
        PricingOrchestrator(
            cache=SQLitePriceCache(str(tmp_path / "unknown-age-cache.sqlite3"))
        )
    ).estimate(
        VehicleProfile(make="Honda", model="Jazz", engine_cc=1197),
        [
            DamageItemInput(
                part_category="Front Left Fender",
                damage_class="dent",
                severity="severe",
            )
        ],
    )

    item = estimate["items"][0]
    assert item["depreciation_percent"] is None
    assert item["depreciation_deduction_inr"] == 0
    assert estimate["requires_manual_review"] is True
    assert any("Vehicle age is missing" in reason for reason in estimate["manual_review_reasons"])


def test_pricing_api_exposes_catalog_and_estimate_digest(monkeypatch, authenticated_client):
    monkeypatch.delenv("SERPER_API_KEY", raising=False)
    client = authenticated_client

    catalog_response = client.get("/api/v1/pricing/catalog/vehicles")
    assert catalog_response.status_code == 200
    catalog = catalog_response.json()
    assert any(vehicle["model"] == "Jazz" for vehicle in catalog["vehicles"])
    assert "front_bumper" in catalog["part_categories"]

    lookup_response = client.post(
        "/api/v1/pricing/lookup",
        json={
            "make": "Honda",
            "model": "Jazz",
            "year": 2020,
            "segment": "Hatchback",
            "part_category": "front_bumper",
        },
    )
    assert lookup_response.status_code == 200
    assert lookup_response.json()["price_inr"] == 4450
    assert lookup_response.json()["pricing_tier"] == "LOCAL_OEM_CATALOG"

    estimate_response = client.post(
        "/api/v1/pricing/estimate",
        json={
            "claim_id": "api-estimate",
            "vehicle": {
                "make": "Honda",
                "model": "Jazz",
                "year": 2020,
                "segment": "Hatchback",
            },
            "damages": [
                {
                    "part_category": "Front Bumper",
                    "damage_class": "scratch",
                    "severity": "minor",
                }
            ],
        },
    )
    assert estimate_response.status_code == 200
    estimate = estimate_response.json()
    assert estimate["items"][0]["recommended_action"] == "REPAIR"
    assert estimate["items"][0]["price_source"] == "NO_REPLACEMENT_PART"
    assert len(estimate["estimate_sha256"]) == 64
    assert estimate["pricing_timestamp_ist"].endswith("+05:30")
    assert hashlib.sha256(
        json.dumps(
            {key: value for key, value in estimate.items() if key != "estimate_sha256"},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest() == estimate["estimate_sha256"]
