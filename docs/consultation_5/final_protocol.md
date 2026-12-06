# Consultation 5 – Relevance-Based Retrieval Evaluation

## 1. Objective

The objective of Consultation 5 was to evaluate the retrieval quality of the developed BGG search systems and compare their results with Google Search, restricted to the crawled BoardGameGeek (BGG) domain.

The previous consultation compared TF-IDF and Lucene BM25 primarily through ranking similarity and overlap. However, ranking similarity alone cannot establish whether retrieved games actually satisfy a user's information need. A relevance-based evaluation was therefore introduced using manually assigned relevance judgments.

The evaluation covers three retrieval systems:

1. **TF-IDF** – the previously developed retrieval system, using one selected configuration.
2. **Lucene BM25** – the PyLucene implementation using the BGG-only index.
3. **Google** – manually collected search results restricted to BGG board-game pages.

The main objectives were:

- Establish a query-specific reference set of relevant games.
- Compare the three systems using the same relevance judgments.
- Evaluate both the relevance and ordering of the top results.
- Present the results using standard information-retrieval metrics.
- Document the methodology and its limitations so that the evaluation can be reproduced.

## 2. Evaluation design

### 2.1 Formal queries and document collection

The evaluation uses the nine formal queries previously defined for the project.

| ID | Query |
|---|---|
| Q01 | cooperative disease |
| Q02 | medieval economic strategy |
| Q03 | space exploration |
| Q04 | deck building fantasy |
| Q05 | hidden role deduction |
| Q06 | civilization development |
| Q07 | train route building |
| Q08 | negotiation trading |
| Q09 | solo adventure campaign |

The local evaluation collection is the deduplicated BGG dataset:

`data/bgg_games/bgg_games_deduplicated_20261121_003935.tsv`

It contains **17,648 unique board-game records**.

For consistency, TF-IDF and Lucene BM25 are evaluated against this same collection. Google results are restricted to the corresponding BGG domain, and only candidates available in the local collection can enter the shared assessment pool.

### 2.2 Evaluated retrieval configurations

The following configurations were selected:

| System | Configuration |
|---|---|
| TF-IDF | `tf_log_average__idf_smoothed__norm_euclidean` |
| Lucene | BGG-only index using BM25 |
| Google | Manually collected BGG-domain search results |

Only one TF-IDF configuration was selected for the final relevance-based comparison. This avoids treating the many previously tested TF-IDF configurations as separate independent systems in the final evaluation.

Lucene uses the BGG-only index rather than the enriched index because the objective is to compare retrieval over the original BGG attributes. The selected Lucene rankings are loaded from `data/lucene_experiment_results/bgg_only/`.

For every query, the final comparison uses the **top 10 results from each system**.

## 3. Google baseline collection

### 3.1 Search methodology

Google results were collected manually to provide an external retrieval baseline.

The search was restricted to BGG board-game pages using the following expression pattern:

`site:boardgamegeek.com/boardgame <query>`

This restriction was important because unrestricted Google searches can return articles, reviews, discussions and other documents that are not comparable to the local collection of BGG game records.

The first 20 organic results were collected for each formal query. The original ranking positions, displayed titles and URLs were preserved in:

`docs/consultation_5/google_search_results.md`

The corresponding structured results used by the experiments are stored in:

`data/google/google_results.tsv`

The collection procedure excluded advertisements and retained the original Google positions. The numeric BGG game identifier was extracted from the result URL whenever possible. Results that did not identify a game in the expected URL format were retained with an empty `app_id`.

### 3.2 Use of Google results in the evaluation

Although 20 results were collected per query, the final assessment pool and evaluation use only the **first 10 Google positions**.

The original Google ranks are preserved. Results are not renumbered when a duplicate or unmapped result is encountered.

Google results can therefore contain:

- A BGG game already retrieved at an earlier Google position.
- A BGG game absent from the local evaluation collection.
- A result without a mappable BGG game identifier.
- A game that is also retrieved by TF-IDF or Lucene.

