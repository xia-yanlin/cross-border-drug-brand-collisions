"""Offline drug identity resolution. Python 3.11+, standard library only."""
import sys
sys.dont_write_bytecode = True
import os
import argparse
import json
import sqlite3
import unicodedata
import zlib
from collections import defaultdict
from contextlib import closing
from pathlib import Path

DATABASE = Path(__file__).with_name("drug_registry_index.sqlite")
if __package__:
    from .market_catalog import supported_markets, clear_market_catalog_cache
    from .country_normalization import normalize_country
else:
    from market_catalog import supported_markets, clear_market_catalog_cache
    from country_normalization import normalize_country

MODES = ["brand_only", "brand_and_market", "brand_market_and_package"]
UNII_SYSTEM = "http://fdasis.nlm.nih.gov"
DESCRIPTION = "Verify registered drug identity within the locally rebuilt registry index."
INPUT = {"type": "object", "additionalProperties": False, "required": ["mode","brand"],
         "properties": {"mode":{"type":"string","enum":MODES}, "brand":{"type":"string","minLength":1},
                        "country":{"type":"string","description":"Country name, ISO-2 or ISO-3"},
                        "active_ingredient_label":{"type":"array","minItems":1,"items":{"type":"string","minLength":1}},
                        **{k:{"type":"string","minLength":1} for k in
                           ("registration_id","dosage_form","strength","holder_or_labeler")}}}
MCP_TOOL = {"name":"verify_drug_identity","description":DESCRIPTION,"inputSchema":INPUT}
FUNCTION_TOOL = {"type":"function","function":{"name":"verify_drug_identity","description":DESCRIPTION,"parameters":INPUT}}

def key(s):
    d = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", s).upper())
    s = "".join(c for c in d if not unicodedata.category(c).startswith("M"))
    return " ".join("".join(c if c.isalnum() else " " for c in s).split())

def literal(s):
    return " ".join(unicodedata.normalize("NFKC", s).casefold().split())

def id_key(s):
    return "".join(unicodedata.normalize("NFKC",s).upper().split())

def decode(blob):
    return json.loads(zlib.decompress(blob))

def validate(mode, brand, country, fields, ingredients, markets=None):
    if not isinstance(brand,str) or not key(brand) or mode not in MODES:
        raise ValueError("Supply a brand and supported mode")
    if markets is not None and country is not None and normalize_country(country)["normalized_country"] not in markets:
        raise ValueError("country must be a supported ISO2 code")
    if (mode == MODES[0]) != (country is None):
        raise ValueError("country is required for market modes and omitted for brand_only")
    for v in fields:
        if v is not None and (not isinstance(v,str) or not v.strip()):
            raise ValueError("Package fields must be nonempty strings")
    if ingredients is not None and (not isinstance(ingredients,list) or not ingredients or
            not all(isinstance(v,str) and key(v) for v in ingredients)):
        raise ValueError("active_ingredient_label must be a nonempty array of names")
    supplied = any(v is not None for v in (*fields, ingredients))
    if supplied != (mode == MODES[2]):
        raise ValueError("Supply package evidence only in brand_market_and_package")

def matches(p, reg, form, strength, holder, ingredients):
    if reg and id_key(reg) not in p["matching_ids"]:
        return False
    if form and literal(form) not in {literal(v) for f in p["dosage_form"] for v in [f,*f.split(" | ")]}:
        return False
    if strength and literal(strength) not in {literal(v) for v in [*p["strength"]," | ".join(p["strength"])]}:
        return False
    if holder and literal(holder) != literal(p["holder_or_labeler"]):
        return False
    if ingredients is None:
        return True
    names = {key(v) for v in ingredients}
    if names == {key(v) for v in p["raw_ingredients"]}:
        return True
    covered = set()
    for name in names:
        hits = {i["formula_key"] for i in p["ingredients"] if i["formula_key"] in p["formula_keys"] and
                name in {key(n) for n in [i["raw"],i["standard_name"],i["name"]] if n}}
        if len(hits) != 1:
            return False
        covered.update(hits)
    return covered == set(p["formula_keys"])

