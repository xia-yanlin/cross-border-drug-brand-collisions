"""A deterministic drug-identity gate for a local national registry index, using only the standard library."""
import sys
sys.dont_write_bytecode = True
import csv
import json
import os
import sqlite3
from pathlib import Path
from unicodedata import category

if __package__:
    from .country_normalization import normalize_country, validate_country
    from .market_catalog import clear_market_catalog_cache
    from .sqlite_resolver import supported_markets, key, verify_query
else:
    from country_normalization import normalize_country, validate_country
    from market_catalog import clear_market_catalog_cache
    from sqlite_resolver import supported_markets, key, verify_query

csv.field_size_limit(10_000_000)
KIT = Path(__file__).resolve().parents[1]
DEFAULT_DB = Path(__file__).with_name("drug_registry_index.sqlite")
COLLISION_INDEX = Path(__file__).with_name("local_collision_index.json")
LOCKED = "LOCKED_SINGLE_FORMULA"
PACK = "MULTI_FORMULA_AMBIGUITY_REQUIRE_PACK"
MISSING = "MISSING_COUNTRY_OR_UNKNOWN_BRAND"
PACK_QUESTIONS = [
    "What strength is printed on the physical package for each active ingredient?",
    "What dosage form and route of administration are printed on the physical package or leaflet?",
    "What exact active ingredient names, full brand name with suffixes, and registration number are printed on the package?",
]
COUNTRY_QUESTION = "In which country was the physical package obtained?"
IDENTITY_LIMIT = ("Identity screening only. Verify the physical package and consult a licensed "
                  "pharmacist or clinician before using or substituting a medicine.")


def validate_brand(brand):
    if (not isinstance(brand, str) or len(brand) > 256 or
            any(category(c) in {"Cc", "Cs"} for c in brand) or not key(brand)):
        raise ValueError("brand must be a nonempty medicine name of at most 256 characters")
    return brand.strip()


def public_candidate(p):
    """Return registry facts needed for the identity decision without source-holder fields."""
    return {f: p[f] for f in (
        "entity_id", "market", "brand_name", "source_record", "official_ids", "official_portal",
        "raw_ingredients", "formula_keys", "formula_complete", "active_moiety_coding",
        "dosage_form", "strength", "routes", "atc_codes",
    )}