These cases are handled explicitly during pool construction and evaluation rather than silently removing results.

The original collection document also records the intended collection conditions. Some contextual fields, such as the collection date, browser, language and search region, remain unspecified in that document and are therefore not assumed in this report.

## 4. Construction of the pooled reference set

### 4.1 Pooling methodology

A manually assessed reference set was created using the pooling approach.

For each query, the top 10 results from all three systems were combined:

- 10 TF-IDF results.
- 10 Lucene BM25 results.
- 10 Google results.

This produces a maximum of 30 result appearances per query before deduplication.

The purpose of pooling is to collect candidates from different retrieval systems so that their relevance can be assessed using a shared reference set. The pooled candidates are not a combined search ranking. Each system retains its own original ranking for the subsequent comparison.

The implementation is located in:

`experiments/retrieval/build_combined_assessment_pool.py`

### 4.2 Deduplication and local collection validation

Candidates are deduplicated by their BGG `app_id` within each query.

If the same game is retrieved by multiple systems, it appears only once in the assessment file. Its appearances in the individual rankings are preserved separately in the provenance data.

Only games present in the local 17,648-document BGG collection are included in the assessable pool.

Google-only candidates that are not present in the local collection are excluded from the assessment TSV files. Google results without a mappable BGG identifier are handled in the same way.

These excluded results are not silently discarded: their original ranks, titles, URLs and exclusion reasons are retained in the provenance JSON files.

A candidate missing from the local collection is accepted for exclusion only if it originates exclusively from Google. A missing candidate retrieved by TF-IDF or Lucene causes the pool builder to report an error, since both systems are expected to search the local collection.

### 4.3 Pool construction results

The final pool contains:

| Property | Result |
|---|---:|
| Formal queries | 9 |
| Retrieval systems | 3 |
| Results per system and query | 10 |
| Maximum appearances per query | 30 |
| Unique assessed candidates | 159 |
| Previously completed judgments reused | 13 |
| New judgments required | 146 |
| Excluded Google candidates | 29 |

The number of unique candidates differs between queries because the systems retrieve overlapping games to different extents.

| Query | Unique candidates | Excluded Google candidates |
|---|---:|---:|
| Q01 | 15 | 4 |
| Q02 | 16 | 3 |
| Q03 | 20 | 3 |
| Q04 | 21 | 2 |
| Q05 | 16 | 5 |
| Q06 | 15 | 5 |
| Q07 | 19 | 4 |
| Q08 | 22 | 1 |
| Q09 | 15 | 2 |
| **Total** | **159** | **29** |

The pool builder also reuses compatible relevance judgments from the earlier completed TF-IDF and Lucene assessment files. Conflicting existing grades are treated as an error rather than silently selecting one value.

### 4.4 Assessment files and provenance

The generated assessment files are stored in:

`data/assessment/combined/`

The completed files are stored separately in:

`data/assessment/combined_completed/`

Each assessment record contains:

- `assessment_id`
- `app_id`
- `game_title`
- `release_year`
- `short_description`
- `description`
- `game_type`
- `game_category`
- `game_mechanic`
- `designer`
- `publisher`
- `relevance_grade`

The pool builder also generates one provenance JSON file per query under:

`data/assessment/combined/provenance/`

These files preserve the original retrieval system, result rank, score where applicable, Google title and URL, and information about reused judgments.

A manifest records the source dataset fingerprint, selected TF-IDF configuration, retrieval systems, pooling depth, random seed, candidate counts and excluded Google results.

The assessment files and provenance data are kept separate so that the assessor can evaluate game descriptions without relying on the original ranking positions or retrieval scores.

## 5. Manual relevance assessment

### 5.1 Relevance scale

Each candidate was assigned one of three relevance grades.

| Grade | Meaning | Interpretation |
|---:|---|---|
| 0 | Not relevant | Does not meaningfully satisfy the query |
| 1 | Partially relevant | Has a genuine but incomplete or weaker connection |
| 2 | Highly relevant | Strongly satisfies the central intent of the query |

