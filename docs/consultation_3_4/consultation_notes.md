
# VINF – Consultation Notes

## 1. Spustenie projektu vo WSL

```bash
cd ~/vinfproj
source .venv-wsl/bin/activate
```

Overenie prostredia:

```bash
pwd
which python
python --version
```

Testy:

```bash
python3 -m pytest
```

## 2. Užitočné príkazy

```bash
# SQLite vyhľadávanie
python3 -m experiments.retrieval.search_sqlite --help

# Lucene vyhľadávanie
python3 -m experiments.retrieval.search_lucene --help

# TF-IDF experimenty
python3 -m experiments.retrieval.run_experiments --help

# Porovnanie TF-IDF a Lucene
python3 -m experiments.retrieval.compare_tfidf_lucene --help

# Git
git status
git log --oneline -5
```

## 3. Základné čísla projektu

| Parameter | Hodnota |
|---|---:|
| BGG záznamy | 17 648 |
| Formálne query | 9 |
| TF-IDF konfigurácie | 30 |
| Lucene dokumenty | 17 648 |
| BM25 k1 | 1.2 |
| BM25 b | 0.75 |
| Počet výsledkov v porovnaní | Top 20 |

## 4. Dátový tok

```text
BGG dataset
    |
    v
SQLite / TF-IDF baseline
    |
    v
Wikipedia extraction
    |
    v
Apache Spark enrichment
    |
    v
Enriched dataset
    |
    v
Apache Lucene / BM25
    |
    v
Experimenty a hodnotenie relevancie
```

## 5. Wikipedia enrichment

| Parameter | Počet |
|---|---:|
| Kandidátne asociácie | 13 052 |
| Vybrané BGG hry | 6 240 |
| Unikátne Wikipedia cieľové stránky | 5 730 |
| Záznamy bez Wikipedia údajov | 11 408 |
| Výsledný dataset | 17 648 |

- LEFT OUTER JOIN zachová všetky pôvodné BGG záznamy.
- Ak Wikipedia údaje chýbajú, príslušné polia zostanú NULL.
- Pridaných bolo 11 Wikipedia atribútov.
- Automatické párovanie neznamená manuálne overenie každej zhody.

## 6. Lucene

- Dva indexy: BGG-only a enriched.
- Oba obsahujú 17 648 dokumentov.
- `bgg_all_text` obsahuje iba BGG text.
- Wikipedia textové polia sú indexované samostatne.
- BM25: k1 = 1.2, b = 0.75.
- Podporované režimy: Boolean, Phrase, Fuzzy, Range.
- Obe verzie indexu poskytli rovnaké Top 20 výsledky pre všetkých 9 query, pretože predvolené všeobecné vyhľadávanie používa `bgg_all_text`.

## 7. Experimenty a hodnotenie

- 9 formálnych informačných požiadaviek.
- 30 TF-IDF konfigurácií.
- Porovnanie s Lucene BM25.
- Top 20 výsledkov.
- Manuálne hodnotenie relevancie:
  - 0 – nerelevantné
  - 1 – čiastočne relevantné
  - 2 – vysoko relevantné
- Hodnotenie prebiehalo bez znalosti systému, poradia a skóre.

### Metriky

- nDCG@10 – zohľadňuje poradie a stupne relevancie.
- Precision@10 – podiel relevantných výsledkov v Top 10.
- Recall@10 – podiel nájdených relevantných dokumentov z hodnoteného poolu.

Pozor: Recall sa vzťahuje na hodnotený pool, nie na celý korpus.

## 8. Deväť formálnych query

Nasledujúce formulácie Q02–Q09 sú obnovené tematické verzie, nie overené doslovné znenie pôvodných experimentálnych reťazcov.

| ID | Query / téma |
|---|---|
| Q01 | `cooperative disease` |
| Q02 | Medieval economic strategy |
| Q03 | Space exploration |
| Q04 | Deck-building fantasy |
| Q05 | Hidden-role deduction |
| Q06 | Civilization development |
| Q07 | Train route building |
| Q08 | Negotiation trading |
| Q09 | Solo adventure campaign |