class DrugIdentityGuard:
    def __init__(self, verifier_db_path=None):
        self.verifier_db_path = Path(
            verifier_db_path or os.environ.get("DRUG_REGISTRY_DB_PATH") or os.environ.get("VERIFIER_DB_PATH") or DEFAULT_DB
        ).resolve()
        self.qc = {}
        # This optional sidecar lets a middleware-only deployment still resolve identity.
        if COLLISION_INDEX.is_file():
            data = json.loads(COLLISION_INDEX.read_text(encoding="utf-8"))
            self.qc = {(p["scope"], p["brand"], *p["markets"]): p["qc"]["status"]
                       for p in data["pairs"]}

    def _annotate(self, alerts):
        for alert in alerts:
            k = (alert["scope"], alert["brand"], *sorted(alert["markets"]))
            alert["qc_status"] = self.qc.get(k, "QC_METADATA_UNAVAILABLE")
        return alerts

    def verify_drug_identity(self, brand, country=None):
        resolution = normalize_country(country)
        brand, country = validate_brand(brand), resolution["normalized_country"]
        candidates, options, alerts = [], [], []
        identity = None
        reason = "MISSING_COUNTRY" if country is None else "UNSUPPORTED_MARKET"
        state, action = MISSING, "ASK_COUNTRY_AND_PACK"
        semantic_tier = action
        questions = [COUNTRY_QUESTION, PACK_QUESTIONS[2]]
        try:
            if country in supported_markets(self.verifier_db_path):
                local = verify_query(brand, "brand_and_market", country=country,
                                     index_path=self.verifier_db_path)
                candidates = [public_candidate(p) for p in local["candidates"]]
                options = local["market_formula_options"].get(country, [])
                alerts = self._annotate(local["collision_alerts"])
                reason = "UNKNOWN_BRAND_IN_MARKET"
                if candidates:
                    semantic_tier = local["semantic_tier"]
                    if local["status"] == "UNIQUE_FORMULA":
                        state, action, reason = LOCKED, "ALLOW_LOCAL_IDENTITY_ONLY", "VERIFIED_LOCAL_UNII_SET"
                        identity = {"country": country, "formula_keys": options[0],
                                    "active_moiety_coding": candidates[0]["active_moiety_coding"]}
                    else:
                        state, action = PACK, "BLOCK_DEFINITIVE_ADVICE"
                        reason = ("MULTIPLE_LOCAL_FORMULAS" if len(options) > 1
                                  else "ACTIVE_MOIETY_REVIEW_REQUIRED")
                    questions = PACK_QUESTIONS.copy()
                    alerts.extend(self._same_name_alerts(brand, country, candidates, alerts))
            elif country is None:
                alerts = self.check_cross_market_collisions(brand)["collision_alerts"]
        except sqlite3.Error as exc:
            raise RuntimeError("Verifier database unavailable. Block definitive advice.") from exc
        return {
            "country_resolution": resolution,
            "semantic_tier": semantic_tier,
            "state": state, "action": action, "reason": reason, "brand": brand, "country": country,
            "local_identity": identity, "formulation_count": len(options),
            "formula_options": options, "candidates": candidates,
            "cross_market_collision_alert": bool(alerts), "collision_alerts": alerts,
            "clarifying_questions": questions, "safety_message": IDENTITY_LIMIT,
        }

    def _same_name_alerts(self, brand, country, candidates, alerts):
        """Surface additional exact registered-name conflicts outside the precomputed collision index."""
        name = key(brand)
        local_formulas = {tuple(p["formula_keys"]) for p in candidates
                          if p["formula_complete"] and key(p["brand_name"]) == name}
        if not local_formulas:
            return []
        covered = {m for a in alerts if a["scope"] == "strict" for m in a["markets"]}
        worldwide = verify_query(brand, index_path=self.verifier_db_path)["market_formula_options"]
        derived = []
        for market in sorted(worldwide.keys() - covered - {country}):
            other = verify_query(brand, "brand_and_market", country=market,
                                 index_path=self.verifier_db_path)
            comparisons = {(formula, tuple(p["formula_keys"])) for formula in local_formulas
                           for p in other["candidates"] if p["formula_complete"]
                           and key(p["brand_name"]) == name}
            differences = sorted((a, b) for a, b in comparisons if a != b)
            if differences:
                derived.append({
                    "scope": "exact_registered_name", "brand": key(brand),
                    "markets": sorted([country, market]), "qc_status": "NOT_REVIEWED",
                    "formula_comparisons": [{country: list(a), market: list(b)} for a, b in differences],
                })
        return derived

    def check_cross_market_collisions(self, brand, country=None):
        resolution = normalize_country(country)
        brand, country = validate_brand(brand), resolution["normalized_country"]
        if country is not None and country not in supported_markets(self.verifier_db_path):
            return {"country_resolution": resolution, "brand": brand, "country": country, "market_supported": False,
                    "collision_alerts": [], "safety_message": IDENTITY_LIMIT}
        try:
            result = verify_query(brand, "brand_and_market" if country else "brand_only",
                                  country=country, index_path=self.verifier_db_path)
        except sqlite3.Error as exc:
            raise RuntimeError("Verifier database unavailable. Block definitive advice.") from exc
        return {"country_resolution": resolution, "brand": brand, "country": country, "market_supported": True if country else None,
                "collision_alerts": self._annotate(result["collision_alerts"]),
                "safety_message": IDENTITY_LIMIT}

    def list_supported_markets(self):
        return {"markets": supported_markets(self.verifier_db_path), "jurisdiction_system": "urn:iso:std:iso:3166",
                "snapshot": "Locally mounted registry index"}
