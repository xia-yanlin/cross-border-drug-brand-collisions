"""Screen one brand and physical-pack country using a local immutable index."""
import argparse
import json
import sys
sys.dont_write_bytecode = True

if __package__:
    from .country_normalization import CountryResolutionError
    from .drug_identity_guard import DrugIdentityGuard
else:
    from country_normalization import CountryResolutionError
    from drug_identity_guard import DrugIdentityGuard

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brand")
    parser.add_argument("--country")
    parser.add_argument("--db")
    args = parser.parse_args()
    try:
        result = DrugIdentityGuard(args.db).verify_drug_identity(args.brand, args.country)
    except CountryResolutionError as exc:
        parser.error(str(exc))
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=True))

if __name__ == "__main__":
    main()