Grade 1 is not intended for superficial keyword matches. A game must have a meaningful connection to the query to receive partial relevance.

### 5.2 Query-specific interpretation

The nine queries represent combinations of themes, mechanics and gameplay characteristics. They were interpreted as complete concepts rather than independent keywords.

For example:

- **Q01 – cooperative disease:** both cooperative gameplay and disease-related objectives must be meaningfully represented.
- **Q02 – medieval economic strategy:** the medieval setting and economic gameplay must both be relevant.
- **Q03 – space exploration:** exploration of space, planets, star systems or the wider universe must be central.
- **Q04 – deck building fantasy:** both the fantasy context and deck-building mechanic must be meaningful.
- **Q05 – hidden role deduction:** hidden identities or roles must be combined with meaningful deduction.
- **Q06 – civilization development:** developing or managing a civilization must be a central part of gameplay.
- **Q07 – train route building:** railway or transportation route construction must be meaningfully represented.
- **Q08 – negotiation trading:** negotiation, bargaining or player-to-player trading must be an important gameplay element.
- **Q09 – solo adventure campaign:** both solo support and campaign-style adventure progression must be represented.

This approach prevents a game from receiving a high grade merely because it matches one word in a multi-concept query.

### 5.3 Assessment procedure and review

The judgments were based primarily on the supplied BGG game descriptions, supported by categories and mechanics where appropriate.

The assessor considered:

1. The actual gameplay and theme described.
2. Explicitly listed mechanics and categories.
3. The short description and other available metadata.
4. The title only as supporting evidence.

The assessment files do not contain the original retrieval scores or ranking positions. The provenance data is maintained separately.

After the initial assessment, a second-pass rubric-based review was conducted across the nine queries. The purpose was to apply the multi-concept relevance criteria more consistently, reconsider borderline cases and reduce overly generous judgments.

The review resulted in revisions to several grades, including both downgrades and upgrades. The final completed assessment files are authoritative for the evaluation.

This second pass was a rubric-based reassessment of the judgments, not an independent blind inter-rater reliability study.

### 5.4 Final relevance distribution

The final assessment contains 159 judged candidates, of which 144 received a positive relevance grade.

| Query | Grade 0 | Grade 1 | Grade 2 | Total | Relevant |
|---|---:|---:|---:|---:|---:|
| Q01 | 5 | 4 | 6 | 15 | 10 |
| Q02 | 4 | 3 | 9 | 16 | 12 |
| Q03 | 2 | 6 | 12 | 20 | 18 |
| Q04 | 2 | 3 | 16 | 21 | 19 |
| Q05 | 0 | 2 | 14 | 16 | 16 |
| Q06 | 0 | 2 | 13 | 15 | 15 |
| Q07 | 2 | 3 | 14 | 19 | 17 |
| Q08 | 0 | 10 | 12 | 22 | 22 |
| Q09 | 0 | 2 | 13 | 15 | 15 |
| **Total** | **15** | **35** | **109** | **159** | **144** |

The relatively high proportion of relevant candidates is partly a consequence of pooling: candidates were retrieved by at least one of the evaluated systems before being assessed.

Three query pools (Q05, Q06 and Q08) contain no grade-0 candidates. This limits their ability to distinguish between systems using binary relevance measures, since all judged candidates in those pools are considered relevant.

## 6. Evaluation implementation and metrics

### 6.1 Evaluation script

The final evaluation is implemented in:

`experiments/retrieval/evaluate_combined_retrieval.py`

The script loads:

- The selected TF-IDF configuration from `data/comparison_results/tfidf_vs_lucene/rankings_long.tsv`.
- The BGG-only Lucene reports from `data/lucene_experiment_results/bgg_only/`.
- The original Google rankings from `data/google/google_results.tsv`.
- The completed relevance judgments from `data/assessment/combined_completed/`.

Before calculating metrics, the script validates the inputs and rankings.

The validation checks include:

