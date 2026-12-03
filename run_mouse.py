"""CLI entrypoint for the refactored AI Virtual Mouse (Stage 2)."""

from __future__ import annotations

import argparse
from pathlib import Path

from virtual_mouse.actions import GestureMappingConfig
from virtual_mouse.config import EngineConfig
from virtual_mouse.engine import VirtualMouseEngine


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="AI Virtual Mouse (Stage 2)")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional path to a JSON EngineConfig file.",
    )
    parser.add_argument(
        "--mappings",
        type=Path,
        default=None,
        help="Optional path to a JSON GestureMappingConfig file.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run without opening the OpenCV preview window.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = EngineConfig.from_json(args.config) if args.config else EngineConfig()
    mappings = (
        GestureMappingConfig.from_json(args.mappings) if args.mappings else None
    )
    engine = VirtualMouseEngine(config=config, mappings=mappings)
    engine.run(show_window=not args.headless)


if __name__ == "__main__":
    main()
