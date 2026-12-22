"""Render a tutorial into a fresh review folder."""
from argparse import ArgumentParser
from pathlib import Path

from .production import render


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--synthesize", action="store_true")
    args = parser.parse_args()
    print(render(**vars(args)))


if __name__ == "__main__":
    main()