- Presence of all required input files.
- Correct query identifiers and query text.
- Exactly ten original ranking positions per system and query.
- Unique BGG identifiers in TF-IDF and Lucene rankings.
- Valid finite retrieval scores.
- Matching relevance judgments and game titles for all TF-IDF and Lucene results.
- Valid relevance grades restricted to 0, 1 and 2.
- Correct handling of Google duplicates and unmapped results.

The final evaluation completed all validation checks successfully.

### 6.2 Precision@10

Precision@10 measures the proportion of the first ten retrieved results that are relevant.

Grades 1 and 2 count as relevant; grade 0 does not.

\[
P@10 = \frac{\text{Relevant results in top 10}}{10}
\]

A higher value means that a larger proportion of the first ten results satisfies the query.

### 6.3 Pooled Recall@10

Pooled Recall@10 measures the proportion of all relevant candidates in the combined assessment pool that were retrieved in the top ten.

\[
Pooled\ Recall@10 =
\frac{\text{Relevant results retrieved in top 10}}
{\text{All relevant candidates in the assessment pool}}
\]

This is an important distinction: the denominator contains only relevant games discovered through the pooling procedure and subsequently judged.

It is therefore **not collection-wide recall** and does not indicate how many relevant games exist in the entire 17,648-document BGG collection.

### 6.4 F1@10

F1@10 is the harmonic mean of Precision@10 and Pooled Recall@10.

\[
F1@10 =
2 \cdot
\frac{P@10 \cdot Pooled\ Recall@10}
{P@10 + Pooled\ Recall@10}
\]

It provides a combined measure of precision and pooled recall.

If both precision and recall are zero, F1 is defined as zero.

### 6.5 nDCG@10

Normalized Discounted Cumulative Gain evaluates the relevance and ordering of retrieved documents.

The implementation uses graded relevance gains:

\[
gain(rel) = 2^{rel} - 1
\]

| Grade | Gain |
|---:|---:|
| 0 | 0 |
| 1 | 1 |
| 2 | 3 |

The gain is discounted according to the result position:

\[
DCG@10 =
\sum_{i=1}^{10}
\frac{2^{rel_i}-1}{\log_2(i+1)}
\]

The ideal DCG is calculated by sorting all relevance grades in the assessment pool in descending order and selecting the first ten.

\[
nDCG@10 = \frac{DCG@10}{IDCG@10}
\]

A higher nDCG indicates that highly relevant documents appear earlier in the ranking.

### 6.6 Pooled Average Precision@10

Pooled AP@10 considers the precision achieved at every position containing a relevant result.

\[
Pooled\ AP@10 =
\frac{
\sum_{i=1}^{10} P@i \cdot rel_i
}{
R_{\text{pool}}
}
\]

Where:

- \(P@i\) is the precision at position \(i\).
- \(rel_i\) is 1 if the result is relevant and 0 otherwise.
- \(R_{\text{pool}}\) is the total number of relevant candidates in the query's assessment pool.

The denominator includes all relevant candidates in the pool, not just those retrieved in the top ten.

Consequently, this is a pooled AP measure rather than standard collection-wide Average Precision.

### 6.7 Google duplicate and unmapped results

Google rankings preserve their original ten positions.

If a Google result has an empty `app_id`, it receives zero relevance credit. The same applies to a repeated BGG game identifier after its first occurrence.

Results outside the assessment pool also receive zero relevance credit.

These results are not removed from the ranking and later positions are not shifted upward. This ensures that the evaluation reflects the actual original Google result positions.

### 6.8 Macro-averaging

Metrics are calculated separately for each query and retrieval system.

The final system-level values are macro-averages across the nine queries:

\[
Macro\ Average =
\frac{1}{9}\sum_{q=1}^{9} Metric_q
\]

Each query therefore contributes equally, regardless of the number of judged candidates in its pool.

## 7. Final evaluation results

### 7.1 Results by query

The following table presents the final metrics produced after the relevance judgments were reviewed and updated.

