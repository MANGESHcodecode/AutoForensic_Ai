"""
AutoForensic AI — Automated Vehicle Damage Repair Cost Reasoning Engine
========================================================================
Translates visual damage segmentation findings into an itemized repair
estimate. OEM prices are used only for catalogued vehicle/component pairs;
unsupported part prices remain zero and require a surveyor-entered value.
"""

from typing import List, Optional
from dataclasses import dataclass, field

from forensics.boodmo_catalog import resolve_boodmo_part


@dataclass
class DamageItem:
    """Represents an individual detected damage instance grounded in OEM catalog."""
    damage_id: int
    damage_class: str
    confidence: float
    surface_area_cm2: float
    estimated_depth_cm: float = 0.0
    severity: str = "MODERATE"  # MINOR, MODERATE, SEVERE, CRITICAL
    recommended_action: str = ""
    parts_cost: float = 0.0
    labor_hours: float = 0.0
    labor_rate_per_hour: float = 650.0  # INR standard bodystation labor rate
    labor_cost: float = 0.0
    total_cost: float = 0.0
    is_safety_critical: bool = False

    # OEM Catalog Grounding Fields (No brand references)
    oem_part_name: Optional[str] = None
    oem_part_number: Optional[str] = None
    oem_mrp: Optional[float] = None
    catalog_url: Optional[str] = None
    pricing_source: str = "Manual estimate required"
    pricing_note: Optional[str] = None
    repair_type: str = "OEM_REPAIR"

    def to_dict(self) -> dict:
        return {
            "damage_id": self.damage_id,
            "damage_class": self.damage_class,
            "confidence": round(self.confidence, 3),
            "surface_area_cm2": round(self.surface_area_cm2, 1),
            "estimated_depth_cm": round(self.estimated_depth_cm, 2),
            "severity": self.severity,
            "recommended_action": self.recommended_action,
            "parts_cost": round(self.parts_cost, 2),
            "labor_hours": round(self.labor_hours, 1),
            "labor_cost": round(self.labor_cost, 2),
            "total_cost": round(self.total_cost, 2),
            "is_safety_critical": self.is_safety_critical,
            "oem_part_name": self.oem_part_name,
            "oem_part_number": self.oem_part_number,
            "oem_mrp": round(self.oem_mrp, 2) if self.oem_mrp else None,
            "catalog_url": self.catalog_url,
            "pricing_source": self.pricing_source,
            "pricing_note": self.pricing_note,
            "repair_type": self.repair_type,
        }


@dataclass
class CostEstimationReport:
    """Comprehensive itemized repair cost estimation report."""
    claim_id: str
    items: List[DamageItem] = field(default_factory=list)
    total_parts_cost: float = 0.0
    total_labor_cost: float = 0.0
    subtotal: float = 0.0
    tax_gst_pct: float = 18.0
    tax_amount: float = 0.0
    grand_total: float = 0.0
    labor_rate_per_hour: float = 650.0
    requires_manual_surveyor: bool = False
    safety_warnings: List[str] = field(default_factory=list)
    pricing_provider: str = "No catalog prices available"
    pricing_complete: bool = True
    pricing_issues: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "items": [item.to_dict() for item in self.items],
            "total_parts_cost": round(self.total_parts_cost, 2),
            "total_labor_cost": round(self.total_labor_cost, 2),
            "subtotal": round(self.subtotal, 2),
            "tax_gst_pct": self.tax_gst_pct,
            "tax_amount": round(self.tax_amount, 2),
            "grand_total": round(self.grand_total, 2),
            "labor_rate_per_hour": round(self.labor_rate_per_hour, 2),
            "requires_manual_surveyor": self.requires_manual_surveyor,
            "safety_warnings": self.safety_warnings,
            "pricing_provider": self.pricing_provider,
            "pricing_complete": self.pricing_complete,
            "pricing_issues": self.pricing_issues,
        }


