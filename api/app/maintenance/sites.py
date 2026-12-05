"""List sites and delete them (with their data and files). Preview by default; --apply deletes. Cannot be undone.

  uv run python -m app.maintenance.sites                         # list every site with its size
  uv run python -m app.maintenance.sites --delete demo agempty   # preview what would be deleted
  uv run python -m app.maintenance.sites --delete demo agempty --apply
"""
import argparse
import json

from ..query.admin import delete_site, site_overview


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--delete", nargs="+", metavar="SITE_ID", help="site ids to delete")
    parser.add_argument("--apply", action="store_true", help="really delete (default: preview only)")
    args = parser.parse_args()
    sites = {s["id"]: s for s in site_overview()}
    if not args.delete:
        print(json.dumps(list(sites.values()), ensure_ascii=False, indent=2))
        return
    unknown = [s for s in args.delete if s not in sites]
    if unknown:
        raise SystemExit(f"unknown site(s): {', '.join(unknown)}")
    if not args.apply:
        print(json.dumps({"preview": [sites[s] for s in args.delete],
                          "note": "nothing deleted; re-run with --apply"}, ensure_ascii=False, indent=2))
        return
    print(json.dumps({"deleted": [delete_site(s) for s in args.delete]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
