"""Run a local demo from the repository root with python -m demos."""
import argparse
from . import render

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("script")
parser.add_argument("output", help="A new folder for the MP4 and supporting files")
parser.add_argument("--dashboard", default="docs/dashboard")
args = parser.parse_args()
print(render(args.script, args.output, args.dashboard))
