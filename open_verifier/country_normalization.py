"""Resolve a physical-pack country independently of mounted index coverage."""
import json
from pathlib import Path
import unicodedata

class CountryResolutionError(ValueError):
    """The supplied country could not be identified."""

def _key(name):
    folded = unicodedata.normalize("NFKD", name.casefold())
    return " ".join("".join(c for c in folded if not unicodedata.combining(c)).split())

_COUNTRIES = json.loads(Path(__file__).with_name("country_names.json").read_text(encoding="utf-8"))
_ISO3 = {values[0]: code for code, values in _COUNTRIES.items()}
_NAMES = {}
for code, (_, *aliases) in _COUNTRIES.items():
    for alias in aliases:
        key = _key(alias)
        if key in _NAMES and _NAMES[key] != code:
            raise RuntimeError("Ambiguous country catalog entry")
        _NAMES[key] = code

def normalize_country(raw_input):
    code = None
    strict = False
    if raw_input is None or isinstance(raw_input, str) and not raw_input.strip():
        reason = "missing_country"
    elif isinstance(raw_input, str):
        value = raw_input.strip()
        upper = value.upper()
        if value.isascii() and upper in _COUNTRIES:
            code = upper
            strict = raw_input == code
            reason = "strict_iso2" if strict else "iso2_case_or_space_normalized"
        elif value.isascii() and upper in _ISO3:
            code, reason = _ISO3[upper], "iso3_normalized"
        else:
            code, reason = _NAMES.get(_key(value)), "country_alias_normalized"
            if code is None:
                raise CountryResolutionError("Unrecognized country. Supply a country name, ISO-2, ISO-3 or null.")
    else:
        raise CountryResolutionError("Country must be text or null.")
    return dict(normalized_country=code, strict_iso2=strict, resolution_reason=reason, raw_input=raw_input)

def validate_country(country):
    return normalize_country(country)["normalized_country"]