| Query | System | P@10 | Pooled Recall@10 | F1@10 | nDCG@10 | Pooled AP@10 |
|---|---|---:|---:|---:|---:|---:|
| Q01 | TF-IDF | 0.8000 | 0.8000 | 0.8000 | 0.8738 | 0.7800 |
| Q01 | Lucene BM25 | 0.7000 | 0.7000 | 0.7000 | 0.6609 | 0.4798 |
| Q01 | Google | 0.3000 | 0.3000 | 0.3000 | 0.4646 | 0.2300 |
| Q02 | TF-IDF | 0.6000 | 0.5000 | 0.5455 | 0.4858 | 0.3532 |
| Q02 | Lucene BM25 | 1.0000 | 0.8333 | 0.9091 | 0.9017 | 0.8333 |
| Q02 | Google | 0.6000 | 0.5000 | 0.5455 | 0.6090 | 0.3644 |
| Q03 | TF-IDF | 0.8000 | 0.4444 | 0.5714 | 0.4485 | 0.3379 |
| Q03 | Lucene BM25 | 1.0000 | 0.5556 | 0.7143 | 0.8991 | 0.5556 |
| Q03 | Google | 0.5000 | 0.2778 | 0.3571 | 0.4252 | 0.1744 |
| Q04 | TF-IDF | 0.9000 | 0.4737 | 0.6207 | 0.7285 | 0.4560 |
| Q04 | Lucene BM25 | 1.0000 | 0.5263 | 0.6897 | 0.9511 | 0.5263 |
| Q04 | Google | 0.7000 | 0.3684 | 0.4828 | 0.6875 | 0.2636 |
| Q05 | TF-IDF | 1.0000 | 0.6250 | 0.7692 | 0.7607 | 0.6250 |
| Q05 | Lucene BM25 | 1.0000 | 0.6250 | 0.7692 | 0.8533 | 0.6250 |
| Q05 | Google | 0.5000 | 0.3125 | 0.3846 | 0.5442 | 0.2014 |
| Q06 | TF-IDF | 1.0000 | 0.6667 | 0.8000 | 0.8744 | 0.6667 |
| Q06 | Lucene BM25 | 1.0000 | 0.6667 | 0.8000 | 0.9074 | 0.6667 |
| Q06 | Google | 0.4000 | 0.2667 | 0.3200 | 0.3718 | 0.1267 |
| Q07 | TF-IDF | 0.8000 | 0.4706 | 0.5926 | 0.6569 | 0.3578 |
| Q07 | Lucene BM25 | 0.9000 | 0.5294 | 0.6667 | 0.7869 | 0.4650 |
| Q07 | Google | 0.6000 | 0.3529 | 0.4444 | 0.5364 | 0.2917 |
| Q08 | TF-IDF | 1.0000 | 0.4545 | 0.6250 | 0.4220 | 0.4545 |
| Q08 | Lucene BM25 | 1.0000 | 0.4545 | 0.6250 | 0.6132 | 0.4545 |
| Q08 | Google | 0.8000 | 0.3636 | 0.5000 | 0.7822 | 0.3257 |
| Q09 | TF-IDF | 1.0000 | 0.6667 | 0.8000 | 0.9477 | 0.6667 |
| Q09 | Lucene BM25 | 1.0000 | 0.6667 | 0.8000 | 0.9558 | 0.6667 |
| Q09 | Google | 0.5000 | 0.3333 | 0.4000 | 0.5686 | 0.2778 |

### 7.2 Macro-averaged results

The macro-averaged results provide the overall comparison across all nine queries.

| Metric | TF-IDF | Lucene BM25 | Google |
|---|---:|---:|---:|
| Precision@10 | 0.8778 | **0.9556** | 0.5444 |
| Pooled Recall@10 | 0.5668 | **0.6175** | 0.3417 |
| F1@10 | 0.6805 | **0.7415** | 0.4149 |
| nDCG@10 | 0.6887 | **0.8366** | 0.5544 |
| Mean Pooled AP@10 | 0.5220 | **0.5859** | 0.2506 |

