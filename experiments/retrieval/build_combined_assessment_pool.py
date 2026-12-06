
"""Build a unified relevance-assessment pool from TF-IDF, Lucene and Google.

Dry-run by default. Use --write to create the combined assessment pool.
Existing assessment files are read-only and never modified.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path


TFIDF_RESULTS = Path(
    "data/comparison_results/tfidf_vs_lucene/rankings_long.tsv"
)
LUCENE_DIR = Path("data/lucene_experiment_results/bgg_only")
GOOGLE_RESULTS = Path("data/google/google_results.tsv")

SOURCE_DIR = Path("data/bgg_games")
SOURCE_FILE = SOURCE_DIR / "bgg_games_deduplicated_20261121_003935.tsv"

TFIDF_COMPLETED_DIR = Path("data/assessment/completed")
LUCENE_COMPLETED_DIR = Path(
    "data/assessment/lucene_extension_completed"
)

OUTPUT_DIR = Path("data/assessment/combined")

TFIDF_CONFIGURATION = (
    "tf_log_average__idf_smoothed__norm_euclidean"
)

TOP_K = 10
RANDOM_SEED = 20261206

FORMAL_QUERIES = [
    ("Q01", "cooperative disease", "cooperative_disease"),
    ("Q02", "medieval economic strategy", "medieval_economic_strategy"),
    ("Q03", "space exploration", "space_exploration"),
    ("Q04", "deck building fantasy", "deck_building_fantasy"),
    ("Q05", "hidden role deduction", "hidden_role_deduction"),
    ("Q06", "civilization development", "civilization_development"),
    ("Q07", "train route building", "train_route_building"),
    ("Q08", "negotiation trading", "negotiation_trading"),
    ("Q09", "solo adventure campaign", "solo_adventure_campaign"),
]

ASSESSMENT_FIELDS = [
    "assessment_id",
    "app_id",
    "game_title",
    "release_year",
    "short_description",
    "description",
    "game_type",
    "game_category",
    "game_mechanic",
    "designer",
    "publisher",
    "relevance_grade",
]

LIST_FIELDS = {"game_type", "game_category", "game_mechanic"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def read_tsv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")

        if not reader.fieldnames:
            raise ValueError(f"Missing TSV header: {path}")

        return reader.fieldnames, list(reader)


def write_json(path: Path, data: dict) -> None:
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2, ensure_ascii=False)
        file.write("\n")


def format_list_field(value: str) -> str:
    """Convert serialized lists into readable semicolon-separated text."""

    value = (value or "").strip()

    if not value:
        return ""

    parsed = None

    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(value)
            break
        except (ValueError, SyntaxError, TypeError, json.JSONDecodeError):
            pass

    if isinstance(parsed, (list, tuple, set)):
        return "; ".join(str(item) for item in parsed if item is not None)

    return value


def load_source_documents():
    documents = {}

    required = {
        "app_id",
        "game_title",
        "release_year",
        "short_description",
        "description",
        "game_type",
        "game_category",
        "game_mechanic",
        "designer",
        "publisher",
    }

    with SOURCE_FILE.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file, delimiter="\t")

        missing = required - set(reader.fieldnames or [])

        if missing:
            raise ValueError(
                f"BGG source is missing fields: {sorted(missing)}"
            )

        for row in reader:
            app_id = str(row["app_id"]).strip()

            if not app_id:
                raise ValueError("Empty app_id in BGG source.")

            if app_id in documents:
                raise ValueError(f"Duplicate BGG app_id: {app_id}")

            documents[app_id] = {
                field: (
                    format_list_field(row[field])
                    if field in LIST_FIELDS
                    else row[field]
                )
                for field in ASSESSMENT_FIELDS
                if field not in {
                    "assessment_id",
                    "app_id",
                    "relevance_grade",
                }
            }

    return documents


def add_appearance(pool, query_id, app_id, appearance):
    if app_id not in pool[query_id]:
        pool[query_id][app_id] = {
            "appearances": [],
        }

    pool[query_id][app_id]["appearances"].append(appearance)


def load_tfidf_results(pool):
    fieldnames, rows = read_tsv(TFIDF_RESULTS)

    required = {
        "query_id",
        "query",
        "retrieval_system",
        "configuration",
        "app_id",
        "game_title",
        "rank",
        "score",
    }

    if not required.issubset(fieldnames):
        raise ValueError(
            f"TF-IDF rankings missing fields: "
            f"{sorted(required - set(fieldnames))}"
        )

    selected = defaultdict(list)

    for row in rows:
        if (
            row["retrieval_system"] == "tfidf"
            and row["configuration"] == TFIDF_CONFIGURATION
        ):
            selected[row["query_id"]].append(row)

    for query_id, query, _ in FORMAL_QUERIES:
        results = sorted(
            selected.get(query_id, []),
            key=lambda row: int(row["rank"]),
        )[:TOP_K]

        if len(results) != TOP_K:
            raise ValueError(
                f"{query_id}: expected {TOP_K} TF-IDF results, "
                f"found {len(results)}"
            )

        seen = set()

        for row in results:
            if row["query"] != query:
                raise ValueError(f"Unexpected TF-IDF query for {query_id}")

            app_id = str(row["app_id"])

            if app_id in seen:
                raise ValueError(
                    f"Duplicate TF-IDF app_id {app_id} in {query_id}"
                )

            seen.add(app_id)

            add_appearance(
                pool,
                query_id,
                app_id,
                {
                    "system": "tfidf",
                    "rank": int(row["rank"]),
                    "score": float(row["score"]),
                    "configuration": TFIDF_CONFIGURATION,
                },
            )


def load_lucene_results(pool):
    reports = list(LUCENE_DIR.glob("*.json"))
    reports_by_query = {}

    for path in reports:
        report = json.loads(path.read_text(encoding="utf-8"))

        query_id = report["query"]["id"]

        if query_id in reports_by_query:
            raise ValueError(f"Multiple Lucene reports for {query_id}")

        if report["index"]["type"] != "bgg_only":
            raise ValueError(f"Unexpected Lucene index in {path}")

        if report["query"]["text"] != dict(
            (qid, query) for qid, query, _ in FORMAL_QUERIES
        )[query_id]:
            raise ValueError(f"Unexpected Lucene query in {path}")

        reports_by_query[query_id] = (path, report)

    for query_id, _, _ in FORMAL_QUERIES:
        if query_id not in reports_by_query:
            raise ValueError(f"Missing Lucene report for {query_id}")

        path, report = reports_by_query[query_id]
        results = report["top_results"][:TOP_K]

        if len(results) != TOP_K:
            raise ValueError(
                f"{query_id}: expected {TOP_K} Lucene results, "
                f"found {len(results)}"
            )

        seen = set()

        for item in results:
            app_id = str(item["app_id"])

            if app_id in seen:
                raise ValueError(
                    f"Duplicate Lucene app_id {app_id} in {query_id}"
                )

            seen.add(app_id)

            add_appearance(
                pool,
                query_id,
                app_id,
                {
                    "system": "lucene_bgg_only",
                    "rank": int(item["rank"]),
                    "score": float(item["score"]),
                    "report": path.name,
                },
            )


def load_google_results(pool):
    fieldnames, rows = read_tsv(GOOGLE_RESULTS)

    required = {
        "query_id",
        "query",
        "rank",
        "result_title",
        "result_url",
        "app_id",
    }

    if not required.issubset(fieldnames):
        raise ValueError(
            f"Google results missing fields: "
            f"{sorted(required - set(fieldnames))}"
        )

    unmapped_google = defaultdict(list)

    for query_id, query, _ in FORMAL_QUERIES:
        results = [
            row for row in rows
            if row["query_id"] == query_id
            and int(row["rank"]) <= TOP_K
        ]

        if len(results) != TOP_K:
            raise ValueError(
                f"{query_id}: expected {TOP_K} original Google results, "
                f"found {len(results)}"
            )

        for row in results:
            if row["query"] != query:
                raise ValueError(f"Unexpected Google query for {query_id}")

            app_id = (row["app_id"] or "").strip()

            appearance = {
                "system": "google",
                "rank": int(row["rank"]),
                "result_title": row["result_title"],
                "result_url": row["result_url"],
                "search_expression": row["search_expression"],
            }

            # Preserve unmapped results in provenance, not in the pool.
            if not app_id:
                unmapped_google[query_id].append({
                    "app_id": None,
                    "reason": "No BGG app_id could be mapped",
                    "appearances": [appearance],
                })
                continue

            add_appearance(
                pool,
                query_id,
                app_id,
                appearance,
            )

    return unmapped_google


def load_existing_grades():
    grades = defaultdict(dict)
    sources = [
        TFIDF_COMPLETED_DIR,
        LUCENE_COMPLETED_DIR,
    ]

    for directory in sources:
        for path in sorted(directory.glob("Q*.tsv")):
            query_id = path.name[:3]

            if query_id not in dict(
                (qid, query) for qid, query, _ in FORMAL_QUERIES
            ):
                continue

            fieldnames, rows = read_tsv(path)

            if not {"app_id", "relevance_grade"}.issubset(fieldnames):
                raise ValueError(f"Invalid completed assessment: {path}")

            for row in rows:
                app_id = str(row["app_id"]).strip()
                grade = row["relevance_grade"].strip()

                if grade not in {"", "0", "1", "2"}:
                    raise ValueError(
                        f"Invalid grade {grade!r} in {path}"
                    )

                if not grade:
                    continue

                previous = grades[query_id].get(app_id)

                if previous is not None and previous != grade:
                    raise ValueError(
                        f"Conflicting grades for {query_id}/{app_id}: "
                        f"{previous} vs {grade} in {path}"
                    )

                grades[query_id][app_id] = grade

    return grades


def prepare_pool(pool, source_documents, existing_grades, unmapped_google):
    output_files = {}
    manifest_queries = []

    for query_index, (query_id, query, slug) in enumerate(FORMAL_QUERIES):
        all_candidates = pool[query_id]

        # Google may return BGG pages that are not part of our local corpus.
        # These can be excluded only if they occur exclusively in Google.
        excluded_google = []
        excluded_google.extend(unmapped_google.get(query_id, []))

        for app_id in sorted(set(all_candidates) - set(source_documents)):
            appearances = all_candidates[app_id]["appearances"]

            non_google = [
                item for item in appearances
                if item["system"] != "google"
            ]

            if non_google:
                raise ValueError(
                    f"{query_id}: candidate {app_id} is missing from the "
                    f"local BGG source but appears in non-Google results: "
                    f"{non_google}"
                )

            google_appearances = [
                item for item in appearances
                if item["system"] == "google"
            ]

            excluded_google.append({
                "app_id": app_id,
                "reason": "Not present in the local BGG evaluation corpus",
                "appearances": google_appearances,
            })

        # Only documents available in the local corpus enter the shared pool.
        candidates = {
            app_id: candidate
            for app_id, candidate in all_candidates.items()
            if app_id in source_documents
        }

        ordered_ids = sorted(candidates)
        random.Random(RANDOM_SEED + query_index).shuffle(ordered_ids)

        rows = []
        provenance = []

        reused = 0

        for position, app_id in enumerate(ordered_ids, start=1):
            grade = existing_grades[query_id].get(app_id, "")

            if grade:
                reused += 1

            assessment_id = f"CB-{query_id}-{position:03d}"

            rows.append({
                "assessment_id": assessment_id,
                "app_id": app_id,
                **source_documents[app_id],
                "relevance_grade": grade,
            })

            appearances = sorted(
                candidates[app_id]["appearances"],
                key=lambda item: (item["system"], item["rank"]),
            )

            provenance.append({
                "assessment_id": assessment_id,
                "app_id": app_id,
                "appearances": appearances,
                "reused_grade": grade or None,
            })

        filename = f"{query_id}_{slug}.tsv"

        output_files[filename] = {
            "fieldnames": ASSESSMENT_FIELDS,
            "rows": rows,
        }

        output_files[f"provenance/{query_id}_provenance.json"] = {
            "data": {
                "query_id": query_id,
                "query": query,
                "documents": provenance,
                "excluded_google_results": excluded_google,
            }
        }

        system_counts = Counter(
            appearance["system"]
            for candidate in candidates.values()
            for appearance in candidate["appearances"]
        )

        manifest_queries.append({
            "query_id": query_id,
            "query": query,
            "unique_candidates": len(rows),
            "reused_grades": reused,
            "new_grades_required": len(rows) - reused,
            "appearances_by_system": dict(system_counts),
            "assessment_file": filename,
            "provenance_file": f"provenance/{query_id}_provenance.json",
            "excluded_google_candidates": len(excluded_google),
        })

    manifest = {
        "description": (
            "Unified relevance-assessment pool from selected TF-IDF, "
            "Lucene BM25 BGG-only and Google BGG search results."
        ),
        "source_dataset": {
            "filename": SOURCE_FILE.name,
            "sha256": sha256_file(SOURCE_FILE),
            "document_count": len(source_documents),
        },
        "systems": [
            "tfidf",
            "lucene_bgg_only",
            "google",
        ],
        "tfidf_configuration": TFIDF_CONFIGURATION,
        "top_k_per_system": TOP_K,
        "random_seed": RANDOM_SEED,
        "assessment_scale": {
            "0": "Not relevant",
            "1": "Partially relevant",
            "2": "Highly relevant",
        },
        "queries": manifest_queries,
        "total_unique_candidates": sum(
            item["unique_candidates"] for item in manifest_queries
        ),
        "total_reused_grades": sum(
            item["reused_grades"] for item in manifest_queries
        ),
        "total_new_grades_required": sum(
            item["new_grades_required"] for item in manifest_queries
        ),
        "total_excluded_google_candidates": sum(
            item["excluded_google_candidates"]
            for item in manifest_queries
        ),
    }

    output_files["manifest.json"] = {"data": manifest}

    return output_files, manifest


def write_output(output_files):
    if OUTPUT_DIR.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT_DIR}. "
            "Inspect it before attempting another write."
        )

    OUTPUT_DIR.mkdir(parents=True)
    (OUTPUT_DIR / "provenance").mkdir()

    try:
        for relative_path, item in output_files.items():
            path = OUTPUT_DIR / relative_path
            path.parent.mkdir(parents=True, exist_ok=True)

            if "rows" in item:
                with path.open(
                    "w",
                    encoding="utf-8-sig",
                    newline="",
                ) as file:
                    writer = csv.DictWriter(
                        file,
                        fieldnames=item["fieldnames"],
                        delimiter="\t",
                        extrasaction="raise",
                    )
                    writer.writeheader()
                    writer.writerows(item["rows"])
            else:
                write_json(path, item["data"])

    except Exception:
        import shutil
        shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(
        description="Build a unified relevance-assessment pool."
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the pool. Without this flag, perform a dry run.",
    )
    args = parser.parse_args()

    print("=== BUILDING COMBINED ASSESSMENT POOL ===")

    for path in (
        TFIDF_RESULTS,
        GOOGLE_RESULTS,
        SOURCE_FILE,
        LUCENE_DIR,
    ):
        if not path.exists():
            raise FileNotFoundError(f"Required input does not exist: {path}")

    source_documents = load_source_documents()
    print(
        f"PASS: Loaded {len(source_documents):,} unique BGG source records."
    )

    pool = defaultdict(dict)

    load_tfidf_results(pool)
    print("PASS: Loaded top 10 from the selected TF-IDF configuration.")

    load_lucene_results(pool)
    print("PASS: Loaded top 10 from Lucene BGG-only.")

    unmapped_google = load_google_results(pool)
    print("PASS: Loaded Google top-10 results and preserved unmapped results.")

    existing_grades = load_existing_grades()
    print("PASS: Existing completed assessments loaded.")

    output_files, manifest = prepare_pool(
        pool,
        source_documents,
        existing_grades,
        unmapped_google,
    )

    print("\n========== COMBINED POOL SUMMARY ==========")

    for item in manifest["queries"]:
        print(
            f"{item['query_id']} - {item['query']}: "
            f"{item['unique_candidates']} unique games | "
            f"{item['reused_grades']} existing grades | "
            f"{item['new_grades_required']} new grades required"
        )

    print("\n========== TOTALS ==========")
    print("Unique candidates:", manifest["total_unique_candidates"])
    print("Reused grades:", manifest["total_reused_grades"])
    print("New grades required:", manifest["total_new_grades_required"])
    print("Output directory:", OUTPUT_DIR)

    if args.write:
        write_output(output_files)
        print("\nPASS: Combined assessment pool created.")
    else:
        print("\nDRY RUN: No files were written.")
        print("Run with --write to create the pool.")


if __name__ == "__main__":
    main()
