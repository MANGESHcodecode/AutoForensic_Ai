"""Typed request models for part pricing and actuarial estimates."""

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


VehicleSegment = Literal[
    "Hatchback",
    "Compact Sedan / Sub-4m SUV",
    "Mid-Size Sedan / SUV",
    "Premium SUV / MPV",
    "Luxury",
]


class VehicleProfile(BaseModel):
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)
    year: Optional[int] = Field(default=None, ge=1980, le=2100)
    segment: Optional[VehicleSegment] = None
    engine_cc: int = Field(default=1197, ge=1, le=20000)
    vehicle_age_years: Optional[float] = Field(default=None, ge=0, le=100)
    has_zero_dep: bool = False
    current_ncb_percent: Literal[0, 20, 25, 35, 45, 50] = 0
    annual_od_premium_inr: Optional[float] = Field(default=None, ge=0)


class PartPriceLookupRequest(BaseModel):
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)
    year: Optional[int] = Field(default=None, ge=1980, le=2100)
    segment: Optional[VehicleSegment] = None
    part_category: str = Field(min_length=1, max_length=120)


class DamageItemInput(BaseModel):
    part_category: str = Field(min_length=1, max_length=120)
    part_id: Optional[str] = Field(default=None, max_length=120)
    damage_class: Literal[
        "dent",
        "scratch",
        "crack",
        "glass_shatter",
        "lamp_broken",
        "tire_flat",
    ]
    area_cm2: Optional[float] = Field(default=None, ge=0)
    depth_delta_z_cm: Optional[float] = Field(default=None, ge=0)
    severity: Literal["minor", "moderate", "severe"] = "moderate"
    labor_hours: Optional[float] = Field(default=None, ge=0, le=500)
    manual_labor_cost_inr: Optional[float] = Field(default=None, ge=0)
    manual_part_price_inr: Optional[float] = Field(default=None, ge=0)
    action_override: Optional[Literal["REPAIR", "REPLACE"]] = None
    surveyor_notes: Optional[str] = Field(default=None, max_length=2000)


class ClaimCostEstimateRequest(BaseModel):
    vehicle: VehicleProfile
    damages: List[DamageItemInput] = Field(default_factory=list)
    claim_id: Optional[str] = Field(default=None, max_length=120)


class PartEstimateItem(BaseModel):
    damage_id: int
    part_category: str
    part_id: Optional[str] = None
    damage_class: str
    area_cm2: Optional[float] = None
    depth_delta_z_cm: Optional[float] = None
    severity: str
    material_type: str
    recommended_action: str
    repair_or_replace_action: str
    manual_survey_required: bool
    part_mrp_inr: Optional[float]
    depreciation_percent: Optional[float]
    depreciation_deduction_inr: float
    net_part_cost_inr: float
    labor_hours: float
    labor_rate_per_hour_inr: float
    labor_cost_inr: float
    paint_cost_inr: float
    subtotal_inr: float
    gst_18_inr: float
    total_line_inr: float
    price_source: Optional[str]
    confidence: float
    boodmo_verify_url: str
    pricing_note: Optional[str]
    notes: List[str]


class ClaimCostEstimateResponse(BaseModel):
    claim_id: Optional[str]
    items: List[PartEstimateItem]
    parts_cost_inr: float
    labor_cost_inr: float
    paint_cost_inr: float
    subtotal_inr: float
    total_depreciation_inr: float
    total_gst_inr: float
    gross_total_inr: float
    compulsory_deductible_inr: float
    insurer_payable_inr: float
    policyholder_payable_inr: float
    estimated_ncb_loss_inr: Optional[float]
    claim_recommendation: str
    claim_advisory: str
    pricing_complete: bool
    unpriced_replacement_parts: List[str]
    requires_manual_review: bool
    manual_review_reasons: List[str]
    pricing_timestamp_ist: str
    timezone: str
    calculation_note: str
    estimate_sha256: str