**Lucene BM25 achieved the highest macro-averaged value in all five evaluated metrics.**

Compared with TF-IDF, Lucene achieved:

- Higher Precision@10: 0.9556 versus 0.8778.
- Higher Pooled Recall@10: 0.6175 versus 0.5668.
- Higher F1@10: 0.7415 versus 0.6805.
- Higher nDCG@10: 0.8366 versus 0.6887.
- Higher Mean Pooled AP@10: 0.5859 versus 0.5220.

Google achieved lower values than both locally developed systems for all five macro-averaged metrics in this experiment.

### 7.3 Query-specific observations

The results also show that system performance depends on the query.

For Q01, TF-IDF outperformed Lucene BM25 across all five metrics. This demonstrates that the selected BM25 configuration is not necessarily the best choice for every individual query.

For Q02, Q03 and Q04, Lucene achieved substantially higher nDCG@10 than TF-IDF, indicating better ordering of highly relevant results.

For Q05, Q06 and Q09, both local systems achieved identical precision, pooled recall and F1, while Lucene achieved higher nDCG. This indicates that the systems retrieved the same number of relevant results but differed in their ranking order.

Q08 also illustrates the importance of graded ranking evaluation. TF-IDF and Lucene achieved identical precision, pooled recall and F1, but Lucene achieved higher nDCG.

These differences support the use of multiple complementary metrics rather than relying exclusively on Precision@10.

## 8. Discussion and limitations

### 8.1 Overall system comparison

The final evaluation indicates that Lucene BM25 performed best overall against the manually assessed pooled reference set.

Its strongest advantage is visible in nDCG@10, where it achieved 0.8366 compared with 0.6887 for TF-IDF. This suggests that Lucene generally places highly relevant games closer to the beginning of the ranking.

However, TF-IDF remains competitive and performs better for Q01. The results therefore do not imply that BM25 is universally superior for every query.

Google performed worse than both local systems under the particular search expressions, collection conditions and evaluation procedure used in this experiment. This should not be generalized into a claim that Google is inherently inferior as a search engine. The comparison concerns only the collected BGG-restricted results and the selected local configurations.

### 8.2 Limitations of the pooled reference set

The main limitation is that the relevance reference set is not exhaustive.

Only candidates retrieved in the top ten by at least one of the three evaluated systems were assessed. Other relevant games may exist in the local collection but remain undiscovered by all three systems.

Consequently:

- Pooled Recall@10 does not represent collection-wide recall.
- Pooled AP@10 is not standard collection-wide Average Precision.
- The metrics measure performance relative to the constructed assessment pool.

This limitation is inherent in the pooling approach and should be considered when interpreting the numerical results.

### 8.3 Limitations of Google comparison

Google's results are produced by an external search engine and may depend on factors such as indexing, search settings, language, region and personalization.

The domain restriction improves comparability because the results are expected to refer to BGG pages. Nevertheless, Google can return duplicate game pages, non-game pages or records that do not exist in the local dataset.

The original positions were preserved, and problematic results were assigned zero relevance credit rather than being removed. This avoids artificially improving Google's ranking through renumbering.

The comparison should therefore be interpreted as an evaluation of the collected Google baseline, not an exhaustive evaluation of Google's search capabilities.

### 8.4 Limitations of manual judgments

The relevance grades are human judgments and therefore involve some subjectivity, especially for ambiguous or multi-concept queries.

The second-pass review improved consistency by applying the same rubric across the queries. However, it was not an independent multi-assessor experiment, so inter-rater agreement was not measured.

Additionally, Q05, Q06 and Q08 contain no grade-0 candidates in their final pools. This limits the discrimination possible through binary relevance metrics for those queries.

### 8.5 Scope of the conclusion

The strongest supported conclusion is that **Lucene BM25 achieved the best overall results among the three evaluated systems against the constructed manually assessed pooled reference set**.

