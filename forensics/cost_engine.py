"""Indicative actuarial repair estimate calculations and audit digest."""

import hashlib
import json
import logging
from datetime import datetime
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

from forensics.pricing_schemas import DamageItemInput, VehicleProfile
from forensics.pricing_service import (
    PART_MATERIALS,
    PricingOrchestrator,
    boodmo_search_url,
    normalize_part_category,
)


logger = logging.getLogger("autoforensic.cost_engine")
IST = ZoneInfo("Asia/Kolkata")
GST_RATE = 0.18
DEFAULT_LABOR_RATE_INR = 650.0
STANDARD_DEDUCTIBLE_SMALL_ENGINE_INR = 1000.0
STANDARD_DEDUCTIBLE_LARGE_ENGINE_INR = 2000.0

METAL_DEPRECIATION = (
    (0.5, 0),
    (1, 5),
    (2, 10),
    (3, 15),
    (4, 25),
    (5, 35),
    (10, 40),
    (float("inf"), 50),
)

DEFAULT_HOURS = {
    "front_bumper": {"REPAIR": 2.5, "REPLACE": 1.5},
    "rear_bumper": {"REPAIR": 2.5, "REPLACE": 1.5},
    "bonnet_hood": {"REPAIR": 2.8, "REPLACE": 2.0},
    "front_left_fender": {"REPAIR": 2.2, "REPLACE": 1.5},
    "front_right_fender": {"REPAIR": 2.2, "REPLACE": 1.5},
    "front_left_door": {"REPAIR": 2.5, "REPLACE": 2.5},
    "front_right_door": {"REPAIR": 2.5, "REPLACE": 2.5},
    "rear_left_door": {"REPAIR": 2.5, "REPLACE": 2.2},
    "rear_right_door": {"REPAIR": 2.5, "REPLACE": 2.2},
    "left_quarter_panel": {"REPAIR": 3.5, "REPLACE": 3.5},
    "right_quarter_panel": {"REPAIR": 3.5, "REPLACE": 3.5},
    "boot_tailgate": {"REPAIR": 3.0, "REPLACE": 2.5},
    "roof_panel": {"REPAIR": 4.0, "REPLACE": 4.0},
    "front_windshield": {"REPAIR": 0.0, "REPLACE": 2.0},
    "rear_windshield": {"REPAIR": 0.0, "REPLACE": 2.0},
    "side_window_glass": {"REPAIR": 0.0, "REPLACE": 1.5},
    "headlamp_assembly": {"REPAIR": 0.0, "REPLACE": 1.2},
    "taillamp_assembly": {"REPAIR": 0.0, "REPLACE": 0.8},
    "fog_lamp": {"REPAIR": 0.0, "REPLACE": 1.0},
    "side_mirror_orvm": {"REPAIR": 0.8, "REPLACE": 0.8},
    "front_grille": {"REPAIR": 1.0, "REPLACE": 1.0},
    "alloy_wheel_rim": {"REPAIR": 0.8, "REPLACE": 0.8},
    "tire": {"REPAIR": 0.5, "REPLACE": 0.5},
    "engine_mechanical": {"REPAIR": 2.0, "REPLACE": 2.0},
    "suspension_steering": {"REPAIR": 2.0, "REPLACE": 2.0},
    "interior": {"REPAIR": 1.5, "REPLACE": 1.5},
    "electrical_sensors": {"REPAIR": 1.0, "REPLACE": 1.0},
}

NON_DEPRECIABLE_MATERIALS = {"glass"}
FIFTY_PERCENT_MATERIALS = {"plastic_rubber", "lamp_assembly"}


def _now_ist() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _vehicle_age(profile: VehicleProfile) -> Optional[float]:
    if profile.vehicle_age_years is not None:
        return float(profile.vehicle_age_years)
    if profile.year is None:
        return None
    return max(0.0, float(datetime.now(IST).year - profile.year))


def _depreciation_percent(
    material: str, vehicle_age: Optional[float], zero_dep: bool
) -> Optional[float]:
    if zero_dep or material in NON_DEPRECIABLE_MATERIALS:
        return 0.0
    if material in FIFTY_PERCENT_MATERIALS:
        return 50.0
    if vehicle_age is None:
        return None
    for maximum_age, percentage in METAL_DEPRECIATION:
        if vehicle_age <= maximum_age:
            return float(percentage)
    return 50.0


def _action_for_damage(damage: DamageItemInput) -> tuple:
    damage_class = damage.damage_class
    depth = damage.depth_delta_z_cm or 0.0
    severe = damage.severity == "severe"
    manual_survey = depth >= 4.0
    if damage.action_override:
        action = damage.action_override
    elif damage_class in {"glass_shatter", "lamp_broken", "tire_flat"}:
        action = "REPLACE"
    elif damage_class in {"dent", "crack"} and (depth >= 3.5 or severe):
        action = "REPLACE"
    else:
        action = "REPAIR"
    return action, manual_survey


