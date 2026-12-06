
"""Evaluate TF-IDF, Lucene BM25 and Google rankings against pooled judgments."""

import argparse
import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


TFIDF_CONFIGURATION = "tf_log_average__idf_smoothed__norm_euclidean"
TOP_K = 10

RANKINGS_PATH = Path(
    "data/comparison_results/tfidf_vs_lucene/rankings_long.tsv"
)
LUCENE_DIR = Path("data/lucene_experiment_results/bgg_only")
GOOGLE_RESULTS = Path("data/google/google_results.tsv")
ASSESSMENT_DIR = Path("data/assessment/combined_completed")

OUTPUT_DIR = Path("data/comparison_results/combined_evaluation")
POOL_MANIFEST = Path("data/assessment/combined/manifest.json")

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

SYSTEMS = ("tfidf", "lucene_bgg_only", "google")


def read_tsv(path, expected_columns=None, allow_missing_trailing=False):
    """Read headered TSV files, or headerless files with a supplied schema."""

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, delimiter="\t")
        raw_rows = [
            row for row in reader
            if row and any(field.strip() for field in row)
        ]

    if not raw_rows:
        raise ValueError(f"Empty TSV file: {path}")

    if expected_columns is not None:
        # Headerless or optionally headered file with a known schema.
        if raw_rows[0] == expected_columns:
            data_rows = raw_rows[1:]
        else:
            data_rows = raw_rows

        rows = []

        for line_number, fields in enumerate(data_rows, start=1):
            if len(fields) != len(expected_columns):
                raise ValueError(
                    f"{path}: expected {len(expected_columns)} columns, "
                    f"found {len(fields)} in data row {line_number}."
                )

            rows.append(dict(zip(expected_columns, fields)))

        return rows


    # Generic headered TSV file.
    header = raw_rows[0]

    if len(header) != len(set(header)):
        raise ValueError(f"{path}: duplicate column names in TSV header.")

    rows = []

    for line_number, fields in enumerate(raw_rows[1:], start=2):
        if len(fields) < len(header):
            if not allow_missing_trailing:
                raise ValueError(
                    f"{path}: row {line_number} has {len(fields)} fields; "
                    f"expected {len(header)}."
                )

            fields = fields + [""] * (len(header) - len(fields))

        elif len(fields) > len(header):
            raise ValueError(
                f"{path}: row {line_number} has {len(fields)} fields; "
                f"expected {len(header)}."
            )

        rows.append(dict(zip(header, fields)))

    return rows



def load_judgments():
    """Load all completed combined relevance judgments."""

    judgments = {}
    titles = {}

    for query_id, query, slug in FORMAL_QUERIES:
        path = ASSESSMENT_DIR / f"{query_id}_{slug}.tsv"

        if not path.is_file():
            raise FileNotFoundError(path)

        rows = read_tsv(path, expected_columns=[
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
        ])
        query_judgments = {}
        query_titles = {}

        for row in rows:
            app_id = str(row["app_id"]).strip()
            grade_text = row["relevance_grade"].strip()

            if not app_id:
                raise ValueError(f"{path}: empty app_id.")

            if app_id in query_judgments:
                raise ValueError(
                    f"{query_id}: duplicate judgment for {app_id}."
                )

            if grade_text not in {"0", "1", "2"}:
                raise ValueError(
                    f"{path}: invalid or missing grade "
                    f"{grade_text!r} for {app_id}."
                )

            query_judgments[app_id] = int(grade_text)
            query_titles[app_id] = row["game_title"]

        if not query_judgments:
            raise ValueError(f"{query_id}: no judgments loaded.")

        judgments[query_id] = query_judgments
        titles[query_id] = query_titles

    return judgments, titles


def validate_top_k(results, query_id, system):
    """Validate original ranks and result count."""

    results.sort(key=lambda item: item["rank"])

    ranks = [item["rank"] for item in results]

    if ranks != list(range(1, TOP_K + 1)):
        raise ValueError(
            f"{query_id}/{system}: expected ranks 1-{TOP_K}, "
            f"found {ranks}."
        )

    return results


