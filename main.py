"""CLI entry point for CandidateUnifier.

Usage:
    python main.py --inputs sample_data/input/inputs.json --output output.json
    python main.py --inputs sample_data/input/inputs.json --config configs/custom_config.json --output output_custom.json
    python main.py --inputs sample_data/input/inputs.json --print
"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from src.transformer import CandidateTransformer


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stderr)],
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="CandidateUnifier: merge multi-source candidate data.")
    parser.add_argument("--inputs", required=True, help="Path to inputs JSON file")
    parser.add_argument("--config", required=False, help="Path to runtime output config JSON file")
    parser.add_argument("--output", required=False, help="Path to write output JSON (default: stdout)")
    parser.add_argument("--print", dest="print_stdout", action="store_true", help="Force print to stdout")
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()

    setup_logging(args.log_level)
    logger = logging.getLogger("main")

    try:
        with open(args.inputs, encoding="utf-8") as f:
            inputs = json.load(f)
    except Exception as exc:  # noqa: BLE001
        logger.error("Could not load inputs file '%s': %s", args.inputs, exc)
        return 1

    config = None
    if args.config:
        try:
            with open(args.config, encoding="utf-8") as f:
                config = json.load(f)
        except Exception as exc:  # noqa: BLE001
            logger.error("Could not load config file '%s': %s", args.config, exc)
            return 1

    try:
        transformer = CandidateTransformer()
        result = transformer.transform(inputs, config)
    except Exception as exc:  # noqa: BLE001
        logger.error("Pipeline failed: %s", exc)
        return 1

    output_json = json.dumps(result, indent=2, default=str)

    if args.output and not args.print_stdout:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output_json)
        print(f"Wrote output to {args.output}")
    else:
        print(output_json)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
