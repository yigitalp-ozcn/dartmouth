"""Print the latest "Detaylı bilgi al" requests from the landing page (api.md, "Leads").

  uv run python -m app.maintenance.leads            # last 50
  uv run python -m app.maintenance.leads --limit 200
"""
import argparse
import json

from ..db import fetchall


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=50)
    args = parser.parse_args()
    rows = fetchall("SELECT id, created_at::text AS created_at, name, email, company, kind, budget, message "
                    "FROM leads ORDER BY id DESC LIMIT %(n)s", {"n": max(1, args.limit)})
    print(json.dumps(rows, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