def load_tfidf():
    """Load the selected TF-IDF configuration."""

    rows = read_tsv(RANKINGS_PATH)
    rankings = {}

    for query_id, query, _ in FORMAL_QUERIES:
        results = []

        for row in rows:
            if (
                row["query_id"] != query_id
                or row["retrieval_system"] != "tfidf"
                or row["configuration"] != TFIDF_CONFIGURATION
                or int(row["rank"]) > TOP_K
            ):
                continue

            if row["query"] != query:
                raise ValueError(f"{query_id}: unexpected TF-IDF query.")

            result = {
                "rank": int(row["rank"]),
                "app_id": str(row["app_id"]).strip(),
                "title": row["game_title"],
                "score": float(row["score"]),
            }

            if not result["app_id"] or not math.isfinite(result["score"]):
                raise ValueError(f"{query_id}: invalid TF-IDF result.")

            results.append(result)

        results = validate_top_k(results, query_id, "tfidf")

        app_ids = [item["app_id"] for item in results]
        if len(app_ids) != len(set(app_ids)):
            raise ValueError(f"{query_id}: duplicate TF-IDF app_id.")

        rankings[query_id] = results

    return rankings


def load_lucene():
    """Load the BGG-only Lucene report for each query."""

    reports_by_query = {}

    for path in LUCENE_DIR.glob("*.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        query_id = report["query"]["id"]

        if query_id in reports_by_query:
            raise ValueError(f"Multiple Lucene reports for {query_id}.")

        if report["index"]["type"] != "bgg_only":
            raise ValueError(f"Unexpected Lucene index in {path}.")

        reports_by_query[query_id] = (path, report)

    rankings = {}

    for query_id, query, _ in FORMAL_QUERIES:
        if query_id not in reports_by_query:
            raise ValueError(f"Missing Lucene report for {query_id}.")

        path, report = reports_by_query[query_id]

        if report["query"]["text"] != query:
            raise ValueError(f"{query_id}: unexpected Lucene query.")

        results = []

        for item in report["top_results"][:TOP_K]:
            result = {
                "rank": int(item["rank"]),
                "app_id": str(item["app_id"]).strip(),
                "title": item["game_title"],
                "score": float(item["score"]),
                "report": path.name,
            }

            if not result["app_id"] or not math.isfinite(result["score"]):
                raise ValueError(f"{query_id}: invalid Lucene result.")

            results.append(result)

        results = validate_top_k(results, query_id, "lucene_bgg_only")

        app_ids = [item["app_id"] for item in results]
        if len(app_ids) != len(set(app_ids)):
            raise ValueError(f"{query_id}: duplicate Lucene app_id.")

        rankings[query_id] = results

    return rankings


def load_google():
    """Load the original Google top-10 results without removing duplicates."""

    rows = read_tsv(GOOGLE_RESULTS, allow_missing_trailing=True)
    rankings = {}

    for query_id, query, _ in FORMAL_QUERIES:
        results = []

        for row in rows:
            if row["query_id"] != query_id or int(row["rank"]) > TOP_K:
                continue

            if row["query"] != query:
                raise ValueError(f"{query_id}: unexpected Google query.")

            app_id = (row["app_id"] or "").strip()

            results.append({
                "rank": int(row["rank"]),
                "app_id": app_id or None,
                "title": row["result_title"],
                "url": row["result_url"],
                "search_expression": row["search_expression"],
            })

        results = validate_top_k(results, query_id, "google")

        seen = set()

        for result in results:
            app_id = result["app_id"]
            result["duplicate"] = bool(app_id and app_id in seen)

            if app_id:
                seen.add(app_id)

        rankings[query_id] = results

    return rankings


def validate_rankings(rankings, judgments, judgment_titles, system):
    """Check that every internal ranking result has a pooled judgment."""

    for query_id, results in rankings.items():
        for result in results:
            app_id = result["app_id"]

            if app_id not in judgments[query_id]:
                raise ValueError(
                    f"{query_id}/{system}: result {app_id} has no "
                    "judgment in the combined pool."
                )

            expected_title = judgment_titles[query_id][app_id]

            if result["title"] != expected_title:
                raise ValueError(
                    f"{query_id}/{system}: title mismatch for {app_id}: "
                    f"{result['title']!r} != {expected_title!r}"
                )



def calculate_metrics(ranked_results, judgments):
    """Calculate pooled relevance metrics for one ranked query."""

    total_relevant = sum(grade > 0 for grade in judgments.values())

    if total_relevant == 0:
        raise ValueError("Cannot evaluate a query with no relevant judgments.")

    retrieved_grades = []

    for result in ranked_results:
        app_id = result["app_id"]

        # Google duplicates and results outside the assessment pool
        # receive zero relevance credit, without changing their ranks.
        if result.get("duplicate", False) or not app_id:
            grade = 0
        else:
            grade = judgments.get(app_id, 0)

        retrieved_grades.append(grade)

    if len(retrieved_grades) != TOP_K:
        raise ValueError(
            f"Expected {TOP_K} grades, found {len(retrieved_grades)}."
        )

    relevant_retrieved = sum(grade > 0 for grade in retrieved_grades)

    precision = relevant_retrieved / TOP_K
    recall = relevant_retrieved / total_relevant

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall > 0
        else 0.0
    )

    def dcg(grades):
        return sum(
            (2 ** grade - 1) / math.log2(rank + 1)
            for rank, grade in enumerate(grades, start=1)
        )

    ideal_grades = sorted(judgments.values(), reverse=True)[:TOP_K]

    ideal_dcg = dcg(ideal_grades)
    actual_dcg = dcg(retrieved_grades)

    ndcg = actual_dcg / ideal_dcg if ideal_dcg > 0 else 0.0

    precision_sum = 0.0
    relevant_seen = 0

    for rank, grade in enumerate(retrieved_grades, start=1):
        if grade > 0:
            relevant_seen += 1
            precision_sum += relevant_seen / rank

    average_precision = precision_sum / total_relevant

    return {
        "precision_at_10": precision,
        "pooled_recall_at_10": recall,
        "f1_at_10": f1,
        "ndcg_at_10": ndcg,
        "pooled_ap_at_10": average_precision,
        "relevant_in_top10": relevant_retrieved,
        "relevant_in_pool": total_relevant,
    }


