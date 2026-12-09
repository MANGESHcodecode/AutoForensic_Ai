"""OEM catalog snapshots for supported vehicles and vehicle components.

Unknown models or components deliberately return no catalog item so the
estimator can request a surveyor-entered price instead of using a fallback.
"""

import re
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class BoodmoPart:
    """Represents an authentic OEM spare part listed on Boodmo India."""
    car_make: str
    car_model: str
    part_type: str                  # bumper_front, headlamp, windshield, etc.
    oem_part_name: str              # Official manufacturer catalog part description
    oem_part_number: str            # Authentic OEM Part Number (e.g., 71101T5AJ00)
    boodmo_mrp_inr: float           # Authentic Retail MRP on Boodmo
    boodmo_url: str                 # Direct reference catalog URL
    standard_paint_hours: float     # OEM standard paint booth prep & spray hours
    standard_rr_hours: float        # Remove & Replace (R&R) mechanical hours
    is_safety_critical: bool = False


# ══════════════════════════════════════════════════════════════
# AUTHENTIC BOODMO OEM PARTS DATABASE (POPULAR INDIAN VEHICLES)
# ══════════════════════════════════════════════════════════════

BOODMO_CATALOG: Dict[str, Dict[str, BoodmoPart]] = {
    # ──────────────────────────────────────────────────────────
    # 1. HONDA JAZZ (2015-2022) — Direct Match for Target Vehicle
    # ──────────────────────────────────────────────────────────
    "honda_jazz": {
        "bumper_front": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="bumper_front",
            oem_part_name="Front Bumper Face Honda Jazz OEM",
            oem_part_number="71101T5AJ00",
            boodmo_mrp_inr=4450.0,
            boodmo_url="https://boodmo.com/catalog/part-bumper_face_fr-71101T5AJ00/",
            standard_paint_hours=2.5,
            standard_rr_hours=1.2,
        ),
        "bumper_rear": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="bumper_rear",
            oem_part_name="Rear Bumper Face Honda Jazz OEM",
            oem_part_number="71501T5AJ00",
            boodmo_mrp_inr=4180.0,
            boodmo_url="https://boodmo.com/catalog/part-bumper_face_rr-71501T5AJ00/",
            standard_paint_hours=2.5,
            standard_rr_hours=1.0,
        ),
        "headlamp": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="headlamp",
            oem_part_name="Headlight Assembly Unit RH Honda Jazz OEM",
            oem_part_number="33100T5AJ01",
            boodmo_mrp_inr=7850.0,
            boodmo_url="https://boodmo.com/catalog/part-headlight_assembly_rh-33100T5AJ01/",
            standard_paint_hours=0.0,
            standard_rr_hours=1.5,
            is_safety_critical=True,
        ),
        "taillamp": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="taillamp",
            oem_part_name="Tail Lamp Assembly Combination Honda Jazz",
            oem_part_number="33500T5AJ01",
            boodmo_mrp_inr=3620.0,
            boodmo_url="https://boodmo.com/catalog/part-combination_lamp_rr-33500T5AJ01/",
            standard_paint_hours=0.0,
            standard_rr_hours=0.8,
            is_safety_critical=True,
        ),
        "fender_front": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="fender_front",
            oem_part_name="Front Left Wing / Fender Panel Honda Jazz",
            oem_part_number="60261T5AJ00ZZ",
            boodmo_mrp_inr=3150.0,
            boodmo_url="https://boodmo.com/catalog/part-fender_panel_front-60261T5AJ00ZZ/",
            standard_paint_hours=2.0,
            standard_rr_hours=1.2,
        ),
        "door_front": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="door_front",
            oem_part_name="Front Left Door Panel Shell Honda Jazz",
            oem_part_number="67050T5AJ00ZZ",
            boodmo_mrp_inr=9850.0,
            boodmo_url="https://boodmo.com/catalog/part-door_panel_shell_fr-67050T5AJ00ZZ/",
            standard_paint_hours=3.0,
            standard_rr_hours=2.5,
        ),
        "door_rear": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="door_rear",
            oem_part_name="Rear Door Shell Honda Jazz OEM",
            oem_part_number="67510T5AJ00ZZ",
            boodmo_mrp_inr=9200.0,
            boodmo_url="https://boodmo.com/catalog/part-door_shell_rr-67510T5AJ00ZZ/",
            standard_paint_hours=3.0,
            standard_rr_hours=2.2,
        ),
        "quarter_panel": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="quarter_panel",
            oem_part_name="Right Quarter Panel Body Shell Honda Jazz",
            oem_part_number="04646T5AJ00ZZ",
            boodmo_mrp_inr=11200.0,
            boodmo_url="https://boodmo.com/catalog/part-quarter_panel_body-04646T5AJ00ZZ/",
            standard_paint_hours=3.5,
            standard_rr_hours=3.5,
            is_safety_critical=True,
        ),
        "windshield": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="windshield",
            oem_part_name="Front Windshield Laminated Glass AIS/Honda OEM",
            oem_part_number="73111T5AJ01",
            boodmo_mrp_inr=8950.0,
            boodmo_url="https://boodmo.com/catalog/part-glass_windshield_front-73111T5AJ01/",
            standard_paint_hours=0.0,
            standard_rr_hours=3.0,
            is_safety_critical=True,
        ),
        "bonnet": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="bonnet",
            oem_part_name="Engine Hood Bonnet Panel Honda Jazz OEM",
            oem_part_number="60100T5AJ00ZZ",
            boodmo_mrp_inr=5450.0,
            boodmo_url="https://boodmo.com/catalog/part-engine_hood_bonnet-60100T5AJ00ZZ/",
            standard_paint_hours=2.8,
            standard_rr_hours=1.0,
        ),
        "wheel_tire": BoodmoPart(
            car_make="Honda",
            car_model="Jazz (2015-2022)",
            part_type="wheel_tire",
            oem_part_name="Alloy Wheel Disk 15-inch Honda Jazz OEM",
            oem_part_number="42700T5AJ91",
            boodmo_mrp_inr=6750.0,
            boodmo_url="https://boodmo.com/catalog/part-wheel_disk_alloy-42700T5AJ91/",
            standard_paint_hours=0.0,
            standard_rr_hours=0.8,
        ),
    },

    # ──────────────────────────────────────────────────────────
    # 2. MARUTI SUZUKI SWIFT / DZIRE (2018-2024)
    # ──────────────────────────────────────────────────────────
    "maruti_swift": {
        "bumper_front": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="bumper_front",
            oem_part_name="Front Bumper Fascia Maruti Suzuki Genuine (MGP)",
            oem_part_number="71711M55R00",
            boodmo_mrp_inr=2350.0,
            boodmo_url="https://boodmo.com/catalog/part-front_bumper-71711M55R00/",
            standard_paint_hours=2.2,
            standard_rr_hours=1.0,
        ),
        "bumper_rear": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="bumper_rear",
            oem_part_name="Rear Bumper Fascia Maruti Genuine (MGP)",
            oem_part_number="71811M55R00",
            boodmo_mrp_inr=2180.0,
            boodmo_url="https://boodmo.com/catalog/part-rear_bumper-71811M55R00/",
            standard_paint_hours=2.2,
            standard_rr_hours=1.0,
        ),
        "headlamp": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="headlamp",
            oem_part_name="Headlamp Unit Assembly RH Lumax / MGP",
            oem_part_number="35120M55R00",
            boodmo_mrp_inr=4150.0,
            boodmo_url="https://boodmo.com/catalog/part-headlamp_unit-35120M55R00/",
            standard_paint_hours=0.0,
            standard_rr_hours=1.2,
            is_safety_critical=True,
        ),
        "taillamp": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="taillamp",
            oem_part_name="Rear Combination Tail Lamp Assembly MGP",
            oem_part_number="35650M55R00",
            boodmo_mrp_inr=1950.0,
            boodmo_url="https://boodmo.com/catalog/part-lamp_assy_rear-35650M55R00/",
            standard_paint_hours=0.0,
            standard_rr_hours=0.8,
            is_safety_critical=True,
        ),
        "fender_front": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="fender_front",
            oem_part_name="Front Fender Panel RH Maruti Genuine",
            oem_part_number="57611M55R00",
            boodmo_mrp_inr=1850.0,
            boodmo_url="https://boodmo.com/catalog/part-panel_front_fender-57611M55R00/",
            standard_paint_hours=1.8,
            standard_rr_hours=1.0,
        ),
        "door_front": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="door_front",
            oem_part_name="Front Door Panel Shell MGP",
            oem_part_number="68001M55R00",
            boodmo_mrp_inr=6450.0,
            boodmo_url="https://boodmo.com/catalog/part-door_panel_fr-68001M55R00/",
            standard_paint_hours=2.8,
            standard_rr_hours=2.2,
        ),
        "quarter_panel": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="quarter_panel",
            oem_part_name="Quarter Panel Side Body Outer MGP",
            oem_part_number="64111M55R00",
            boodmo_mrp_inr=7850.0,
            boodmo_url="https://boodmo.com/catalog/part-panel_side_body-64111M55R00/",
            standard_paint_hours=3.2,
            standard_rr_hours=3.0,
            is_safety_critical=True,
        ),
        "windshield": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="windshield",
            oem_part_name="Front Windshield Laminated Glass Asahi AIS / MGP",
            oem_part_number="84511M55R00",
            boodmo_mrp_inr=5200.0,
            boodmo_url="https://boodmo.com/catalog/part-glass_windshield-84511M55R00/",
            standard_paint_hours=0.0,
            standard_rr_hours=2.5,
            is_safety_critical=True,
        ),
        "bonnet": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="bonnet",
            oem_part_name="Engine Hood Bonnet Panel MGP",
            oem_part_number="57300M55R00",
            boodmo_mrp_inr=3950.0,
            boodmo_url="https://boodmo.com/catalog/part-panel_hood_engine-57300M55R00/",
            standard_paint_hours=2.5,
            standard_rr_hours=1.0,
        ),
        "wheel_tire": BoodmoPart(
            car_make="Maruti Suzuki",
            car_model="Swift (2018-2024)",
            part_type="wheel_tire",
            oem_part_name="Steel Wheel / Tire Rim 14-inch MGP",
            oem_part_number="43210M55R00",
            boodmo_mrp_inr=3850.0,
            boodmo_url="https://boodmo.com/catalog/part-wheel_rim_steel-43210M55R00/",
            standard_paint_hours=0.0,
            standard_rr_hours=0.8,
        ),
    },

    # ──────────────────────────────────────────────────────────
    # 3. HYUNDAI CRETA (2020-2024) — Compact SUV Benchmark
    # ──────────────────────────────────────────────────────────
    "hyundai_creta": {
        "bumper_front": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="bumper_front",
            oem_part_name="Front Bumper Fascia Hyundai Mobis OEM",
            oem_part_number="86511A9000",
            boodmo_mrp_inr=3850.0,
            boodmo_url="https://boodmo.com/catalog/part-bumper_cover_front-86511A9000/",
            standard_paint_hours=2.8,
            standard_rr_hours=1.5,
        ),
        "bumper_rear": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="bumper_rear",
            oem_part_name="Rear Bumper Cover Hyundai Mobis OEM",
            oem_part_number="86611A9000",
            boodmo_mrp_inr=3650.0,
            boodmo_url="https://boodmo.com/catalog/part-bumper_cover_rear-86611A9000/",
            standard_paint_hours=2.8,
            standard_rr_hours=1.2,
        ),
        "headlamp": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="headlamp",
            oem_part_name="Trio-Beam LED Headlamp Assembly RH Mobis OEM",
            oem_part_number="92102A9000",
            boodmo_mrp_inr=12850.0,
            boodmo_url="https://boodmo.com/catalog/part-head_lamp_assy_rh-92102A9000/",
            standard_paint_hours=0.0,
            standard_rr_hours=1.8,
            is_safety_critical=True,
        ),
        "taillamp": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="taillamp",
            oem_part_name="Split LED Rear Combination Taillamp Mobis",
            oem_part_number="92402A9000",
            boodmo_mrp_inr=5100.0,
            boodmo_url="https://boodmo.com/catalog/part-combination_lamp_rr-92402A9000/",
            standard_paint_hours=0.0,
            standard_rr_hours=1.0,
            is_safety_critical=True,
        ),
        "fender_front": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="fender_front",
            oem_part_name="Front Fender Panel RH Hyundai Mobis",
            oem_part_number="66311A9000",
            boodmo_mrp_inr=2950.0,
            boodmo_url="https://boodmo.com/catalog/part-fender_panel_fr-66311A9000/",
            standard_paint_hours=2.2,
            standard_rr_hours=1.2,
        ),
        "door_front": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="door_front",
            oem_part_name="Front Door Outer Skin & Shell Assembly Mobis",
            oem_part_number="76003A9000",
            boodmo_mrp_inr=9200.0,
            boodmo_url="https://boodmo.com/catalog/part-panel_door_fr-76003A9000/",
            standard_paint_hours=3.2,
            standard_rr_hours=2.5,
        ),
        "quarter_panel": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="quarter_panel",
            oem_part_name="Rear Quarter Panel Body Shell RH Mobis",
            oem_part_number="71503A9000",
            boodmo_mrp_inr=12500.0,
            boodmo_url="https://boodmo.com/catalog/part-side_panel_rr-71503A9000/",
            standard_paint_hours=3.8,
            standard_rr_hours=3.8,
            is_safety_critical=True,
        ),
        "windshield": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="windshield",
            oem_part_name="Solar Coated Front Windshield Glass Mobis OEM",
            oem_part_number="86111A9000",
            boodmo_mrp_inr=9400.0,
            boodmo_url="https://boodmo.com/catalog/part-glass_windshield_fr-86111A9000/",
            standard_paint_hours=0.0,
            standard_rr_hours=3.0,
            is_safety_critical=True,
        ),
        "bonnet": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="bonnet",
            oem_part_name="Engine Hood Bonnet Panel Hyundai Mobis",
            oem_part_number="66400A9000",
            boodmo_mrp_inr=6800.0,
            boodmo_url="https://boodmo.com/catalog/part-hood_panel_engine-66400A9000/",
            standard_paint_hours=3.0,
            standard_rr_hours=1.2,
        ),
        "wheel_tire": BoodmoPart(
            car_make="Hyundai",
            car_model="Creta (2020-2024)",
            part_type="wheel_tire",
            oem_part_name="Diamond Cut 17-inch Alloy Wheel Rim Mobis",
            oem_part_number="52910A9200",
            boodmo_mrp_inr=9200.0,
            boodmo_url="https://boodmo.com/catalog/part-wheel_alloy_17-52910A9200/",
            standard_paint_hours=0.0,
            standard_rr_hours=1.0,
        ),
    },

    # ──────────────────────────────────────────────────────────
    # 4. TATA NEXON (2020-2024) — Indian 5-Star Safety Benchmark
    # ──────────────────────────────────────────────────────────
    "tata_nexon": {
        "bumper_front": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="bumper_front",
            oem_part_name="Front Bumper Fascia Tata Genuine Parts",
            oem_part_number="542488000101",
            boodmo_mrp_inr=3450.0,
            boodmo_url="https://boodmo.com/catalog/part-front_bumper-542488000101/",
            standard_paint_hours=2.6,
            standard_rr_hours=1.3,
        ),
        "bumper_rear": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="bumper_rear",
            oem_part_name="Rear Bumper Fascia Tata Genuine Parts",
            oem_part_number="542488000102",
            boodmo_mrp_inr=3200.0,
            boodmo_url="https://boodmo.com/catalog/part-rear_bumper-542488000102/",
            standard_paint_hours=2.6,
            standard_rr_hours=1.1,
        ),
        "headlamp": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="headlamp",
            oem_part_name="Projector Headlamp Unit RH Tata Genuine",
            oem_part_number="542454400101",
            boodmo_mrp_inr=9600.0,
            boodmo_url="https://boodmo.com/catalog/part-headlamp_assy-542454400101/",
            standard_paint_hours=0.0,
            standard_rr_hours=1.5,
            is_safety_critical=True,
        ),
        "taillamp": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="taillamp",
            oem_part_name="LED Tail Lamp Assembly RH Tata Genuine",
            oem_part_number="542454400102",
            boodmo_mrp_inr=4300.0,
            boodmo_url="https://boodmo.com/catalog/part-lamp_assy_rear-542454400102/",
            standard_paint_hours=0.0,
            standard_rr_hours=0.9,
            is_safety_critical=True,
        ),
        "fender_front": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="fender_front",
            oem_part_name="Front Fender Panel RH Tata Genuine",
            oem_part_number="542488100103",
            boodmo_mrp_inr=2750.0,
            boodmo_url="https://boodmo.com/catalog/part-front_fender-542488100103/",
            standard_paint_hours=2.0,
            standard_rr_hours=1.2,
        ),
        "door_front": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="door_front",
            oem_part_name="Front Door Shell Assembly Tata Genuine",
            oem_part_number="542472000101",
            boodmo_mrp_inr=8900.0,
            boodmo_url="https://boodmo.com/catalog/part-door_panel_fr-542472000101/",
            standard_paint_hours=3.0,
            standard_rr_hours=2.4,
        ),
        "quarter_panel": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="quarter_panel",
            oem_part_name="Rear Quarter Panel RH Tata Genuine",
            oem_part_number="542473000101",
            boodmo_mrp_inr=11400.0,
            boodmo_url="https://boodmo.com/catalog/part-side_panel_rear-542473000101/",
            standard_paint_hours=3.5,
            standard_rr_hours=3.5,
            is_safety_critical=True,
        ),
        "windshield": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="windshield",
            oem_part_name="Laminated Acoustic Windshield Glass Tata OEM",
            oem_part_number="542467100101",
            boodmo_mrp_inr=8150.0,
            boodmo_url="https://boodmo.com/catalog/part-windshield_glass-542467100101/",
            standard_paint_hours=0.0,
            standard_rr_hours=2.8,
            is_safety_critical=True,
        ),
        "bonnet": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="bonnet",
            oem_part_name="Engine Bonnet Panel Tata Genuine",
            oem_part_number="542488200101",
            boodmo_mrp_inr=6100.0,
            boodmo_url="https://boodmo.com/catalog/part-engine_hood-542488200101/",
            standard_paint_hours=2.8,
            standard_rr_hours=1.1,
        ),
        "wheel_tire": BoodmoPart(
            car_make="Tata",
            car_model="Nexon (2020-2024)",
            part_type="wheel_tire",
            oem_part_name="16-inch Dual-Tone Alloy Wheel Tata OEM",
            oem_part_number="542440100101",
            boodmo_mrp_inr=6950.0,
            boodmo_url="https://boodmo.com/catalog/part-alloy_wheel_16-542440100101/",
            standard_paint_hours=0.0,
            standard_rr_hours=0.9,
        ),
    },

}


