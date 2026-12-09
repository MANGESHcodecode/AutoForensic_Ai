"""Cache-aside pricing providers for local, indexed, and indicative prices."""

import json
import logging
import os
import re
import sqlite3
import statistics
from abc import ABC, abstractmethod
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlparse
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from forensics.boodmo_catalog import BOODMO_CATALOG, BoodmoPart, resolve_boodmo_part


logger = logging.getLogger("autoforensic.pricing")
IST = ZoneInfo("Asia/Kolkata")

PART_CATEGORIES = (
    "front_bumper",
    "rear_bumper",
    "bonnet_hood",
    "front_left_fender",
    "front_right_fender",
    "front_left_door",
    "front_right_door",
    "rear_left_door",
    "rear_right_door",
    "left_quarter_panel",
    "right_quarter_panel",
    "boot_tailgate",
    "roof_panel",
    "front_windshield",
    "rear_windshield",
    "side_window_glass",
    "headlamp_assembly",
    "taillamp_assembly",
    "fog_lamp",
    "side_mirror_orvm",
    "front_grille",
    "alloy_wheel_rim",
    "tire",
    "engine_mechanical",
    "suspension_steering",
    "interior",
    "electrical_sensors",
)

SEGMENT_MULTIPLIERS = {
    "hatchback": 1.0,
    "compact sedan / sub-4m suv": 1.25,
    "mid-size sedan / suv": 1.55,
    "premium suv / mpv": 2.0,
    "luxury": 3.5,
}
_NORMALIZED_SEGMENT_MULTIPLIERS = {
    "hatchback": 1.0,
    "compact sedan sub 4m suv": 1.25,
    "mid size sedan suv": 1.55,
    "premium suv mpv": 2.0,
    "luxury": 3.5,
}

PART_PRICE_TYPES = {
    "front_bumper": ("bumper_front",),
    "rear_bumper": ("bumper_rear",),
    "bonnet_hood": ("bonnet",),
    "front_left_fender": ("fender_front",),
    "front_right_fender": ("fender_front",),
    "front_left_door": ("door_front",),
    "front_right_door": ("door_front",),
    "rear_left_door": ("door_rear",),
    "rear_right_door": ("door_rear",),
    "left_quarter_panel": ("quarter_panel",),
    "right_quarter_panel": ("quarter_panel",),
    "boot_tailgate": ("quarter_panel", "bonnet"),
    "roof_panel": ("quarter_panel", "bonnet"),
    "front_windshield": ("windshield",),
    "rear_windshield": ("windshield",),
    "side_window_glass": ("windshield",),
    "headlamp_assembly": ("headlamp",),
    "taillamp_assembly": ("taillamp",),
    "fog_lamp": ("headlamp", "taillamp"),
    "side_mirror_orvm": ("bumper_front",),
    "front_grille": ("bumper_front",),
    "alloy_wheel_rim": ("wheel_tire",),
    "tire": ("wheel_tire",),
}

PART_MATERIALS = {
    **{part: "plastic_rubber" for part in (
        "front_bumper", "rear_bumper", "fog_lamp", "side_mirror_orvm",
        "front_grille", "tire",
    )},
    **{part: "glass" for part in (
        "front_windshield", "rear_windshield", "side_window_glass",
    )},
    **{part: "lamp_assembly" for part in ("headlamp_assembly", "taillamp_assembly")},
    **{part: "metal" for part in (
        "bonnet_hood", "front_left_fender", "front_right_fender",
        "front_left_door", "front_right_door", "rear_left_door",
        "rear_right_door", "left_quarter_panel", "right_quarter_panel",
        "boot_tailgate", "roof_panel", "alloy_wheel_rim",
    )},
}

PRICE_BOUNDS_INR = {
    "front_bumper": (1000, 250000),
    "rear_bumper": (1000, 250000),
    "bonnet_hood": (1500, 250000),
    "front_left_fender": (500, 150000),
    "front_right_fender": (500, 150000),
    "front_left_door": (1500, 250000),
    "front_right_door": (1500, 250000),
    "rear_left_door": (1500, 250000),
    "rear_right_door": (1500, 250000),
    "left_quarter_panel": (1500, 250000),
    "right_quarter_panel": (1500, 250000),
    "boot_tailgate": (1500, 250000),
    "roof_panel": (2000, 250000),
    "front_windshield": (500, 100000),
    "rear_windshield": (500, 100000),
    "side_window_glass": (300, 50000),
    "headlamp_assembly": (500, 150000),
    "taillamp_assembly": (300, 100000),
    "fog_lamp": (300, 50000),
    "side_mirror_orvm": (300, 75000),
    "front_grille": (300, 100000),
    "alloy_wheel_rim": (1000, 150000),
    "tire": (500, 100000),
}

