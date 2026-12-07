
"""Benchmark individual TF-IDF and Lucene searches using existing indexes."""

import csv
import json
import statistics
from pathlib import Path
from time import perf_counter

import lucene

from experiments.retrieval.config import (
    ExperimentConfig,
    IDFMethod,
    NormalizationMethod,
    TFMethod,
)
from experiments.retrieval.ranking import rank_candidates
from src.indexing.database import SQLiteIndex
from src.indexing.query import process_query
from src.indexing.retrieval import retrieve_candidates
from src.lucene.search import LuceneSearcher


QUERY_FILE = Path(
    "data/comparison_results/combined_evaluation/metrics_by_query.tsv"
)
SQLITE_PATH = Path("data/indexes/bgg_games.sqlite3")
LUCENE_PATH = Path("data/indexes/lucene_updated/lucene_bgg")
OUTPUT_PATH = Path(
    "data/comparison_results/search_speed_benchmark/results.json"
)

TOP_K = 10
WARMUP_ROUNDS = 1
MEASUREMENT_ROUNDS = 3

TFIDF_CONFIG = ExperimentConfig(
    tf_method=TFMethod.LOG_AVERAGE,
    idf_method=IDFMethod.SMOOTHED,
    normalization=NormalizationMethod.EUCLIDEAN,
)


def load_queries():
    queries = {}

    with QUERY_FILE.open(
        "r", encoding="utf-8-sig", newline=""
    ) as file:
        reader = csv.DictReader(file, delimiter="\t")

        for row in reader:
            query_id = row["query_id"].strip()
            query = row["query"].strip()

            if query_id and query:
                queries[query_id] = query

    return [
        {"query_id": query_id, "query": query}
        for query_id, query in sorted(queries.items())
    ]


def search_tfidf(index, query):
    query_terms = process_query(query)

    if not query_terms:
        return []

    candidates = retrieve_candidates(index, query_terms)

    results = rank_candidates(
        index,
        candidates,
        query_terms,
        TFIDF_CONFIG,
    )

    return results[:TOP_K]


def search_lucene(searcher, query):
    response = searcher.search_text(
        query,
        field="bgg_all_text",
        operator="OR",
        limit=TOP_K,
    )
    return response["results"]


def summarize(values):
    return {
        "count": len(values),
        "mean_seconds": statistics.mean(values),
        "median_seconds": statistics.median(values),
        "min_seconds": min(values),
        "max_seconds": max(values),
    }


def main():
    queries = load_queries()

    if len(queries) != 9:
        raise ValueError(f"Expected 9 queries, found {len(queries)}.")

    print(f"Queries: {len(queries)}")
    print(f"TF-IDF configuration: {TFIDF_CONFIG.name}")
    print(f"Warm-up rounds: {WARMUP_ROUNDS}")
    print(f"Measurement rounds: {MEASUREMENT_ROUNDS}")

    # JVM startup is deliberately excluded from search timings.
    if lucene.getVMEnv() is None:
        lucene.initVM()

    sqlite_index = SQLiteIndex(SQLITE_PATH)
    lucene_searcher = None

    try:
        lucene_searcher = LuceneSearcher(LUCENE_PATH)

        measurements = {
            "tfidf": {q["query_id"]: [] for q in queries},
            "lucene": {q["query_id"]: [] for q in queries},
        }

        # Warm-up searches are not included in the results.
        print("\nWarm-up...")
        for item in queries:
            search_tfidf(sqlite_index, item["query"])
            search_lucene(lucene_searcher, item["query"])

        # Alternate system order to reduce order-related bias.
        print("Measuring searches...")
        for round_index in range(MEASUREMENT_ROUNDS):
            for query_index, item in enumerate(queries):
                query_id = item["query_id"]
                query = item["query"]

                if (round_index + query_index) % 2 == 0:
                    systems = ("tfidf", "lucene")
                else:
                    systems = ("lucene", "tfidf")

                for system in systems:
                    start = perf_counter()

                    if system == "tfidf":
                        search_tfidf(sqlite_index, query)
                    else:
                        search_lucene(lucene_searcher, query)

                    measurements[system][query_id].append(
                        perf_counter() - start
                    )

        overall = {}
        per_query = {}

        for system, query_measurements in measurements.items():
            all_values = [
                value
                for values in query_measurements.values()
                for value in values
            ]

            overall[system] = summarize(all_values)
            per_query[system] = {
                query_id: summarize(values)
                for query_id, values in query_measurements.items()
            }

        result = {
            "configuration": {
                "query_count": len(queries),
                "top_k": TOP_K,
                "warmup_rounds": WARMUP_ROUNDS,
                "measurement_rounds": MEASUREMENT_ROUNDS,
                "tfidf_configuration": TFIDF_CONFIG.name,
                "lucene_similarity": "BM25(k1=1.2, b=0.75)",
                "sqlite_index": str(SQLITE_PATH),
                "lucene_index": str(LUCENE_PATH),
                "index_opening_included": False,
                "jvm_startup_included": False,
            },
            "overall": overall,
            "per_query": per_query,
            "queries": queries,
            "raw_measurements": measurements,
        }

        OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_PATH.write_text(
            json.dumps(result, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        print("\n=== SEARCH SPEED RESULTS ===")
        print(
            f"{'System':<12}"
            f"{'Mean (s)':>12}"
            f"{'Median (s)':>12}"
            f"{'Min (s)':>12}"
            f"{'Max (s)':>12}"
        )

        for system, values in overall.items():
            print(
                f"{system:<12}"
                f"{values['mean_seconds']:>12.6f}"
                f"{values['median_seconds']:>12.6f}"
                f"{values['min_seconds']:>12.6f}"
                f"{values['max_seconds']:>12.6f}"
            )

        print(f"\nResults saved to: {OUTPUT_PATH}")

    finally:
        if lucene_searcher is not None:
            lucene_searcher.close()

        sqlite_index.close()


if __name__ == "__main__":
    main()