def evaluate_all_systems(rankings, judgments):
    """Calculate metrics for every system and query."""

    results = {}

    for query_id, _, _ in FORMAL_QUERIES:
        results[query_id] = {}

        for system in SYSTEMS:
            results[query_id][system] = calculate_metrics(
                rankings[system][query_id],
                judgments[query_id],
            )

    return results


def print_metric_results(results):
    """Print per-query metrics and macro-averaged system summaries."""

    metric_names = (
        "precision_at_10",
        "pooled_recall_at_10",
        "f1_at_10",
        "ndcg_at_10",
        "pooled_ap_at_10",
    )

    labels = {
        "tfidf": "TF-IDF",
        "lucene_bgg_only": "Lucene BM25",
        "google": "Google",
    }

    print("\n========== METRICS BY QUERY ==========")

    header = (
        f"{'Query':<6} {'System':<13} {'P@10':>8} "
        f"{'Recall@10':>11} {'F1@10':>8} "
        f"{'nDCG@10':>9} {'Pooled AP@10':>14}"
    )
    print(header)
    print("-" * len(header))

    for query_id, _, _ in FORMAL_QUERIES:
        for system in SYSTEMS:
            metrics = results[query_id][system]

            print(
                f"{query_id:<6} "
                f"{labels[system]:<13} "
                f"{metrics['precision_at_10']:>8.4f} "
                f"{metrics['pooled_recall_at_10']:>11.4f} "
                f"{metrics['f1_at_10']:>8.4f} "
                f"{metrics['ndcg_at_10']:>9.4f} "
                f"{metrics['pooled_ap_at_10']:>14.4f}"
            )

    print("\n========== MACRO-AVERAGED RESULTS ==========")
    print("Each query contributes equally to the average.\n")

    header = (
        f"{'System':<13} {'P@10':>8} {'Recall@10':>11} "
        f"{'F1@10':>8} {'nDCG@10':>9} {'Mean Pooled AP@10':>18}"
    )
    print(header)
    print("-" * len(header))

    for system in SYSTEMS:
        averages = {
            metric: sum(
                results[query_id][system][metric]
                for query_id, _, _ in FORMAL_QUERIES
            ) / len(FORMAL_QUERIES)
            for metric in metric_names
        }

        print(
            f"{labels[system]:<13} "
            f"{averages['precision_at_10']:>8.4f} "
            f"{averages['pooled_recall_at_10']:>11.4f} "
            f"{averages['f1_at_10']:>8.4f} "
            f"{averages['ndcg_at_10']:>9.4f} "
            f"{averages['pooled_ap_at_10']:>18.4f}"
        )



def calculate_macro_averages(results):
    """Calculate equal-weight macro averages across all queries."""

    metric_names = (
        "precision_at_10",
        "pooled_recall_at_10",
        "f1_at_10",
        "ndcg_at_10",
        "pooled_ap_at_10",
    )

    return {
        system: {
            metric: sum(
                results[query_id][system][metric]
                for query_id, _, _ in FORMAL_QUERIES
            ) / len(FORMAL_QUERIES)
            for metric in metric_names
        }
        for system in SYSTEMS
    }