class ActuarialCostEngine:
    """Calculates a transparent, indicative estimate from resolved part pricing."""

    def __init__(
        self,
        pricing: Optional[PricingOrchestrator] = None,
        labor_rate_per_hour_inr: float = DEFAULT_LABOR_RATE_INR,
    ):
        self.pricing = pricing or PricingOrchestrator()
        self.labor_rate_per_hour_inr = float(labor_rate_per_hour_inr)

    def estimate(
        self,
        vehicle: VehicleProfile,
        damages: Iterable[DamageItemInput],
        claim_id: Optional[str] = None,
    ) -> dict:
        items = []
        for index, damage in enumerate(damages, start=1):
            items.append(self._estimate_item(index, vehicle, damage))
        return self._summarize(vehicle, items, claim_id)

    def aggregate(self, vehicle: VehicleProfile, estimates: Iterable[dict], claim_id: str) -> dict:
        items = []
        for estimate in estimates:
            items.extend(
                dict(item) for item in (estimate.get("items") or [])
            )
        for index, item in enumerate(items, start=1):
            item["damage_id"] = index
        return self._summarize(vehicle, items, claim_id)

    def _estimate_item(
        self, index: int, vehicle: VehicleProfile, damage: DamageItemInput
    ) -> dict:
        category = normalize_part_category(damage.part_category)
        action, manual_survey = _action_for_damage(damage)
        material = PART_MATERIALS.get(category, "metal")
        verify_url = boodmo_search_url(vehicle.make, vehicle.model, category)
        resolution = None

        if action == "REPLACE" and damage.manual_part_price_inr is None:
            resolution = self.pricing.resolve_part_price(
                make=vehicle.make,
                model=vehicle.model,
                year=vehicle.year,
                segment=vehicle.segment,
                part_category=category,
            )

        if action == "REPLACE" and damage.manual_part_price_inr is not None:
            part_mrp = float(damage.manual_part_price_inr)
            price_source = "MANUAL_USER_INPUT"
            confidence = 1.0
            verify_url = resolution.matched_url if resolution and resolution.matched_url else verify_url
            pricing_note = "Part price entered or adjusted by the user."
        elif action != "REPLACE":
            part_mrp = 0.0
            price_source = "NO_REPLACEMENT_PART"
            confidence = 1.0
            pricing_note = (
                "No replacement part price is included for a repair action."
                if damage.manual_part_price_inr is None
                else "Entered part price was excluded because the selected action is repair."
            )
        elif resolution is not None:
            part_mrp = resolution.price_inr
            price_source = resolution.price_source
            confidence = resolution.confidence
            verify_url = resolution.matched_url or resolution.boodmo_verify_url
            pricing_note = resolution.note
        else:
            part_mrp = None
            price_source = None
            confidence = 0.0
            pricing_note = "No price could be resolved; enter a verified supplier or surveyor price."

        actual_part_price = float(part_mrp or 0.0)
        default_hours = DEFAULT_HOURS.get(category, {}).get(action, 1.5)
        labor_hours = (
            float(damage.labor_hours)
            if damage.labor_hours is not None
            else default_hours
        )
        labor_rate = self.labor_rate_per_hour_inr
        labor_cost = (
            round(float(damage.manual_labor_cost_inr), 2)
            if damage.manual_labor_cost_inr is not None
            else round(labor_hours * labor_rate, 2)
        )

        age = _vehicle_age(vehicle)
        depreciation_percent = (
            _depreciation_percent(material, age, vehicle.has_zero_dep)
            if action == "REPLACE"
            else 0.0
        )
        depreciation_deduction = (
            round(actual_part_price * depreciation_percent / 100, 2)
            if depreciation_percent is not None
            else 0.0
        )
        net_part_cost = round(actual_part_price - depreciation_deduction, 2)
        paint_cost = 0.0
        subtotal = round(actual_part_price + labor_cost + paint_cost, 2)
        gst = round(subtotal * GST_RATE, 2)
        total_line = round(subtotal + gst, 2)

        notes = []
        if pricing_note:
            notes.append(pricing_note)
        if damage.surveyor_notes:
            notes.append(damage.surveyor_notes)
        if manual_survey:
            notes.append(
                "MiDaS depth delta is at least 4 cm; structural intrusion requires manual survey."
            )
        if action == "REPLACE" and depreciation_percent is None:
            notes.append(
                "Vehicle age is unavailable; metal-part depreciation requires manual confirmation."
            )
        if action in {"REPAIR", "REPLACE"} and material == "metal":
            notes.append(
                "Paint-material charges are not included because no verified paint rate is configured."
            )
        return {
            "damage_id": index,
            "part_category": category,
            "part_id": damage.part_id,
            "damage_class": damage.damage_class,
            "area_cm2": damage.area_cm2,
            "depth_delta_z_cm": damage.depth_delta_z_cm,
            "severity": damage.severity,
            "material_type": material,
            "recommended_action": "MANUAL_SURVEY_REQUIRED" if manual_survey else action,
            "repair_or_replace_action": action,
            "manual_survey_required": manual_survey,
            "part_mrp_inr": round(actual_part_price, 2) if part_mrp is not None else None,
            "depreciation_percent": depreciation_percent,
            "depreciation_deduction_inr": depreciation_deduction,
            "net_part_cost_inr": net_part_cost,
            "labor_hours": round(labor_hours, 2),
            "labor_rate_per_hour_inr": labor_rate,
            "labor_cost_inr": labor_cost,
            "paint_cost_inr": paint_cost,
            "subtotal_inr": subtotal,
            "gst_18_inr": gst,
            "total_line_inr": total_line,
            "price_source": price_source,
            "confidence": round(confidence, 3),
            "boodmo_verify_url": verify_url,
            "pricing_note": pricing_note,
            "notes": notes,
        }

    def _summarize(
        self, vehicle: VehicleProfile, items: list, claim_id: Optional[str]
    ) -> dict:
        subtotal = round(sum(float(item["subtotal_inr"]) for item in items), 2)
        total_gst = round(sum(float(item["gst_18_inr"]) for item in items), 2)
        gross_total = round(subtotal + total_gst, 2)
        total_depreciation = round(
            sum(float(item["depreciation_deduction_inr"]) for item in items), 2
        )
        deductible = (
            STANDARD_DEDUCTIBLE_SMALL_ENGINE_INR
            if vehicle.engine_cc <= 1500
            else STANDARD_DEDUCTIBLE_LARGE_ENGINE_INR
        )
        insurer_payable = max(0.0, round(gross_total - total_depreciation - deductible, 2))
        policyholder_payable = round(gross_total - insurer_payable, 2)

        estimated_ncb_loss = None
        if not items:
            recommendation = "NO_DAMAGES_TO_ESTIMATE"
            advisory = "No damage items were supplied; no claim-versus-out-of-pocket comparison was made."
        elif vehicle.annual_od_premium_inr is not None:
            estimated_ncb_loss = round(
                vehicle.annual_od_premium_inr * vehicle.current_ncb_percent / 100, 2
            )
            recommendation = (
                "CLAIM_RECOMMENDED"
                if insurer_payable > estimated_ncb_loss
                else "PAY_OUT_OF_POCKET"
            )
            advisory = (
                f"Indicative comparison: insurer payout ₹{insurer_payable:,.2f} versus "
                f"estimated NCB impact ₹{estimated_ncb_loss:,.2f}. Verify policy-specific "
                "NCB rules and claim consequences before deciding."
            )
        else:
            recommendation = "INSUFFICIENT_NCB_DATA"
            advisory = (
                "Enter the annual own-damage premium to compare the estimated insurer "
                "payout with the supplied NCB assumption."
            )

        unresolved = [
            item["part_category"]
            for item in items
            if item["repair_or_replace_action"] == "REPLACE"
            and item["part_mrp_inr"] is None
        ]
        manual_review_reasons = []
        if unresolved:
            manual_review_reasons.append(
                "A replacement part has no resolved price."
            )
        if any(item["depreciation_percent"] is None for item in items):
            manual_review_reasons.append(
                "Vehicle age is missing for at least one metal replacement part."
            )
        if any(
            "year is missing" in str(item.get("pricing_note") or "").lower()
            for item in items
        ):
            manual_review_reasons.append(
                "Vehicle model-year fitment for a catalog price is unverified."
            )
        if any(item["manual_survey_required"] for item in items):
            manual_review_reasons.append(
                "Structural intrusion requires surveyor inspection."
            )
        result = {
            "claim_id": claim_id,
            "items": items,
            "parts_cost_inr": round(
                sum(float(item["part_mrp_inr"] or 0) for item in items), 2
            ),
            "labor_cost_inr": round(sum(float(item["labor_cost_inr"]) for item in items), 2),
            "paint_cost_inr": round(sum(float(item["paint_cost_inr"]) for item in items), 2),
            "subtotal_inr": subtotal,
            "total_depreciation_inr": total_depreciation,
            "total_gst_inr": total_gst,
            "gross_total_inr": gross_total,
            "compulsory_deductible_inr": deductible,
            "insurer_payable_inr": insurer_payable,
            "policyholder_payable_inr": policyholder_payable,
            "estimated_ncb_loss_inr": estimated_ncb_loss,
            "claim_recommendation": recommendation,
            "claim_advisory": advisory,
            "pricing_complete": not unresolved,
            "unpriced_replacement_parts": sorted(set(unresolved)),
            "requires_manual_review": bool(manual_review_reasons),
            "manual_review_reasons": manual_review_reasons,
            "pricing_timestamp_ist": _now_ist(),
            "timezone": "Asia/Kolkata",
            "calculation_note": (
                "Indicative estimate only. GST, depreciation, deductibles, NCB, "
                "default labor hours, approved labor rates, and coverage must be verified against the "
                "applicable insurer policy and surveyor assessment. Paint materials "
                "are excluded unless a verified rate is configured."
            ),
        }
        canonical = json.dumps(
            result, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        result["estimate_sha256"] = hashlib.sha256(canonical).hexdigest()
        return result