# ══════════════════════════════════════════════════════════════
# COMPONENT RESOLVER: MAPS VISION LABELS TO BOODMO PART TYPES
# ══════════════════════════════════════════════════════════════

def normalize_vehicle_key(vehicle_name: str) -> Optional[str]:
    """Resolve vehicle model string to catalog key."""
    v_clean = vehicle_name.lower().replace("-", " ")
    if "jazz" in v_clean:
        return "honda_jazz"
    elif "swift" in v_clean or "dzire" in v_clean:
        return "maruti_swift"
    elif "creta" in v_clean:
        return "hyundai_creta"
    elif "nexon" in v_clean:
        return "tata_nexon"
    return None


def resolve_component_type(part_name: str, damage_class: str = "") -> Optional[str]:
    """
    Map user part label or vision detection to standardized Boodmo part type.
    """
    p = part_name.lower()
    d = damage_class.lower()

    if "side window" in p or "mirror" in p or "fog lamp" in p:
        return None
    if "windshield" in p or (not p and d == "glass_shatter"):
        return "windshield"
    if "taillamp" in p or "taillight" in p or "rear lamp" in p:
        return "taillamp"
    if "headlamp" in p or "headlight" in p:
        return "headlamp"
    if "rear bumper" in p:
        return "bumper_rear"
    if "bumper" in p:
        return "bumper_front"
    if "quarter panel" in p:
        return "quarter_panel"
    if "fender" in p:
        return "fender_front"
    if "rear door" in p:
        return "door_rear"
    if "door" in p:
        return "door_front"
    if "wheel" in p or "rim" in p or "tire" in p or (not p and d == "tire_flat"):
        return "wheel_tire"
    if "bonnet" in p or "hood" in p:
        return "bonnet"

    return None