class RepairCostEstimator:
    """
    Inference rule engine calculating repair costs from damage classification,
    grounded directly in authentic OEM catalog pricing for the affected component.
    """

    LABOR_RATE_INR = 650.0

    def __init__(self, labor_rate: float = LABOR_RATE_INR):
        self.labor_rate = labor_rate

    def estimate(
        self,
        claim_id: str,
        detected_damages: Optional[List[dict]] = None,
        image_name: str = "",
        part_name: str = "",
        vehicle_model: str = "",
        vehicle_year: str = "",
    ) -> CostEstimationReport:
        """
        Generate itemized repair estimate for detected damages.
        Resolves OEM component repair cost based on vehicle_model and part_name.
        """
        report = CostEstimationReport(claim_id=claim_id)
        safety_warnings = []
        items = []

        detected_damages = detected_damages or []

        item_id = 1
        for d in detected_damages:
            cls_name = str(d.get("class", "")).lower()
            area = float(d.get("area_cm2", 0.0))
            depth = float(d.get("depth_cm", 0.0))
            conf = float(d.get("confidence", 0.0))
            effective_part = d.get("part_name") or part_name or image_name

            item = self._calculate_item(
                item_id=item_id,
                cls_name=cls_name,
                area_cm2=area,
                depth_cm=depth,
                confidence=conf,
                part_name=effective_part,
                vehicle_model=vehicle_model,
                vehicle_year=vehicle_year,
            )
            items.append(item)
            if item.is_safety_critical:
                safety_warnings.append(
                    f"CRITICAL DAMAGE [{item.damage_class.upper()}]: Indentation depth {item.estimated_depth_cm}cm "
                    f"or structural hazard on {item.oem_part_name} requires surveyor inspection."
                )
            item_id += 1

        report.items = items
        report.labor_rate_per_hour = self.labor_rate
        report.total_parts_cost = sum(i.parts_cost for i in items)
        report.total_labor_cost = sum(i.labor_cost for i in items)
        report.subtotal = report.total_parts_cost
        report.subtotal += report.total_labor_cost
        report.tax_amount = round(report.subtotal * report.tax_gst_pct / 100.0, 2)
        report.grand_total = round(report.subtotal + report.tax_amount, 2)
        report.safety_warnings = safety_warnings
        report.pricing_issues = [
            item.pricing_note for item in items if item.pricing_note
        ]
        report.pricing_complete = not report.pricing_issues
        catalog_items = [
            item for item in items
            if item.pricing_source == "OEM Spare Parts Catalog"
        ]
        if catalog_items and len(catalog_items) == len(items):
            report.pricing_provider = "OEM Spare Parts Catalog"
        elif catalog_items:
            report.pricing_provider = "OEM catalog and surveyor pricing required"
        elif items:
            report.pricing_provider = "Surveyor pricing required"
        report.requires_manual_surveyor = len(safety_warnings) > 0 or any(
            i.confidence < 0.65
            or i.pricing_source != "OEM Spare Parts Catalog"
            or i.pricing_note is not None
            for i in items
        )
        for item in items:
            if item.pricing_source != "OEM Spare Parts Catalog":
                report.safety_warnings.append(
                    f"No catalog price is available for {part_name or 'the selected component'}; "
                    "parts cost is zero until a surveyor enters a value."
                )

        return report

    def _calculate_item(
        self,
        item_id: int,
        cls_name: str,
        area_cm2: float,
        depth_cm: float,
        confidence: float,
        part_name: str = "",
        vehicle_model: str = "",
        vehicle_year: str = "",
    ) -> DamageItem:
        """
        Use a catalog part price only when the model and component are supported.
        """
        catalog_part, pricing_note = resolve_boodmo_part(
            vehicle_name=vehicle_model,
            part_name=part_name,
            damage_class=cls_name,
            vehicle_year=vehicle_year,
        )
        if catalog_part and not vehicle_year:
            pricing_note = (
                f"Vehicle year is missing; the catalog listing covers "
                f"{catalog_part.car_model}. Confirm fitment before finalizing."
            )

        is_safety = catalog_part.is_safety_critical if catalog_part else False
        base_cost = catalog_part.boodmo_mrp_inr if catalog_part else 0.0
        labor_hours = round(max(0.0, area_cm2) / 100.0, 1)
        labor_cost = round(labor_hours * self.labor_rate, 2)

        # Determine clean action description and severity without mentioning external brands
        if cls_name == "glass_shatter":
            severity = "CRITICAL"
            action = f"OEM Laminated Safety Glass Replacement & ADAS Sensor Recalibration"
            is_safety = True
        elif cls_name == "lamp_broken":
            severity = "SEVERE"
            action = f"OEM Sealed Headlamp / Taillight Assembly Replacement"
            is_safety = True
        elif cls_name == "crack":
            severity = "SEVERE" if area_cm2 >= 60.0 else "MODERATE"
            action = f"OEM Bumper Fascia Structural Repair & Plastic Welding"
            if area_cm2 >= 60.0:
                is_safety = True
        elif cls_name == "dent":
            if depth_cm >= 3.5:
                severity = "SEVERE"
                action = f"Severe Structural Crease: OEM Panel Replacement & Realignment"
                is_safety = True
            elif depth_cm >= 1.0:
                severity = "MODERATE"
                action = f"Panel Dent Pulling, Body Shaping & Refinishing"
            else:
                severity = "MINOR"
                action = f"Paintless Dent Repair (PDR) & Surface Dressing"
        elif cls_name == "scratch":
            severity = "MINOR" if area_cm2 < 80.0 else "MODERATE"
            action = f"OEM Multi-Stage Paint Respray & Clearcoat Restoration"
        elif cls_name == "tire_flat":
            severity = "MINOR" if depth_cm < 0.5 else "MODERATE"
            action = f"Radial Tubeless Tire Repair & Dynamic Balancing"
        else:
            severity = "MODERATE"
            action = f"Exterior Body Panel Restoration & Refinishing"

        # Item total is parts plus estimated labour, before GST.
        component_repair_cost = base_cost + labor_cost

        return DamageItem(
            damage_id=item_id,
            damage_class=cls_name,
            confidence=confidence,
            surface_area_cm2=area_cm2,
            estimated_depth_cm=depth_cm,
            severity=severity,
            recommended_action=action,
            parts_cost=base_cost,
            labor_hours=labor_hours,
            labor_rate_per_hour=self.labor_rate,
            labor_cost=labor_cost,
            total_cost=component_repair_cost,
            is_safety_critical=is_safety,
            oem_part_name=catalog_part.oem_part_name if catalog_part else None,
            oem_part_number=catalog_part.oem_part_number if catalog_part else None,
            oem_mrp=base_cost if catalog_part else None,
            catalog_url=catalog_part.boodmo_url if catalog_part else None,
            pricing_source="OEM Spare Parts Catalog" if catalog_part else "Manual estimate required",
            pricing_note=pricing_note,
            repair_type="OEM_REPAIR",
        )