def sha256_file(path):
    """Calculate a file's SHA-256 checksum."""

    digest = hashlib.sha256()

    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def write_tsv(path, fieldnames, rows):
    """Write a TSV file through a temporary file."""

    temporary_path = path.with_suffix(path.suffix + ".tmp")

    try:
        with temporary_path.open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            writer = csv.DictWriter(
                handle,
                fieldnames=fieldnames,
                delimiter="\t",
                extrasaction="raise",
            )
            writer.writeheader()
            writer.writerows(rows)

        temporary_path.replace(path)

    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def write_json(path, data):
    """Write formatted JSON through a temporary file."""

    temporary_path = path.with_suffix(path.suffix + ".tmp")

    try:
        temporary_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary_path.replace(path)

    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def save_evaluation_outputs(results, validation_summary, output_dir):
    """Persist per-query metrics, macro averages and experiment metadata."""

    metric_names = (
        "precision_at_10",
        "pooled_recall_at_10",
        "f1_at_10",
        "ndcg_at_10",
        "pooled_ap_at_10",
    )

    per_query_fields = [
        "query_id",
        "query",
        "system",
        *metric_names,
        "relevant_in_top10",
        "relevant_in_pool",
    ]

    per_query_rows = []

    for query_id, query, _ in FORMAL_QUERIES:
        for system in SYSTEMS:
            metrics = results[query_id][system]

            per_query_rows.append({
                "query_id": query_id,
                "query": query,
                "system": system,
                **{
                    metric: metrics[metric]
                    for metric in metric_names
                },
                "relevant_in_top10": metrics["relevant_in_top10"],
                "relevant_in_pool": metrics["relevant_in_pool"],
            })

    macro_averages = calculate_macro_averages(results)

    macro_fields = ["system", *metric_names]
    macro_rows = [
        {
            "system": system,
            **macro_averages[system],
        }
        for system in SYSTEMS
    ]

    manifest = json.loads(POOL_MANIFEST.read_text(encoding="utf-8"))

    # Use the manifest's filenames rather than assuming assessment names.
    assessment_files = [
        ASSESSMENT_DIR / item["assessment_file"]
        for item in manifest["queries"]
    ]

    lucene_files = sorted(LUCENE_DIR.glob("*.json"))

    input_paths = [
        RANKINGS_PATH,
        GOOGLE_RESULTS,
        POOL_MANIFEST,
        *lucene_files,
        *assessment_files,
    ]

    for input_path in input_paths:
        if not input_path.is_file():
            raise FileNotFoundError(input_path)

    input_checksums = {
        str(input_path): sha256_file(input_path)
        for input_path in input_paths
    }

    source_dataset = manifest["source_dataset"]

    summary = {
        "schema_version": 1,
        "description": (
            "Evaluation of TF-IDF, Lucene BM25 and Google rankings "
            "against manually assessed pooled relevance judgments."
        ),
        "configuration": {
            "top_k": TOP_K,
            "tfidf_configuration": TFIDF_CONFIGURATION,
            "systems": list(SYSTEMS),
            "queries": [
                {
                    "query_id": query_id,
                    "query": query,
                }
                for query_id, query, _ in FORMAL_QUERIES
            ],
        },
        "source_dataset": {
            "filename": source_dataset["filename"],
            "document_count": source_dataset["document_count"],
            "sha256": source_dataset["sha256"],
            "identity_source": str(POOL_MANIFEST),
            "note": (
                "Dataset identity is inherited from the assessment-pool "
                "manifest. The evaluator does not independently reload "
                "or verify the original dataset."
            ),
        },
        "input_files": input_checksums,
        "validation": validation_summary,
        "metric_definitions": {
            "precision_at_10": (
                "Relevant results among the first 10 divided by 10. "
                "Grades 1 and 2 count as relevant."
            ),
            "pooled_recall_at_10": (
                "Unique relevant results retrieved in the first 10 "
                "divided by all relevant candidates in that query's "
                "assessment pool."
            ),
            "f1_at_10": (
                "Harmonic mean of Precision@10 and pooled Recall@10."
            ),
            "ndcg_at_10": (
                "Normalized discounted cumulative gain using "
                "graded relevance gains of 2^grade - 1."
            ),
            "pooled_ap_at_10": (
                "Average precision over the first 10 ranks, divided "
                "by the number of relevant candidates in the "
                "assessment pool."
            ),
            "macro_averaging": (
                "Arithmetic mean across the nine queries, with each "
                "query contributing equally."
            ),
        },
        "metrics_by_query": {
            query_id: results[query_id]
            for query_id, _, _ in FORMAL_QUERIES
        },
        "macro_averages": macro_averages,
    }

    output_dir.mkdir(parents=True, exist_ok=True)

    write_tsv(
        output_dir / "metrics_by_query.tsv",
        per_query_fields,
        per_query_rows,
    )
    write_tsv(
        output_dir / "macro_averages.tsv",
        macro_fields,
        macro_rows,
    )
    write_json(
        output_dir / "evaluation_summary.json",
        summary,
    )

    print("\n========== PERSISTED OUTPUTS ==========")
    for filename in (
        "metrics_by_query.tsv",
        "macro_averages.tsv",
        "evaluation_summary.json",
    ):
        output_path = output_dir / filename
        print(f"{output_path} ({output_path.stat().st_size:,} bytes)")



