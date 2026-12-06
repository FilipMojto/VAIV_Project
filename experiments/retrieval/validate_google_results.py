#!/usr/bin/env python3
"""Validate Google search results against the local BGG dataset."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[2]

RESULTS_PATH = PROJECT_ROOT / "data/google/google_results.tsv"
MANIFEST_PATH = (
    PROJECT_ROOT / "data/assessment/formal_evaluation/manifest.json"
)
ASSESSMENT_DIR = PROJECT_ROOT / "data/assessment/formal_evaluation"

EXPECTED_COLUMNS = [
    "query_id",
    "query",
    "search_expression",
    "rank",
    "result_title",
    "result_url",
    "app_id",
]

BGG_URL_PATTERN = re.compile(
    r"^/boardgame/(\d+)(?:/|$)",
    re.IGNORECASE,
)


def load_manifest():
    with MANIFEST_PATH.open(encoding="utf-8-sig") as file:
        return json.load(file)


def load_dataset_ids(filename):
    path = PROJECT_ROOT / "data/bgg_games" / filename

    ids = set()

    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")

        if "app_id" not in (reader.fieldnames or []):
            raise ValueError(f"Dataset has no app_id column: {path}")

        for row in reader:
            app_id = row["app_id"].strip()
            if app_id:
                ids.add(app_id)

    return ids


def extract_bgg_id(url):
    """Extract a board game ID from a direct BGG boardgame URL."""

    parsed = urlparse(url.strip())

    if parsed.scheme not in {"http", "https"}:
        return None

    hostname = (parsed.hostname or "").lower()

    if hostname not in {
        "boardgamegeek.com",
        "www.boardgamegeek.com",
    }:
        return None

    match = BGG_URL_PATTERN.match(parsed.path)

    return match.group(1) if match else None


def main():
    parser = argparse.ArgumentParser(
        description="Validate manually collected Google search results."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=RESULTS_PATH,
        help="Google results TSV file.",
    )
    args = parser.parse_args()

    manifest = load_manifest()
    queries = {
        item["query_id"]: item["query"]
        for item in manifest["queries"]
    }

    dataset_ids = load_dataset_ids(manifest["source_filename"])

    print("=" * 72)
    print("GOOGLE RESULTS VALIDATION")
    print("=" * 72)
    print(f"Input file:       {args.input}")
    print(f"Dataset IDs:      {len(dataset_ids)}")
    print(f"Expected queries: {len(queries)}")

    if not args.input.is_file():
        print(f"\nERROR: Input file not found: {args.input}")
        return 1

    with args.input.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")

        if reader.fieldnames != EXPECTED_COLUMNS:
            print("\nERROR: Unexpected TSV header.")
            print(f"Expected: {EXPECTED_COLUMNS}")
            print(f"Found:    {reader.fieldnames}")
            return 1

        rows = list(reader)

    errors = []
    warnings = []

    seen_ranks = set()
    seen_app_ids = set()
    query_counts = {query_id: 0 for query_id in queries}

    mapped_count = 0
    unmapped_count = 0

    for line_number, row in enumerate(rows, start=2):
        query_id = row["query_id"].strip()
        query = row["query"].strip()
        rank_text = row["rank"].strip()
        title = row["result_title"].strip()
        url = row["result_url"].strip()
        app_id = (row["app_id"] or "").strip()

        prefix = f"Line {line_number}"

        if query_id not in queries:
            errors.append(f"{prefix}: Unknown query_id '{query_id}'.")
            continue

        query_counts[query_id] += 1

        if query != queries[query_id]:
            errors.append(
                f"{prefix}: Query text does not match {query_id}."
            )

        if not title:
            errors.append(f"{prefix}: Missing result_title.")

        if not url:
            errors.append(f"{prefix}: Missing result_url.")

        try:
            rank = int(rank_text)
            if rank < 1:
                raise ValueError
        except ValueError:
            errors.append(f"{prefix}: Invalid rank '{rank_text}'.")
            continue

        rank_key = (query_id, rank)

        if rank_key in seen_ranks:
            errors.append(
                f"{prefix}: Duplicate rank {rank} for {query_id}."
            )
        seen_ranks.add(rank_key)

        if not url:
            continue

        extracted_id = extract_bgg_id(url)

        if extracted_id is None:
            unmapped_count += 1

            if app_id:
                errors.append(
                    f"{prefix}: Non-BGG URL has app_id '{app_id}'."
                )
            else:
                warnings.append(
                    f"{prefix}: Result is not a direct BGG game URL."
                )
            continue

        if app_id and app_id != extracted_id:
            errors.append(
                f"{prefix}: app_id '{app_id}' does not match "
                f"URL ID '{extracted_id}'."
            )
            continue

        if extracted_id not in dataset_ids:
            unmapped_count += 1
            warnings.append(
                f"{prefix}: BGG game {extracted_id} is not in the dataset."
            )
            continue

        mapped_count += 1
        effective_id = extracted_id

        app_key = (query_id, effective_id)

        if app_key in seen_app_ids:
            warnings.append(
                f"{prefix}: Duplicate game {effective_id} in {query_id}."
            )
        seen_app_ids.add(app_key)

    print("\n========== QUERY COUNTS ==========")

    for query_id, query in queries.items():
        print(
            f"{query_id}: {query_counts[query_id]:3} results "
            f"| {query}"
        )

    print("\n========== MAPPING SUMMARY ==========")
    print(f"Total rows:       {len(rows)}")
    print(f"Mapped to BGG:    {mapped_count}")
    print(f"Unmapped:         {unmapped_count}")

    if warnings:
        print(f"\n========== WARNINGS ({len(warnings)}) ==========")
        for warning in warnings:
            print(f"WARNING: {warning}")

    if errors:
        print(f"\n========== ERRORS ({len(errors)}) ==========")
        for error in errors:
            print(f"ERROR: {error}")

        print("\nValidation FAILED.")
        return 1

    print("\nValidation PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
