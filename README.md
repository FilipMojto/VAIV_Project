# VINF Project — BoardGameGeek Search Engine

This repository contains the final project developed for the VINF (Vyhľadávanie informácií) course at the Faculty of Informatics and Information Technologies (FIIT STU).

The project implements and evaluates an information-retrieval system for board-game information. It combines data collected from BoardGameGeek (BGG) with information extracted from Wikipedia and compares multiple retrieval approaches, including a custom Python implementation, Apache Lucene, and a Google site-restricted search baseline.

## Project components

- **BGG data collection:** Crawling and extraction of board-game metadata into a structured dataset.
- **Custom Python retrieval:** An inverted index with configurable term-frequency and inverse-document-frequency weighting and document normalization.
- **Wikipedia enrichment:** Distributed processing of a Wikipedia XML dump using Apache Spark. Relevant board-game articles are extracted, matched against BGG records, and integrated into a combined retrieval corpus.
- **Lucene retrieval:** A PyLucene-based inverted index supporting Boolean, phrase, range and fuzzy queries, with Lucene ranking capabilities including BM25.
- **Evaluation:** Comparison of retrieval systems using a shared query set and relevance assessments. The evaluation includes a Google site-restricted search baseline targeting BoardGameGeek.

## Final evaluation

The final combined evaluation covers nine queries and compares:

1. Custom Python TF-IDF retrieval.
2. Lucene retrieval using the BGG-only index.
3. Google site-restricted search using `site:boardgamegeek.com/boardgame`.

The evaluation uses Precision@10, pooled Recall@10, F1@10, nDCG@10 and pooled Average Precision@10.

Lucene achieved the strongest macro-averaged results across the evaluated ranking metrics, followed by the custom TF-IDF implementation and the Google baseline. These findings apply to the specific query set, relevance assessments and site-restricted Google configuration used in this experiment.

A separate search-speed benchmark measures the execution time of the custom TF-IDF and Lucene implementations.

Detailed results, methodology and experimental configuration are documented in `data/comparison_results/` and the project documentation.

## Repository layout

- `src/` — Main application and implementation code, including crawling, indexing, retrieval and Wikipedia processing.
- `experiments/` — Retrieval experiments, evaluation scripts and benchmarking.
- `testing/` — Automated tests and test fixtures.
- `data/` — Datasets, relevance assessments, evaluation results and selected generated outputs. Large raw datasets and generated indexes are excluded from Git.
- `docs/` — Project architecture, consultation protocols, requirements, evaluation methodology and reproduction instructions.
- `legacy/` — Earlier project implementations retained for reference.

## Environment and reproducibility

The verified development environment used for the project includes:

- Ubuntu under WSL 2
- Python 3.11.18
- OpenJDK 17
- Apache Spark / PySpark 4.3.0
- PyLucene 9.12.0
- JCC 3.14
- Apache Ant 1.10.15

See [`docs/reproduction.md`](docs/reproduction.md) for environment setup, PyLucene build notes, smoke tests and data requirements.

The project uses `requirements.txt` for Python dependencies. PyLucene additionally requires a compatible Java/JCC toolchain and native extension build; a standard `pip install -r requirements.txt` alone is not sufficient to reproduce the complete environment.

## Additional documentation

- [`docs/PROJECT_ARCHITECTURE.md`](docs/PROJECT_ARCHITECTURE.md) — System architecture.
- [`docs/project_status_and_roadmap.md`](docs/project_status_and_roadmap.md) — Project progress and milestones.
- [`docs/relevance_assessment_protocol.md`](docs/relevance_assessment_protocol.md) — Relevance assessment methodology.
- [`docs/reproducibility_audit.md`](docs/reproducibility_audit.md) — Reproducibility review.
- [`docs/studymaterial/lecture_06_retrieval_weighting.md`](docs/studymaterial/lecture_06_retrieval_weighting.md) — Retrieval weighting concepts.
- [`docs/consultation_5/final_protocol.md`](docs/consultation_5/final_protocol.md) — Final consultation protocol and evaluation context.