_CATEGORY_ALIASES = {
    "front bumper": "front_bumper",
    "bumper front": "front_bumper",
    "rear bumper": "rear_bumper",
    "bumper rear": "rear_bumper",
    "hood bonnet": "bonnet_hood",
    "bonnet": "bonnet_hood",
    "hood": "bonnet_hood",
    "front fender": "front_left_fender",
    "fender": "front_left_fender",
    "left front fender": "front_left_fender",
    "right front fender": "front_right_fender",
    "left front door": "front_left_door",
    "right front door": "front_right_door",
    "left rear door": "rear_left_door",
    "right rear door": "rear_right_door",
    "quarter panel": "left_quarter_panel",
    "left quarter panel": "left_quarter_panel",
    "right quarter panel": "right_quarter_panel",
    "trunk boot lid": "boot_tailgate",
    "trunk boot": "boot_tailgate",
    "boot tailgate": "boot_tailgate",
    "roof structure": "roof_panel",
    "roof panel": "roof_panel",
    "windshield window glass": "front_windshield",
    "windshield": "front_windshield",
    "front windshield": "front_windshield",
    "rear windshield": "rear_windshield",
    "side window glass": "side_window_glass",
    "headlamp assembly": "headlamp_assembly",
    "headlight assembly": "headlamp_assembly",
    "taillight assembly": "taillamp_assembly",
    "taillamp assembly": "taillamp_assembly",
    "fog lamp": "fog_lamp",
    "side mirror": "side_mirror_orvm",
    "side mirror orvm": "side_mirror_orvm",
    "front grille": "front_grille",
    "wheel rim tire": "alloy_wheel_rim",
    "wheel rim": "alloy_wheel_rim",
    "alloy wheel rim": "alloy_wheel_rim",
    "tire": "tire",
    "engine mechanical": "engine_mechanical",
    "radiator": "engine_mechanical",
    "exhaust system": "engine_mechanical",
    "suspension": "suspension_steering",
    "steering": "suspension_steering",
    "dashboard interior trim": "interior",
    "seat upholstery": "interior",
    "electrical sensor": "electrical_sensors",
    "adas sensor": "electrical_sensors",
}

_CATALOG_LABELS = {
    "front_bumper": "Front Bumper",
    "rear_bumper": "Rear Bumper",
    "bonnet_hood": "Hood / Bonnet",
    "front_left_fender": "Front Fender",
    "front_right_fender": "Front Fender",
    "front_left_door": "Left Front Door",
    "front_right_door": "Right Front Door",
    "rear_left_door": "Left Rear Door",
    "rear_right_door": "Right Rear Door",
    "left_quarter_panel": "Quarter Panel",
    "right_quarter_panel": "Quarter Panel",
    "boot_tailgate": "Trunk / Boot Lid",
    "roof_panel": "Roof / Structure",
    "front_windshield": "Windshield / Window Glass",
    "rear_windshield": "Rear Windshield",
    "side_window_glass": "Side Window Glass",
    "headlamp_assembly": "Headlamp Assembly",
    "taillamp_assembly": "Taillight Assembly",
    "fog_lamp": "Fog Lamp",
    "side_mirror_orvm": "Side Mirror",
    "front_grille": "Front Grille",
    "alloy_wheel_rim": "Wheel / Rim / Tire",
    "tire": "Wheel / Rim / Tire",
}

_PRICE_PATTERN = re.compile(
    r"(?:₹\s?[\d,]+(?:\.\d{1,2})?|Rs\.?\s?[\d,]+(?:\.\d{1,2})?)",
    re.IGNORECASE,
)


def _now_ist() -> datetime:
    return datetime.now(IST)


