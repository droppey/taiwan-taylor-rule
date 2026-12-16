# Taiwan's discount rate after 2018: a test against the 2002–2017 policy rule

Has Taiwan's central bank (the Central Bank of the Republic of China (Taiwan), or CBC) set its discount rate since Yang Chin-long became governor in 2018 the way it did under his predecessor, Perng Fai-nan? This repository holds an eleven-page paper on that question, [paper/taylor-rule-taiwan.pdf](paper/taylor-rule-taiwan.pdf), and the code that goes from the raw downloads to the PDF in one command.

## Result

The rule the bank followed in 2002–2017, projected forward with the inflation and output data that came after, gives a path the test cannot tell apart from the actual discount rate over 2018Q1–2026Q3 (p = 0.583). That is weak evidence either way: a permanent shift of two percentage points would be detected only 46% of the time. The quarter-by-quarter errors and a split-sample regression suggest that after 2020 the rate followed inflation more and the output gap hardly at all. That evidence is moderate once the standard errors allow for heteroskedasticity, and only seven rate changes inform the period.

## Method

The rule is a Taylor rule with interest-rate smoothing,

    i_t = c + ρ·i_(t−1) + b_π·π_(t−1) + b_y·y_(t−1) + ε_t,

estimated by OLS on 2002Q1–2017Q4 (64 quarters). The policy rate is the discount rate after all decisions announced in a quarter, with each decision placed by its announcement date rather than the day it took effect. Inflation is year-on-year headline CPI. The output gap comes from a one-sided Hodrick–Prescott filter (λ = 1,600) run on real GDP from 1982, so no quarter's gap uses later data.

The projection starts from the actual rate in 2017Q4 and feeds each projected rate into the next quarter. A bias-corrected residual bootstrap (Kilian 1998, 5,000 draws) gives the band and the main test, which compares the root mean squared distance between the actual rate and the median path with the same distance for each simulated path. The paper also reports the test's power and size, a Chow predictive failure test, the 2022–2024 hike episode, a regression that lets the rule change in 2020, a rule that adds the US policy rate and the exchange rate, four robustness variants and an ordered probit.

The design and the specification were fixed before any number after 2017 was computed. `DESIGN.md` (in Chinese) was committed first, and `results/spec.json` was committed in "Freeze the specification before any post-2017 computation", ahead of the results; the commit history shows the order. What was added after the first full run, or after a review of the draft, is listed as such in the paper.

No number in the paper is typed by hand. `paper/main.typ` reads `results/results.json`, and asserts in it stop the build if a sentence no longer matches the numbers.

## Data

