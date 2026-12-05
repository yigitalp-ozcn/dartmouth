"""Safe sample maintenance: preview by default, apply only the reviewed manifest."""
import argparse
import json
from pathlib import Path

from .maintenance import apply_manifest, preview


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--plan", type=Path, help="Previously reviewed JSON manifest (required with --apply)")
    args = parser.parse_args(argv)
    if args.apply and not args.plan:
        parser.error("--apply requires --plan reviewed-seed.json")
    if args.plan and not args.apply:
        parser.error("--plan is only used with --apply; default preview writes JSON to stdout")
    result = apply_manifest(json.loads(args.plan.read_text(encoding="utf-8"))) if args.apply else preview()
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