def verify_query(brand, mode="brand_only", country=None, registration_id=None, dosage_form=None,
                 strength=None, holder_or_labeler=None, active_ingredient_label=None, *, index_path=None, package_label_provenance=None):
    index_path = index_path or os.environ.get("DRUG_REGISTRY_DB_PATH") or os.environ.get("VERIFIER_DB_PATH") or DATABASE
    resolution = normalize_country(country)
    country = resolution["normalized_country"]
    validate(mode,brand,country,(registration_id,dosage_form,strength,holder_or_labeler),active_ingredient_label)
    markets = supported_markets(index_path)
    if country is not None and country not in markets:
        return dict(version="2.0", mode=mode, brand=brand, country=country, country_resolution=resolution,
                    status="UNSUPPORTED_MARKET", semantic_tier="ASK_COUNTRY_AND_PACK", action="ASK_COUNTRY_AND_PACK",
                    candidates=[], collision_alerts=[], market_formula_options={}, required_fields=["country","active_ingredient_label"])
    with closing(sqlite3.connect(Path(index_path).resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
        q = key(brand)
        alerts = [json.loads(v) for v, in db.execute(
            "SELECT DISTINCT c.payload FROM alert_alias a JOIN collision c USING(scope,brand) "
            "WHERE a.alias=? AND (? IS NULL OR c.a=? OR c.b=?) ORDER BY c.scope DESC,c.brand,c.a,c.b",
            (q,country,country,country))]
        hits = [decode(v) for v, in db.execute(
            "SELECT p.payload FROM alias a JOIN product p USING(entity) WHERE a.alias=? "
            "AND (? IS NULL OR market=?) ORDER BY market,entity", (q,country,country))]
    result = dict(version="2.0",country_resolution=resolution,mode=mode,brand=brand,country=country,collision_alerts=alerts,
                  candidates=[],required_fields=[],market_formula_options={})
    by_market = defaultdict(set)
    for p in hits:
        by_market[p["market"]].add(tuple(p["formula_keys"]))
    result["market_formula_options"] = {m:[list(f) for f in sorted(fs)] for m,fs in by_market.items()}
    if mode == MODES[0]:
        result.update(status="COLLISION_WARNING" if alerts else "COUNTRY_REQUIRED" if hits else "NOT_FOUND",
                      required_fields=["country","active_ingredient_label"],
                      clarifying_questions=["In which country was this package obtained?",
                                            "Which active ingredients are printed on the package?"])
        result['semantic_tier'] = result['status']
        return result
    candidates = [p for p in hits if matches(p,registration_id,dosage_form,strength,holder_or_labeler,active_ingredient_label)]
    for p in candidates:
        p.pop("matching_ids")
    result["candidates"] = candidates
    if not candidates:
        status = "PACKAGE_MISMATCH" if hits else "NOT_FOUND_IN_MARKET"
    elif (mode == MODES[2] and len(candidates)==1 and candidates[0]["official_ids"] and
          registration_id and active_ingredient_label and
          {key(x) for x in active_ingredient_label}=={key(x) for x in candidates[0]["raw_ingredients"]}):
        # The register row is identifiable even when the reference-standard parent is unresolved.
        status = "EXACT_ENTITY"
    elif any(not p["formula_complete"] for p in candidates):
        status = "IDENTITY_REVIEW_REQUIRED"
    elif mode == MODES[2]:
        status = "EXACT_ENTITY" if len(candidates)==1 and candidates[0]["official_ids"] else "PACKAGE_AMBIGUOUS"
    else:
        status = "UNIQUE_FORMULA" if len({tuple(p["formula_keys"]) for p in candidates})==1 else "MULTIPLE_FORMULAS"
    result["status"] = status
    result["multiple_formula_options"] = len({tuple(p["formula_keys"]) for p in candidates}) > 1
    result["active_moiety_review_required"] = any(not p["formula_complete"] for p in candidates)
    if status not in ("EXACT_ENTITY","UNIQUE_FORMULA"):
        result["required_fields"] = ["registration_id","active_ingredient_label"]
    if mode == MODES[1] and status == "UNIQUE_FORMULA":
        result["semantic_tier"] = "INDEX_SINGLE_FORMULA_LOCK"
    elif mode == MODES[2] and len(candidates) == 1:
        exact_id = registration_id and id_key(registration_id) in {id_key(i) for i in candidates[0]["official_ids"]}
        ingredients = active_ingredient_label and not result["active_moiety_review_required"]
        if status == "EXACT_ENTITY" and (exact_id or ingredients) and package_label_provenance == "physical_pack":
            result["semantic_tier"] = "PACK_VERIFIED_IDENTITY"
        elif dosage_form and not any((registration_id, strength, holder_or_labeler, active_ingredient_label)):
            result["semantic_tier"] = "INDEX_CANDIDATE_UNIQUE_BY_DOSAGE_FORM"
        else:
            result["semantic_tier"] = "INDEX_CANDIDATE_UNIQUE"
    else:
        result["semantic_tier"] = status
    return result

def main():
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument("brand",nargs="?")
    parser.add_argument("--mode",choices=MODES,default=MODES[0])
    parser.add_argument("--country")
    parser.add_argument("--index-path", "--db", type=Path)
    parser.add_argument("--package-label-provenance", choices=["physical_pack"])
    for f in ("registration-id","dosage-form","strength","holder-or-labeler"):
        parser.add_argument("--"+f)
    parser.add_argument("--active-ingredient-label",action="append")
    parser.add_argument("--schema",choices=["mcp","function"])
    args = vars(parser.parse_args())
    schema = args.pop("schema")
    try:
        value = (MCP_TOOL if schema=="mcp" else FUNCTION_TOOL) if schema else verify_query(**args)
    except (ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(value,ensure_ascii=True,indent=2))

if __name__ == "__main__":
    main()
