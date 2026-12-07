
"""Build a normalized retrieval corpus from the combined BGG/Wikipedia dataset."""

import argparse
import uuid
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


DEFAULT_SOURCE = Path(
    "data/wiki_extracted/bgg_wikipedia_full_outer"
)

DEFAULT_OUTPUT = Path(
    "data/wiki_extracted/retrieval_corpus"
)

BGG_TEXT_FIELDS = (
    "game_title",
    "alternate_names",
    "short_description",
    "description",
    "game_type",
    "game_category",
    "game_mechanic",
    "game_family",
    "designer",
    "publisher",
    "awards_honors",
)

WIKI_TEXT_FIELDS = (
    "wiki_title",
    "wiki_short_description",
    "wiki_designer",
    "wiki_publisher",
    "wiki_number_of_players",
    "wiki_playing_time",
    "wiki_publication_history",
    "wiki_setup_time",
    "wiki_chance",
)

REQUIRED_FIELDS = (
    "app_id",
    "game_title",
    "wiki_page_id",
    "wiki_title",
    "record_source",
    *BGG_TEXT_FIELDS,
    *WIKI_TEXT_FIELDS,
)


def build_retrieval_corpus(dataframe):
    """Convert combined records into a generic retrieval schema."""

    missing = sorted(set(REQUIRED_FIELDS) - set(dataframe.columns))

    if missing:
        raise ValueError(
            f"Combined dataset is missing fields: {missing}"
        )

    app_id = F.col("app_id").cast("string")
    wiki_page_id = F.col("wiki_page_id").cast("string")

    title = F.coalesce(
        F.col("game_title"),
        F.col("wiki_title"),
    )

    document_id = F.when(
        app_id.isNotNull(),
        F.concat(F.lit("bgg:"), app_id),
    ).otherwise(
        F.concat(F.lit("wiki:"), wiki_page_id)
    )

    searchable_fields = [
        F.coalesce(
            F.col(field).cast("string"),
            F.lit(""),
        )
        for field in (*BGG_TEXT_FIELDS, *WIKI_TEXT_FIELDS)
    ]

    searchable_text = F.trim(
        F.concat_ws(" ", *searchable_fields)
    )

    return dataframe.select(
        document_id.alias("document_id"),
        title.cast("string").alias("title"),
        F.col("record_source").alias("source"),
        app_id.alias("app_id"),
        wiki_page_id.alias("wiki_page_id"),
        F.coalesce(
            F.col("designer"),
            F.col("wiki_designer"),
        ).cast("string").alias("designer"),
        F.coalesce(
            F.col("publisher"),
            F.col("wiki_publisher"),
        ).cast("string").alias("publisher"),
        searchable_text.alias("searchable_text"),
    )


def validate_corpus(dataframe):
    """Validate identifiers, titles, sources and uniqueness."""

    invalid = dataframe.filter(
        F.col("document_id").isNull()
        | (F.trim(F.col("document_id")) == "")
        | F.col("title").isNull()
        | (F.trim(F.col("title")) == "")
        | F.col("source").isNull()
        | F.col("searchable_text").isNull()
        | (F.trim(F.col("searchable_text")) == "")
    ).limit(1).count()

    if invalid:
        raise ValueError(
            "Retrieval corpus contains records with missing "
            "identifiers, titles, sources or searchable text."
        )

    invalid_source = dataframe.filter(
        ~F.col("source").isin(
            "both",
            "bgg_only",
            "wikipedia_only",
        )
    ).limit(1).count()

    if invalid_source:
        raise ValueError("Unexpected record_source value.")

    duplicate = (
        dataframe.groupBy("document_id")
        .count()
        .filter(F.col("count") > 1)
        .limit(1)
        .count()
    )

    if duplicate:
        raise ValueError(
            "Duplicate document_id values found."
        )

    invalid_wikipedia = dataframe.filter(
        (F.col("source") == "wikipedia_only")
        & (
            F.col("app_id").isNotNull()
            | F.col("wiki_page_id").isNull()
        )
    ).limit(1).count()

    if invalid_wikipedia:
        raise ValueError(
            "Invalid Wikipedia-only record identifiers."
        )


def main():
    parser = argparse.ArgumentParser(
        description="Build the normalized retrieval corpus."
    )

    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)

    args = parser.parse_args()

    if not args.source.is_dir():
        raise FileNotFoundError(
            f"Combined dataset does not exist: {args.source}"
        )

    if args.output.exists():
        raise FileExistsError(
            f"Output already exists; refusing to overwrite: "
            f"{args.output}"
        )

    temporary_output = args.output.parent / (
        f".{args.output.name}.tmp-{uuid.uuid4().hex}"
    )

    spark = (
        SparkSession.builder
        .appName("BuildNormalizedRetrievalCorpus")
        .master("local[*]")
        .getOrCreate()
    )

    try:
        print(f"Source: {args.source}")

        source = spark.read.parquet(str(args.source))
        corpus = build_retrieval_corpus(source)

        validate_corpus(corpus)

        corpus.write.mode("errorifexists").parquet(
            str(temporary_output)
        )

        # Validate the persisted output before publishing it.
        persisted = spark.read.parquet(str(temporary_output))
        validate_corpus(persisted)

        total = persisted.count()

        print("\n========== RETRIEVAL CORPUS ==========")
        print(f"Total documents: {total:,}")

        persisted.groupBy("source").count().orderBy(
            "source"
        ).show(truncate=False)

        print("\n========== SAMPLE RECORDS ==========")
        persisted.select(
            "document_id",
            "title",
            "source",
            "app_id",
            "wiki_page_id",
        ).show(10, truncate=False)

        temporary_output.rename(args.output)

        print(f"\nPublished: {args.output}")

    except Exception:
        import shutil
        shutil.rmtree(temporary_output, ignore_errors=True)
        raise

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