The experiment does not establish that Lucene is universally superior, nor does it establish collection-wide recall. Its conclusions are limited to the nine formal queries, the selected configurations, the top-ten rankings and the final relevance judgments.

## 9. Direct answers to the Consultation 5 requirements

The consultation requires comparison of the developed retrieval results with Google Search and with the crawled domain, with results presented in textual form.

| Requirement | Implementation and evidence |
|---|---|
| Compare developed retrieval results with Google | TF-IDF and Lucene BM25 compared against manually collected Google results for all nine formal queries |
| Use the crawled domain for comparison | Google searches restricted to `site:boardgamegeek.com/boardgame` |
| Establish a reference set for relevance evaluation | Top-10 pooling from TF-IDF, Lucene BM25 and Google, followed by manual assessment |
| Validate relevance of retrieved results | 159 unique candidates assessed using grades 0, 1 and 2 |
| Evaluate retrieval quality | Precision@10, Pooled Recall@10, F1@10, nDCG@10 and Pooled AP@10 |
| Present results in textual form | Per-query and macro-averaged metric tables included in this protocol |
| Interpret and discuss the results | Comparison, query-specific observations and methodological limitations documented in Sections 7 and 8 |

The consultation requirements are therefore addressed through a reproducible relevance-based comparison of the three retrieval systems.

## 10. Execution and reproducibility

### 10.1 Pool construction

The pool builder is:

`experiments/retrieval/build_combined_assessment_pool.py`

It supports a dry-run before writing the generated assessment files. The completed pool was generated using the builder's write option.

The relevant inputs are:

- `data/comparison_results/tfidf_vs_lucene/rankings_long.tsv`
- `data/lucene_experiment_results/bgg_only/`
- `data/google/google_results.tsv`
- `data/bgg_games/bgg_games_deduplicated_20261121_003935.tsv`

The generated assessment files, provenance records and manifest are stored under `data/assessment/combined/`.

### 10.2 Relevance assessment

The assessment CLI is implemented in:

`experiments/retrieval/assess_relevance.py`

The combined assessment source stores the completed judgments under:

`data/assessment/combined_completed/`

The completed TSV files are the authoritative source of relevance grades. Original backups are retained alongside them.

The pool should not be rebuilt merely to rerun the evaluation: doing so is unnecessary once the assessment has been completed and could risk replacing the final judgments.

### 10.3 Final evaluation

Run the final evaluation from the project root:

```bash
python3 experiments/retrieval/evaluate_combined_retrieval.py
```

The script validates its input rankings and judgments, calculates the metrics, and prints the per-query and macro-averaged results to the terminal.

The current implementation does not write evaluation output files. The numerical results presented in this protocol correspond to the successful final execution after the second-pass relevance review.

The project source code and implementation history are maintained in:

**GitHub:** https://github.com/FilipMojto/VAIV_Project

## 11. Conclusion

Consultation 5 completed the relevance-based evaluation of the developed BGG retrieval systems.

Google results were manually collected using BGG-domain-restricted queries. The top-ten results from Google, TF-IDF and Lucene BM25 were combined into a shared candidate pool, deduplicated by BGG identifier and manually assessed using a three-grade relevance scale.

The resulting reference set contains 159 unique candidates across nine formal queries. After the second-pass rubric-based review, 144 candidates were considered relevant.

The final evaluation compared the three retrieval systems using Precision@10, Pooled Recall@10, F1@10, nDCG@10 and Pooled AP@10. All input and ranking validation checks passed.

Lucene BM25 achieved the highest macro-averaged result for all five metrics, while TF-IDF performed better for Q01. Google achieved lower macro-averaged values under the collection and search conditions used in this experiment.

The evaluation therefore demonstrates that the implemented Lucene BM25 system provides the strongest overall retrieval performance among the three tested configurations against the manually assessed pooled reference set.

The results also establish a documented evaluation methodology, including its limitations, and provide a reproducible basis for future experiments with additional queries, retrieval configurations and relevance judgments.

---

**End of Consultation 5 protocol**
