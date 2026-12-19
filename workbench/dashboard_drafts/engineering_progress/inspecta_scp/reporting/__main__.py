import argparse
import json
from pathlib import Path
from . import export


def main():
    parser = argparse.ArgumentParser(description="Create an offline comparison report")
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path, help="New .odt or .html file")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Evidence root (default: current directory)")
    args = parser.parse_args()
    try:
        print(export(json.loads(args.input.read_text(encoding="utf-8")), args.output, root=args.root))
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