# Lucene Script Calls

```sh
lucene "cooperative disease" --limit 10
lucene "medieval economic strategy" --limit 10
lucene "space exploration" --limit 10
lucene "deck building fantasy" --limit 10
lucene "hidden role deduction" --limit 10
lucene "civilization development" --limit 10
lucene "train route building" --limit 10
lucene "negotiation trading" --limit 10
lucene "solo adventure campaign" --limit 10
# OR – stačí zhoda s jedným z výrazov (predvolené správanie)
lucene "space exploration" --operator OR

# AND – dokument musí zodpovedať všetkým výrazom
lucene "space exploration" --operator AND
lucene "space exploration" --mode phrase
lucene "hidden role" --mode phrase
lucene "deck building" --mode phrase
lucene "train route" --mode phrase
# Preklep v názve
lucene "catna" --mode fuzzy --max-edits 1

# Väčšia tolerancia
lucene "catna" --mode fuzzy --max-edits 2

# Ďalší príklad
lucene "exploraton" --mode fuzzy --max-edits 2

# Range
lucene --mode range --lower 1990 --upper 2000

# Others
# Novšie hry
lucene --mode range --lower 2015 --upper 2025

# Staršie hry
lucene --mode range --lower 1900 --upper 1980

# Hry vydané v jednom desaťročí
lucene --mode range --lower 2000 --upper 2009
```

## 9. Q01 – výsledok manuálneho hodnotenia

Query: `cooperative disease`

| Metrika | Najlepšie TF-IDF | Lucene BM25 |
|---|---:|---:|
| nDCG@10 | 0.8528 | 0.6814 |
| Precision@10 | 1.00 | 0.90 |
| Recall@10 | 0.1923 | 0.1731 |
| Relevantné v Top 10 | 10 | 9 |
| Vysoko relevantné v Top 10 | 7 | 6 |

- Najlepšia TF-IDF konfigurácia bola vybraná z 30 konfigurácií.
- Hodnotených bolo 64 dokumentov.
- V hodnotenom poole bolo 52 relevantných dokumentov.
- Výsledok Q01 nie je dôkazom univerzálnej prevahy TF-IDF nad BM25.

## 10. Možné otázky vyučujúceho

**Prečo Wikipedia?**

Rozšírenie informácií o hrách o ďalšie textové a štruktúrované atribúty.

**Prečo Apache Spark?**

Spracovanie a spájanie dát pomocou distribuovaného dátového frameworku.

**Prečo LEFT OUTER JOIN?**

Aby sme zachovali aj BGG hry bez Wikipedia zhody.

**Prečo Lucene?**

Špecializovaný vyhľadávací nástroj využívajúci invertovaný index a podporujúci BM25.

**Prečo BM25?**

Zohľadňuje frekvenciu termov, ich vzácnosť a dĺžku dokumentu.

**Prečo manuálne hodnotenie?**

Skóre vyhľadávača samo osebe nehovorí, či je výsledok skutočne relevantný.

**Prečo stupnica 0–2?**

Rozlišuje nerelevantné, čiastočne relevantné a vysoko relevantné výsledky.

**Prečo nevyhlásiť univerzálneho víťaza?**

Výsledky jednej otázky nestačia na všeobecný záver. Treba posudzovať všetkých deväť otázok.

## 11. Pred prezentáciou

- [ ] Otvoriť projekt vo WSL.
- [ ] Aktivovať `.venv-wsl`.
- [ ] Skontrolovať Git stav a vetvu.
- [ ] Overiť, že potrebné zmeny sú na hlavnej vetve.
- [ ] Mať pripravené výsledky experimentov.
- [ ] Vedieť vysvetliť dátový tok.
- [ ] Vedieť vysvetliť rozdiel medzi TF-IDF a BM25.
- [ ] Vedieť zdôvodniť Wikipedia enrichment a LEFT OUTER JOIN.
- [ ] Poznať obmedzenia automatického párovania a manuálneho hodnotenia.

## Projekt

https://github.com/FilipMojto/VAIV_Project