def _normalized(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def normalize_part_category(value: str) -> str:
    normalized = _normalized(value)
    if normalized in PART_CATEGORIES:
        return normalized
    return _CATEGORY_ALIASES.get(normalized, normalized.replace(" ", "_"))


def boodmo_search_url(make: str, model: str, part_category: str) -> str:
    label = _CATALOG_LABELS.get(
        normalize_part_category(part_category),
        part_category.replace("_", " "),
    )
    query = quote_plus(f"{make} {model} {label}")
    return f"https://boodmo.com/search/{query}/"


@dataclass
class PriceResolution:
    make: str
    model: str
    year: Optional[int]
    part_category: str
    price_inr: Optional[float]
    price_source: Optional[str]
    confidence: float
    boodmo_verify_url: str
    matched_url: Optional[str] = None
    cache_status: str = "MISS"
    fetched_at_ist: Optional[str] = None
    note: Optional[str] = None
    catalog_part: Optional[BoodmoPart] = None

    def to_dict(self) -> dict:
        return {
            "make": self.make,
            "model": self.model,
            "year": self.year,
            "part_category": self.part_category,
            "price_inr": round(self.price_inr, 2) if self.price_inr is not None else None,
            "price_source": self.price_source,
            "confidence": round(self.confidence, 3),
            "boodmo_verify_url": self.matched_url or self.boodmo_verify_url,
            "cache_status": self.cache_status,
            "fetched_at_ist": self.fetched_at_ist,
            "note": self.note,
        }


class BasePricingProvider(ABC):
    """Single pricing source in the cache-aside resolution chain."""

    @abstractmethod
    def resolve(
        self,
        make: str,
        model: str,
        year: Optional[int],
        segment: Optional[str],
        part_category: str,
    ) -> Optional[PriceResolution]:
        raise NotImplementedError


class SQLitePriceCache:
    """Persistent TTL cache for prices found through the optional search adapter."""

    def __init__(self, path: Optional[str] = None, ttl_days: Optional[int] = None):
        project_root = Path(__file__).resolve().parents[1]
        configured_path = path or os.getenv("PRICING_CACHE_DB")
        self.path = Path(configured_path) if configured_path else (
            project_root / "web" / "data" / "part_price_cache.sqlite3"
        )
        self.ttl_days = ttl_days or int(os.getenv("PRICING_CACHE_TTL_DAYS", "30"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @staticmethod
    def _year_bucket(year: Optional[int]) -> str:
        if year is None:
            return "unknown"
        start = (year // 5) * 5
        return f"{start}-{start + 4}"

    @classmethod
    def _cache_key(
        cls, make: str, model: str, year: Optional[int], part_category: str
    ) -> str:
        pieces = (
            _normalized(make),
            _normalized(model),
            cls._year_bucket(year),
            normalize_part_category(part_category),
        )
        return "|".join(pieces)

    def _connect(self):
        connection = sqlite3.connect(str(self.path), timeout=2.0)
        connection.row_factory = sqlite3.Row
        return connection

    @contextmanager
    def _connection(self):
        connection = self._connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self):
        with self._connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS part_price_cache (
                    id INTEGER PRIMARY KEY,
                    cache_key TEXT NOT NULL UNIQUE,
                    make TEXT NOT NULL,
                    model TEXT NOT NULL,
                    year INTEGER,
                    part_category TEXT NOT NULL,
                    oem_price_inr REAL NOT NULL,
                    price_source TEXT NOT NULL,
                    boodmo_url TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    fetched_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_part_price_cache_expires "
                "ON part_price_cache(expires_at)"
            )

    def get(
        self, make: str, model: str, year: Optional[int], part_category: str
    ) -> Optional[PriceResolution]:
        key = self._cache_key(make, model, year, part_category)
        now = _now_ist()
        try:
            with self._connection() as connection:
                row = connection.execute(
                    "SELECT * FROM part_price_cache WHERE cache_key = ?",
                    (key,),
                ).fetchone()
                if row is None:
                    return None
                expiry = datetime.fromisoformat(row["expires_at"])
                if expiry <= now:
                    connection.execute(
                        "DELETE FROM part_price_cache WHERE cache_key = ?", (key,)
                    )
                    return None
        except sqlite3.Error:
            logger.exception("Could not read the part price cache.")
            return None

        return PriceResolution(
            make=make,
            model=model,
            year=year,
            part_category=part_category,
            price_inr=float(row["oem_price_inr"]),
            price_source="CACHED_BOODMO_INDEX",
            confidence=float(row["confidence"]),
            boodmo_verify_url=boodmo_search_url(make, model, part_category),
            matched_url=row["boodmo_url"],
            cache_status="HIT",
            fetched_at_ist=row["fetched_at"],
            note="Search-index price served from the local SQLite cache.",
        )

    def put(self, result: PriceResolution):
        if result.price_inr is None or not result.matched_url:
            return
        fetched_at = _now_ist()
        expires_at = fetched_at + timedelta(days=self.ttl_days)
        key = self._cache_key(
            result.make, result.model, result.year, result.part_category
        )
        try:
            with self._connection() as connection:
                connection.execute(
                    """
                    INSERT INTO part_price_cache (
                        cache_key, make, model, year, part_category,
                        oem_price_inr, price_source, boodmo_url, confidence,
                        fetched_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(cache_key) DO UPDATE SET
                        oem_price_inr = excluded.oem_price_inr,
                        price_source = excluded.price_source,
                        boodmo_url = excluded.boodmo_url,
                        confidence = excluded.confidence,
                        fetched_at = excluded.fetched_at,
                        expires_at = excluded.expires_at
                    """,
                    (
                        key, result.make, result.model, result.year,
                        result.part_category, result.price_inr,
                        "LIVE_BOODMO_INDEX", result.matched_url,
                        result.confidence, fetched_at.isoformat(timespec="seconds"),
                        expires_at.isoformat(timespec="seconds"),
                    ),
                )
        except sqlite3.Error:
            logger.exception("Could not write the part price cache.")


class LocalCatalogProvider(BasePricingProvider):
    """Exact vehicle/component lookup using the repository's curated catalog."""

    def resolve(self, make, model, year, segment, part_category):
        category = normalize_part_category(part_category)
        component_label = _CATALOG_LABELS.get(category, part_category)
        vehicle_name = " ".join(part for part in (make, model) if part).strip()
        if category in {"rear_windshield", "side_window_glass", "tire"}:
            return None
        part, note = resolve_boodmo_part(
            vehicle_name=vehicle_name,
            part_name=component_label,
            vehicle_year=str(year) if year is not None else "",
        )
        verify_url = boodmo_search_url(make, model, category)
        if part is None:
            return None
        if year is None:
            note = (
                "Vehicle year is missing; confirm model-year fitment before "
                "finalizing this catalog price."
            )
        return PriceResolution(
            make=make,
            model=model,
            year=year,
            part_category=category,
            price_inr=part.boodmo_mrp_inr,
            price_source="LOCAL_OEM_CATALOG",
            confidence=1.0,
            boodmo_verify_url=verify_url,
            matched_url=part.boodmo_url,
            cache_status="MISS",
            fetched_at_ist=_now_ist().isoformat(timespec="seconds"),
            note=note,
            catalog_part=part,
        )


class BoodmoSearchIndexProvider(BasePricingProvider):
    """Optional Serper search-index adapter; it does not fetch Boodmo pages."""

    def __init__(self, timeout_seconds: float = 4.0):
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _is_product_url(url: str) -> bool:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return (
            (host == "boodmo.com" or host.endswith(".boodmo.com"))
            and "/catalog/" in parsed.path.lower()
        )

    @staticmethod
    def _result_matches(
        title: str, snippet: str, make: str, model: str, part_category: str
    ) -> bool:
        text = _normalized(f"{title} {snippet}")
        model_terms = [term for term in _normalized(model).split() if not term.isdigit()]
        make_terms = [term for term in _normalized(make).split() if term not in {"india"}]
        category_terms = _normalized(
            _CATALOG_LABELS.get(part_category, part_category.replace("_", " "))
        ).split()
        model_match = any(term in text.split() for term in model_terms) if model_terms else True
        make_match = any(term in text.split() for term in make_terms) if make_terms else True
        category_match = any(term in text.split() for term in category_terms)
        return model_match and make_match and category_match

    @staticmethod
    def _prices(text: str, part_category: str) -> list:
        minimum, maximum = PRICE_BOUNDS_INR.get(part_category, (300, 250000))
        valid = []
        for match in _PRICE_PATTERN.findall(text):
            number = re.sub(r"[^0-9.]", "", match)
            try:
                amount = float(number)
            except ValueError:
                continue
            if minimum <= amount <= maximum:
                valid.append(amount)
        return valid

    def resolve(self, make, model, year, segment, part_category):
        api_key = os.getenv("SERPER_API_KEY", "").strip()
        if not api_key:
            return None
        category = normalize_part_category(part_category)
        label = _CATALOG_LABELS.get(category, category.replace("_", " "))
        query = f'site:boodmo.com "{make} {model} {year or ""} {label}"'
        body = json.dumps({"q": query, "num": 10}).encode("utf-8")
        request = Request(
            "https://google.serper.dev/search",
            data=body,
            headers={
                "X-API-KEY": api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError):
            logger.warning("Boodmo search-index lookup failed.", exc_info=True)
            return None
        if not isinstance(payload, dict) or not isinstance(payload.get("organic"), list):
            logger.warning("Search provider returned an unexpected response shape.")
            return None

        accepted = []
        for result in payload.get("organic", []):
            if not isinstance(result, dict):
                continue
            title = str(result.get("title") or "")
            snippet = str(result.get("snippet") or "")
            link = str(result.get("link") or "")
            if not self._is_product_url(link):
                continue
            if not self._result_matches(title, snippet, make, model, category):
                continue
            metadata = {
                key: result[key]
                for key in ("attributes", "richSnippet", "rich_snippets", "price", "currency")
                if key in result
            }
            metadata_text = json.dumps(metadata, ensure_ascii=False)
            structured_price = result.get("price")
            if isinstance(structured_price, dict):
                currency = str(
                    structured_price.get("currency")
                    or result.get("currency")
                    or ""
                ).upper()
                amount = structured_price.get("value") or structured_price.get("amount")
                if currency in {"INR", "₹", "RS", "RUPEE", "RUPEES"} and amount is not None:
                    metadata_text += f" ₹{amount}"
            accepted.extend(
                (price, link)
                for price in self._prices(
                    f"{title} {snippet} {metadata_text}", category
                )
            )

        if not accepted:
            return None
        price = float(statistics.median(value for value, _link in accepted))
        product_url = min(accepted, key=lambda pair: abs(pair[0] - price))[1]
        return PriceResolution(
            make=make,
            model=model,
            year=year,
            part_category=category,
            price_inr=price,
            price_source="LIVE_BOODMO_INDEX",
            confidence=0.85,
            boodmo_verify_url=boodmo_search_url(make, model, category),
            matched_url=product_url,
            cache_status="MISS",
            fetched_at_ist=_now_ist().isoformat(timespec="seconds"),
            note=(
                "Price parsed from a matching Boodmo search-index result; "
                "verify the listing and vehicle fitment before authorization."
            ),
        )


class PartnerAPIPricingProvider(BasePricingProvider):
    """Extension point for a future licensed OEM/partner pricing feed."""

    def resolve(self, make, model, year, segment, part_category):
        return None


class SegmentFallbackProvider(BasePricingProvider):
    """Indicative price derived from matching part types in the local catalog."""

    @staticmethod
    def _catalog_parts():
        return [
            part
            for vehicle_parts in BOODMO_CATALOG.values()
            for part in vehicle_parts.values()
        ]

    def resolve(self, make, model, year, segment, part_category):
        category = normalize_part_category(part_category)
        part_types = PART_PRICE_TYPES.get(category)
        if not part_types:
            return PriceResolution(
                make=make,
                model=model,
                year=year,
                part_category=category,
                price_inr=None,
                price_source=None,
                confidence=0.0,
                boodmo_verify_url=boodmo_search_url(make, model, category),
                note=(
                    "No matching catalog price archetype is available; "
                    "enter a verified supplier or surveyor price."
                ),
            )

        all_parts = self._catalog_parts()
        relevant = [part for part in all_parts if part.part_type in part_types]
        if not relevant:
            return PriceResolution(
                make=make,
                model=model,
                year=year,
                part_category=category,
                price_inr=None,
                price_source=None,
                confidence=0.0,
                boodmo_verify_url=boodmo_search_url(make, model, category),
                note="The local catalog has no observed prices for this part family.",
            )

        base_price = float(statistics.median(part.boodmo_mrp_inr for part in relevant))
        overall_median = statistics.median(part.boodmo_mrp_inr for part in all_parts)
        make_terms = set(_normalized(make).split())
        matching_make_prices = [
            part.boodmo_mrp_inr
            for part in relevant
            if make_terms.intersection(_normalized(part.car_make).split())
        ]
        if matching_make_prices:
            brand_factor = statistics.median(matching_make_prices) / base_price
        else:
            make_catalog_prices = [
                part.boodmo_mrp_inr
                for part in all_parts
                if make_terms.intersection(_normalized(part.car_make).split())
            ]
            brand_factor = (
                statistics.median(make_catalog_prices) / overall_median
                if make_catalog_prices and overall_median
                else 1.0
            )
        brand_factor = min(1.8, max(0.65, float(brand_factor)))
        segment_factor = _NORMALIZED_SEGMENT_MULTIPLIERS.get(
            _normalized(segment), 1.0
        )
        estimated_price = round(base_price * segment_factor * brand_factor, 2)
        note = (
            "Indicative estimate derived from the median local catalog price for "
            f"{', '.join(part_types)}; not a vehicle-specific OEM quote."
        )
        if not segment:
            note += " Vehicle segment was not provided; a neutral 1.0 multiplier was used."
        return PriceResolution(
            make=make,
            model=model,
            year=year,
            part_category=category,
            price_inr=estimated_price,
            price_source="SEGMENT_ESTIMATE",
            confidence=0.65,
            boodmo_verify_url=boodmo_search_url(make, model, category),
            cache_status="MISS",
            fetched_at_ist=_now_ist().isoformat(timespec="seconds"),
            note=note,
        )


class PricingOrchestrator:
    """Resolve prices in cache → local catalog → optional search → fallback order."""

    def __init__(
        self,
        cache: Optional[SQLitePriceCache] = None,
        local_provider: Optional[BasePricingProvider] = None,
        search_provider: Optional[BasePricingProvider] = None,
        fallback_provider: Optional[BasePricingProvider] = None,
    ):
        self.cache = cache or SQLitePriceCache()
        self.local_provider = local_provider or LocalCatalogProvider()
        self.search_provider = search_provider or BoodmoSearchIndexProvider()
        self.fallback_provider = fallback_provider or SegmentFallbackProvider()

    def resolve_part_price(
        self,
        make: str,
        model: str,
        year: Optional[int],
        segment: Optional[str],
        part_category: str,
    ) -> PriceResolution:
        category = normalize_part_category(part_category)
        cached = self.cache.get(make, model, year, category)
        if cached is not None:
            return cached

        local = self.local_provider.resolve(make, model, year, segment, category)
        if local is not None:
            return local

        try:
            indexed = self.search_provider.resolve(
                make, model, year, segment, category
            )
        except (TimeoutError, OSError):
            logger.warning("Search pricing provider could not be reached.", exc_info=True)
            indexed = None
        if indexed is not None:
            self.cache.put(indexed)
            return indexed

        fallback = self.fallback_provider.resolve(
            make, model, year, segment, category
        )
        if os.getenv("SERPER_API_KEY", "").strip() and fallback.price_inr is not None:
            fallback.note = (
                (fallback.note or "")
                + " Search-index lookup returned no verified price."
            )
        return fallback

    @staticmethod
    def catalog_vehicles() -> dict:
        vehicles = []
        seen = set()
        for vehicle_parts in BOODMO_CATALOG.values():
            if not vehicle_parts:
                continue
            first_part = next(iter(vehicle_parts.values()))
            item = {
                "make": first_part.car_make,
                "model": re.sub(r"\s*\(\d{4}-\d{4}\)", "", first_part.car_model),
            }
            key = (_normalized(item["make"]), _normalized(item["model"]))
            if key not in seen:
                vehicles.append(item)
                seen.add(key)
        return {
            "vehicles": vehicles,
            "segments": list(SEGMENT_MULTIPLIERS.keys()),
            "part_categories": list(PART_CATEGORIES),
        }


def infer_vehicle_make_model(vehicle_name: str) -> tuple:
    """Extract a known manufacturer when possible without altering the model text."""
    value = str(vehicle_name or "").strip()
    normalized = _normalized(value)
    makes = (
        ("Maruti Suzuki", ("maruti", "suzuki")),
        ("Hyundai", ("hyundai",)),
        ("Honda", ("honda",)),
        ("Tata", ("tata",)),
        ("Mahindra", ("mahindra",)),
        ("Toyota", ("toyota",)),
        ("Kia", ("kia",)),
    )
    for make, tokens in makes:
        if any(token in normalized.split() for token in tokens):
            return make, value
    return "", value
