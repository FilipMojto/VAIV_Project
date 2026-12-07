#!/usr/bin/env python3
"""Extract independent Wikipedia board-game candidates and append Wiki-only rows.

This is deliberately separate from the existing BGG matching/ranking pipeline.
It identifies likely board-game articles using an Infobox game plus a
board-game-related category, excludes every page already associated with BGG,
and appends the remaining articles to the existing BGG-enriched dataset.
"""

import argparse
from pathlib import Path
import re

from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import (
    IntegerType,
    StringType,
    StructField,
    StructType,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_WIKI_PATH = (
    PROJECT_ROOT / "data/wiki/enwiki-latest-pages-articles.xml.bz2"
)
DEFAULT_BGG_ENRICHED_PATH = (
    PROJECT_ROOT / "data/wiki_extracted/bgg_wikipedia_enriched_v3"
)
DEFAULT_MATCHES_PATH = (
    PROJECT_ROOT / "data/wiki_extracted/bgg_wikipedia_matches_expanded"
)
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "data/wiki_extracted"

GAME_FIELDS = (
    "short_description",
    "infobox_type",
    "designer",
    "publisher",
    "release_date",
    "number_of_players",
    "playing_time",
    "publication_history",
    "setup_time",
    "chance",
    "official_website",
)

BOARD_GAME_CATEGORY_TERMS = (
    "board game",
    "tabletop game",
    "card game",
    "dice game",
    "wargame",
    "strategy game",
    "party game",
)

WIKIPEDIA_SCHEMA = StructType([
    StructField("wiki_page_id", StringType(), nullable=False),
    StructField("wiki_title", StringType(), nullable=False),
    StructField("wiki_namespace", IntegerType(), nullable=False),
    StructField("wiki_categories", StringType(), nullable=True),
    *[
        StructField(name, StringType(), nullable=True)
        for name in GAME_FIELDS
    ],
])

# Existing BGG-enriched column -> independently extracted Wikipedia column.
WIKI_COLUMN_MAPPING = {
    "wiki_page_id": "wiki_page_id",
    "wiki_title": "wiki_title",
    "wiki_short_description": "short_description",
    "wiki_infobox_type": "infobox_type",
    "wiki_designer": "designer",
    "wiki_publisher": "publisher",
    "wiki_release_date": "release_date",
    "wiki_number_of_players": "number_of_players",
    "wiki_playing_time": "playing_time",
    "wiki_publication_history": "publication_history",
    "wiki_setup_time": "setup_time",
    "wiki_chance": "chance",
    "wiki_official_website": "official_website",
}


def parse_args():
    parser = argparse.ArgumentParser(
        description=(
            "Extract likely Wikipedia board-game articles and integrate "
            "articles that are not associated with any BGG game."
        )
    )
    parser.add_argument("--wiki", type=Path, default=DEFAULT_WIKI_PATH)
    parser.add_argument(
        "--bgg-enriched",
        type=Path,
        default=DEFAULT_BGG_ENRICHED_PATH,
    )
    parser.add_argument(
        "--matches",
        type=Path,
        default=DEFAULT_MATCHES_PATH,
        help="Expanded BGG-Wikipedia candidate associations.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
    )
    parser.add_argument("--master", default="local[4]")
    parser.add_argument(
        "--split-max-size",
        type=int,
        default=32 * 1024 * 1024,
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace the three output datasets if they already exist.",
    )
    return parser.parse_args()


def write_parquet(dataframe, path: Path, overwrite: bool):
    if path.exists() and not overwrite:
        raise FileExistsError(
            f"Output already exists: {path}. Use --overwrite to replace it."
        )
    mode = "overwrite" if overwrite else "error"
    dataframe.write.mode(mode).parquet(str(path))
    print(f"Written: {path}")


def extract_wikipedia_candidates(spark, wiki_path: Path, output_path: Path,
                                 split_max_size: int, overwrite: bool):
    """Scan the dump, parsing only pages with a game infobox and relevant category."""

    if output_path.exists() and not overwrite:
        raise FileExistsError(
            f"Output already exists: {output_path}. "
            "Use --overwrite to replace it."
        )

    helper_path = PROJECT_ROOT / "src" / "wiki_extraction.py"
    spark.sparkContext.addPyFile(str(helper_path))

    hadoop_conf = {
        "xmlinput.start": "<page>",
        "xmlinput.end": "</page>",
        "xmlinput.encoding": "UTF-8",
        "mapreduce.input.fileinputformat.split.maxsize": str(split_max_size),
    }

    pages = spark.sparkContext.newAPIHadoopFile(
        str(wiki_path.resolve()),
        "org.apache.spark.sql.execution.datasources.xml.XmlInputFormat",
        "org.apache.hadoop.io.LongWritable",
        "org.apache.hadoop.io.Text",
        conf=hadoop_conf,
    )

    print(f"Wikipedia input partitions: {pages.getNumPartitions():,}")

    def process_partition(partition):
        import re
        from wiki_extraction import (
            extract_wikipedia_game_fields,
            parse_wikipedia_page,
        )

        namespace_pattern = re.compile(r"<ns>\s*0\s*</ns>")
        infobox_pattern = re.compile(
            r"\{\{\s*Infobox\s+game\b",
            flags=re.IGNORECASE,
        )
        category_hint_pattern = re.compile(
            r"\[\[\s*Category\s*:[^\]]*(?:"
            r"board games?|tabletop games?|card games?|dice games?|"
            r"wargames?|strategy games?|party games?)",
            flags=re.IGNORECASE,
        )
        category_pattern = re.compile(
            r"\[\[\s*Category\s*:\s*([^\]|]+)",
            flags=re.IGNORECASE,
        )
        redirect_pattern = re.compile(r"<redirect\b", flags=re.IGNORECASE)

        for _, page_xml in partition:
            if isinstance(page_xml, bytes):
                page_xml = page_xml.decode("utf-8", errors="replace")
            else:
                page_xml = str(page_xml)

            if redirect_pattern.search(page_xml):
                continue

            # Cheap checks before XML parsing and metadata extraction.
            if namespace_pattern.search(page_xml) is None:
                continue
            if infobox_pattern.search(page_xml) is None:
                continue
            if category_hint_pattern.search(page_xml) is None:
                continue

            page = parse_wikipedia_page(page_xml)
            if page is None or page["wiki_namespace"] != 0:
                continue

            wiki_text = page.get("wiki_text") or ""
            fields = extract_wikipedia_game_fields(wiki_text)

            # Keep the exact infobox type supported by the existing extractor.
            if (fields.get("infobox_type") or "").strip().casefold() != "game":
                continue

            categories = [
                category.strip().replace("_", " ")
                for category in category_pattern.findall(wiki_text)
            ]
            category_text = " | ".join(categories).casefold()

            if not any(term in category_text for term in (
                "board game",
                "tabletop game",
                "card game",
                "dice game",
                "wargame",
                "strategy game",
                "party game",
            )):
                continue

            yield (
                page["wiki_page_id"],
                page["wiki_title"],
                page["wiki_namespace"],
                " | ".join(categories) or None,
                *[fields.get(name) for name in GAME_FIELDS],
            )

    records = pages.mapPartitions(process_partition)
    candidates_df = spark.createDataFrame(records, schema=WIKIPEDIA_SCHEMA)

    write_parquet(candidates_df, output_path, overwrite)
    return spark.read.parquet(str(output_path))


def build_associated_page_ids(matches_df, bgg_enriched_df):
    """Collect all original candidate and selected/redirect-target page IDs."""

    if "wiki_page_id" not in matches_df.columns:
        raise ValueError(
            "Expanded matches dataset has no wiki_page_id column."
        )

    page_ids = matches_df.select(
        F.col("wiki_page_id").cast(StringType()).alias("wiki_page_id")
    )

    # Include both candidate IDs and selected/evidence IDs from final enrichment.
    for column in ("wiki_matched_page_id", "wiki_page_id"):
        if column in bgg_enriched_df.columns:
            page_ids = page_ids.unionByName(
                bgg_enriched_df.select(
                    F.col(column).cast(StringType()).alias("wiki_page_id")
                )
            )

    return (
        page_ids
        .filter(F.col("wiki_page_id").isNotNull())
        .dropDuplicates(["wiki_page_id"])
    )


def build_combined_dataset(bgg_enriched_df, wiki_only_df):
    """Align Wiki-only rows to the BGG schema and append them."""

    if "record_source" in bgg_enriched_df.columns:
        raise ValueError(
            "The BGG-enriched input already has a record_source column."
        )

    bgg_df = (
        bgg_enriched_df
        .withColumn(
            "record_source",
            F.when(
                F.col("wiki_page_id").isNotNull()
                | F.col("wiki_matched_page_id").isNotNull(),
                F.lit("both"),
            ).otherwise(F.lit("bgg_only")),
        )
        .withColumn("wiki_namespace", F.lit(None).cast(IntegerType()))
        .withColumn("wiki_categories", F.lit(None).cast(StringType()))
    )

    wiki_rows = []
    for field in bgg_enriched_df.schema.fields:
        source_column = WIKI_COLUMN_MAPPING.get(field.name)
        if source_column and source_column in wiki_only_df.columns:
            expression = F.col(source_column).cast(field.dataType)
        else:
            expression = F.lit(None).cast(field.dataType)
        wiki_rows.append(expression.alias(field.name))

    wiki_rows.extend([
        F.col("wiki_namespace").cast(IntegerType()).alias("wiki_namespace"),
        F.col("wiki_categories").cast(StringType()).alias("wiki_categories"),
        F.lit("wikipedia_only").alias("record_source"),
    ])

    wiki_aligned_df = wiki_only_df.select(*wiki_rows)
    return bgg_df.unionByName(wiki_aligned_df)


def main():
    args = parse_args()

    wiki_path = args.wiki.resolve()
    bgg_path = args.bgg_enriched.resolve()
    matches_path = args.matches.resolve()
    output_dir = args.output_dir.resolve()

    for path in (wiki_path, bgg_path, matches_path):
        if not path.exists():
            raise FileNotFoundError(path)

    output_dir.mkdir(parents=True, exist_ok=True)

    candidates_path = output_dir / "wikipedia_boardgames"
    wiki_only_path = output_dir / "wikipedia_only"
    combined_path = output_dir / "bgg_wikipedia_full_outer"

    if not args.overwrite:
        existing = [
            path for path in (candidates_path, wiki_only_path, combined_path)
            if path.exists()
        ]
        if existing:
            raise FileExistsError(
                "These outputs already exist; use --overwrite to replace: "
                + ", ".join(str(path) for path in existing)
            )

    spark = (
        SparkSession.builder
        .appName("Wikipedia-Only-Board-Game-Extraction")
        .master(args.master)
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    try:
        bgg_enriched_df = spark.read.parquet(str(bgg_path))
        matches_df = spark.read.parquet(str(matches_path))

        print(f"Existing BGG-enriched records: {bgg_enriched_df.count():,}")

        # Stage 1: independent Wikipedia article discovery.
        candidates_df = extract_wikipedia_candidates(
            spark=spark,
            wiki_path=wiki_path,
            output_path=candidates_path,
            split_max_size=args.split_max_size,
            overwrite=args.overwrite,
        )
        print(f"Independent Wikipedia candidates: {candidates_df.count():,}")

        # Stage 2: remove every page already associated with a BGG candidate.
        associated_ids_df = build_associated_page_ids(
            matches_df,
            bgg_enriched_df,
        )
        wiki_only_df = candidates_df.join(
            associated_ids_df,
            on="wiki_page_id",
            how="left_anti",
        )

        write_parquet(wiki_only_df, wiki_only_path, args.overwrite)
        wiki_only_df = spark.read.parquet(str(wiki_only_path))
        print(f"Wikipedia-only records: {wiki_only_df.count():,}")

        # Stage 3: append disjoint Wikipedia-only rows to all BGG rows.
        combined_df = build_combined_dataset(
            bgg_enriched_df,
            wiki_only_df,
        )
        write_parquet(combined_df, combined_path, args.overwrite)

        print("\n========== FINAL INTEGRATION ==========")
        combined_df.groupBy("record_source").count().orderBy(
            "record_source"
        ).show(truncate=False)
        print(f"Combined records: {combined_df.count():,}")
        print(f"Combined dataset: {combined_path}")

    finally:
        spark.stop()


if __name__ == "__main__":
    main()