| Series | Source | Used for |
|---|---|---|
| Discount rate and the dates it changed | CBC, [重要指標－重貼現率](https://www.cbc.gov.tw/tw/lp-640-1-1-60.html) | policy rate |
| Announcement date of each change since 2002 | `data/announcements.csv` (see below) | placing decisions in quarters |
| Month-end discount rate (EG2AM01) | CBC [statistical database](https://cpx.cbc.gov.tw/) | policy rate before 2002 |
| Overnight interbank rate (EG37M01) | CBC statistical database | robustness check |
| NT$ per US$ (BP01M01) | CBC statistical database | supplementary rule |
| CPI inflation (EF07M01) | CBC statistical database | check on the CPI arithmetic only |
| CPI and core CPI (table A030601015) | DGBAS [National Statistics database](https://nstatdb.dgbas.gov.tw/dgbasAll/webMain.aspx) | inflation |
| Real GDP, seasonally adjusted, chained 2021 prices (A018102030) | DGBAS | output gap |
| Real GDP growth (A018101010) | DGBAS | check on GDP only |
| Federal funds effective rate (FEDFUNDS) | Board of Governors of the Federal Reserve System, via [FRED](https://fred.stlouisfed.org/series/FEDFUNDS) | supplementary rule |

DGBAS is the Directorate-General of Budget, Accounting and Statistics, Executive Yuan.

The announcement dates come from an earlier project, [cbc-rates-financial-stocks](https://github.com/droppey/cbc-rates-financial-stocks), where each date was checked against the CBC press release for the decision; every row links to that release. If the CBC table shows a change since 2002 with no announcement date, the code stops with an error.

Every raw download is committed in `data/raw/`, as downloaded on 16 December 2026. GDP is revised, so a later download would give slightly different numbers; the saved files let anyone reproduce the paper exactly. The code reads a saved file when it exists and downloads only what is missing.

### Licenses

The code is released under the [MIT License](LICENSE); the data keep their own terms, below.

The CBC and DGBAS data are used under the Open Government Data License, version 1.0 (政府資料開放授權條款－第1版, https://data.gov.tw/license). Each agency's open-data declaration for its website ([CBC](https://www.cbc.gov.tw/tw/cp-307-36676-DE020-1.html), [DGBAS](https://www.dgbas.gov.tw/cp.aspx?n=3605)) places the data and materials published there under that license: free, for any purpose, including redistribution and derived works, on condition that the source is credited. The license is compatible with CC BY 4.0. The attribution it asks for:

> Central Bank of the Republic of China (Taiwan), 2026, 重要指標－重貼現率 (discount rate table) and statistical database series EG2AM01, EG37M01, BP01M01 and EF07M01, downloaded 16 December 2026. The Open Data is made available to the public under the Open Government Data License, User can make use of it when complying to the condition and obligation of its terms. Open Government Data License: https://data.gov.tw/license

> Directorate-General of Budget, Accounting and Statistics, Executive Yuan, 2026, National Statistics database tables A030601015, A018102030 and A018101010, downloaded 16 December 2026. The Open Data is made available to the public under the Open Government Data License, User can make use of it when complying to the condition and obligation of its terms. Open Government Data License: https://data.gov.tw/license

FRED marks FEDFUNDS "Public Domain: Citation requested", and the Board of Governors states that information on its website is in the public domain unless otherwise indicated. Source: Board of Governors of the Federal Reserve System (US), Federal Funds Effective Rate [FEDFUNDS], retrieved from FRED, Federal Reserve Bank of St. Louis; https://fred.stlouisfed.org/series/FEDFUNDS, 16 December 2026.

## Reproducing the paper

You need [uv](https://docs.astral.sh/uv/); it installs Python 3.12 if necessary.

```
uv sync
uv run python run.py
```

`run.py` builds `data/quarterly.csv` from the saved downloads, writes every estimate and test to `results/results.json`, draws the three figures and compiles the PDF. It took 21 seconds on a laptop. Each step also runs alone: `uv run python run.py data`, `results` or `paper`. The bootstrap has a fixed seed, the SVG files carry no date, and the PDF has a fixed timestamp and uses only Typst's bundled fonts, so a rerun on the same machine reproduces the committed files byte for byte. On another machine a different linear-algebra library can change the last digits of `data/quarterly.csv` and `results/results.json`; the check that the data still give the frozen specification allows for differences that small. The step `freeze` is not part of the default run: it was run once, before the comparison, and `results/spec.json` is its record.

```
uv run pytest            # offline tests: data checks, model, bootstrap, figures, paper
uv run pytest -m live    # downloads each source again to a temporary folder and checks its format
```

## Files

```
run.py                        data → results → paper
study/config.py               every period, parameter, address and query
study/net.py, sources.py      downloads with a cache, and a parser for each source
study/quarterly.py            the quarterly dataset and its checks
study/model.py                the rule: OLS, long-run responses, projections
study/inference.py            bootstrap band, main test, power, size, secondary tests
study/report.py               the frozen specification and every variant's results
study/figures.py              the three figures
data/raw/                     raw downloads, 16 December 2026
data/announcements.csv        announcement date of each rate change since 2002
data/quarterly.csv            the quarterly dataset, 1996Q1–2026Q3
results/spec.json             the specification, frozen before the comparison
results/results.json          every number in the paper
paper/main.typ, refs.bib      the paper's source
paper/taylor-rule-taiwan.pdf  the paper
tests/                        tests; tests/synthetic.py makes fake data from a known rule
DESIGN.md, PLAN.md            the design and the implementation plan (in Chinese)
```