def lookup_boodmo_part(
    vehicle_name: str,
    part_name: str,
    damage_class: str = "",
    vehicle_year: str = "",
) -> Optional[BoodmoPart]:
    """
    Look up a catalogued vehicle/component pair or return no item.
    """
    part, _ = resolve_boodmo_part(
        vehicle_name,
        part_name,
        damage_class,
        vehicle_year,
    )
    return part


def resolve_boodmo_part(
    vehicle_name: str,
    part_name: str,
    damage_class: str = "",
    vehicle_year: str = "",
) -> tuple[Optional[BoodmoPart], Optional[str]]:
    """Return a catalog match or a specific reason why no match is available."""
    veh_key = normalize_vehicle_key(vehicle_name)
    comp_type = resolve_component_type(part_name, damage_class)
    if not veh_key:
        return None, f"No Boodmo catalog is configured for vehicle '{vehicle_name or 'unspecified'}'."
    if not comp_type:
        return None, f"No Boodmo part mapping exists for component '{part_name or 'unspecified'}'."

    part = BOODMO_CATALOG.get(veh_key, {}).get(comp_type)
    if not part:
        return None, f"No Boodmo listing exists for '{part_name}' on '{vehicle_name}'."

    year_text = str(vehicle_year or "").strip()
    year_range = re.search(r"\((\d{4})-(\d{4})\)", part.car_model)
    if year_text:
        if not re.fullmatch(r"\d{4}", year_text):
            return None, f"Vehicle year '{year_text}' is invalid; enter a four-digit model year."
        if year_range:
            year = int(year_text)
            first_year, last_year = map(int, year_range.groups())
            if year < first_year or year > last_year:
                return None, (
                    f"The catalog listing covers {first_year}-{last_year}; "
                    f"the entered vehicle year is {year_text}."
                )

    return part, None
