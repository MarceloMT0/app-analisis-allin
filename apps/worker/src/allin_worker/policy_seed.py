"""Command-line entry for previewing or applying a set of maintenance policies."""

import argparse
import json
from collections.abc import Callable


def run_policy_seed(run: Callable[..., dict], description: str, apply_help: str) -> None:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--apply", action="store_true", help=apply_help)
    print(json.dumps(run(apply=parser.parse_args().apply), indent=2, ensure_ascii=False))
