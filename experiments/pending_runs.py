#!/usr/bin/env python3
"""Expand experiment matrix args into a queue TXT file."""

from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build queue.txt from matrix args.")
    parser.add_argument("--configs", nargs="+", required=True, help="Config file paths")
    parser.add_argument("--modes", nargs="+", required=True, help="Modes (e.g. ecmp, flowlet, hula)")
    parser.add_argument("--seeds", nargs="+", type=int, required=True, help="Seeds list")
    parser.add_argument("--retry-bad", type=int, default=0, help="Whether to retry failed runs (0/1)")
    parser.add_argument(
        "--ok-file",
        default="experiments/ok.jsonl",
        help="Path to ok.jsonl (default: experiments/ok.jsonl)",
    )
    parser.add_argument(
        "--bad-file",
        default="experiments/bad.jsonl",
        help="Path to bad.jsonl (default: experiments/bad.jsonl)",
    )
    parser.add_argument(
        "--out",
        default="experiments/queue.txt",
        help="Output TXT path (default: experiments/queue.txt)",
    )
    return parser.parse_args()


def load_seen_ids(path: Path) -> set[int]:
    seen: set[int] = set()
    if not path.exists():
        return seen
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "id" in rec and rec["id"] is not None:
                seen.add(int(rec["id"]))
    return seen


# clean bad.jsonl if idx is in ok.jsonl
def clean_bad_jsonl(bad_path: Path, ok_ids: set[int]) -> None:
    if not bad_path.exists():
        return
    bad_rows = []
    with bad_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "id" in rec and rec["id"] is not None and int(rec["id"]) not in ok_ids:
                bad_rows.append(rec)
    with bad_path.open("w", encoding="utf-8", newline="\n") as f:
        for row in bad_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    args = parse_args()
    print("args:", vars(args))

    ok_ids = load_seen_ids(Path(args.ok_file))
    clean_bad_jsonl(Path(args.bad_file), ok_ids)
    bad_ids = load_seen_ids(Path(args.bad_file))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    ids = []
    for idx, (cfg, mode, seed) in enumerate(
        itertools.product(args.configs, args.modes, args.seeds), start=1
    ):
        if idx in ok_ids:
            continue
        if args.retry_bad == 0 and idx in bad_ids:
            continue
        if args.retry_bad == 1 and idx not in bad_ids:
            continue
        ids.append(idx)

    with out_path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(" ".join(str(i) for i in ids) + "\n")

    print(f"wrote {len(ids)} items to {out_path}")


if __name__ == "__main__":
    main()