def main():
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate TF-IDF, Lucene BM25 and Google rankings "
            "against pooled relevance judgments."
        )
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help=f"Directory for evaluation outputs (default: {OUTPUT_DIR}).",
    )
    args = parser.parse_args()

    print("=== COMBINED RETRIEVAL EVALUATION: INPUT VALIDATION ===")

    for path in (
        RANKINGS_PATH,
        LUCENE_DIR,
        GOOGLE_RESULTS,
        ASSESSMENT_DIR,
        POOL_MANIFEST,
    ):
        if not path.exists():
            raise FileNotFoundError(path)

    judgments, judgment_titles = load_judgments()

    tfidf = load_tfidf()
    lucene = load_lucene()
    google = load_google()

    validate_rankings(tfidf, judgments, judgment_titles, "tfidf")
    validate_rankings(lucene, judgments, judgment_titles, "lucene_bgg_only")

    print("\n========== QUERY VALIDATION ==========")

    total_candidates = 0
    total_relevant = 0
    total_google_duplicates = 0
    total_google_unmapped = 0

    for query_id, query, _ in FORMAL_QUERIES:
        query_judgments = judgments[query_id]
        grade_counts = Counter(query_judgments.values())

        total_candidates += len(query_judgments)
        total_relevant += sum(grade > 0 for grade in query_judgments.values())

        duplicates = sum(item["duplicate"] for item in google[query_id])
        unmapped = sum(item["app_id"] is None for item in google[query_id])

        total_google_duplicates += duplicates
        total_google_unmapped += unmapped

        print(
            f"{query_id}: {query} | "
            f"{len(query_judgments)} judged candidates | "
            f"grades {dict(sorted(grade_counts.items()))}"
        )

        print(
            f"  TF-IDF: {len(tfidf[query_id])} | "
            f"Lucene: {len(lucene[query_id])} | "
            f"Google: {len(google[query_id])} | "
            f"Google duplicates: {duplicates} | "
            f"Google unmapped: {unmapped}"
        )

    print("\n========== VALIDATION SUMMARY ==========")
    print("Queries:", len(FORMAL_QUERIES))
    print("Systems:", len(SYSTEMS))
    print("Judged candidates:", total_candidates)
    print("Relevant candidates:", total_relevant)
    print("TF-IDF results:", sum(map(len, tfidf.values())))
    print("Lucene results:", sum(map(len, lucene.values())))
    print("Google result positions:", sum(map(len, google.values())))
    print("Google duplicate positions:", total_google_duplicates)
    print("Google unmapped positions:", total_google_unmapped)
    print("\nPASS: All input and ranking checks completed.")

    rankings = {
        "tfidf": tfidf,
        "lucene_bgg_only": lucene,
        "google": google,
    }

    metrics = evaluate_all_systems(rankings, judgments)
    print_metric_results(metrics)

    validation_summary = {
        "query_count": len(FORMAL_QUERIES),
        "system_count": len(SYSTEMS),
        "judged_candidates": total_candidates,
        "relevant_candidates": total_relevant,
        "tfidf_result_positions": sum(map(len, tfidf.values())),
        "lucene_result_positions": sum(map(len, lucene.values())),
        "google_result_positions": sum(map(len, google.values())),
        "google_duplicate_positions": total_google_duplicates,
        "google_unmapped_positions": total_google_unmapped,
    }

    save_evaluation_outputs(
        metrics,
        validation_summary,
        args.output_dir,
    )


if __name__ == "__main__":
    main()
