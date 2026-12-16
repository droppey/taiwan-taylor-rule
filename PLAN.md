# 3-4 台灣泰勒法則：實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal：** 用 2002–2017 年估出的央行利率習慣，推算 2018Q1–2026Q3 的重貼現率，跟實際比較；產出一篇英文短論文 PDF，和一個指令就能重跑的程式。

**Architecture：** Python 分成下載解析、季資料、模型、推論、報告和圖六個模組。
- `run.py data` 建季資料。
- `run.py freeze` 只用估計期定案規格。
- `run.py results` 產生 `results/results.json` 和三張 SVG 圖。
- `run.py`（不帶參數）跑完 `results` 後，再用 Typst 把 `paper/main.typ` 編成 PDF。

論文裡的結果數字全部從 `results.json` 讀。

**Tech Stack：** Python 3.12（uv）、pandas、numpy、statsmodels、matplotlib、typst（PyPI 套件，2026-12-16 測過 0.15.2 可用）、pytest。

**Spec：** `DESIGN.md`（同資料夾，使用者 2026-12-16 已確認，commit 7e08cbc）。

所有指令都在 `Work/3-4-taylor-rule-taiwan/` 裡執行。1-1（`../1-1-cbc-rates-financial-stocks/`）只能讀和複製，不能改，也不能 import。

## Global Constraints

- **規格定案（Task 5 的 commit）之前，不能算任何 2018Q1 以後的推算、檢定、誤差或 MDE，也不能用真實資料「先跑跑看」。** 測試只用假資料。看到結果後不能改檢定或規格；真的要改，先問使用者，論文裡寫明是 post hoc。
- **期間：**
  - 估計期 2002Q1–2017Q4（64 季）；比較期 2018Q1–2026Q3（35 季）。
  - 穩健性 `since_1998` 從 1998Q1 起估。
  - 補充 B 的分界是 2020Q1；升息期是 2022Q1–2024Q1。
- **模型：** i_t = c + Σ_{k=1..p} a_k·i_{t−k} + b_π·π_{t−1} + b_y·y_{t−1}（補充 C 的變數也落後一季）+ ε_t。
  - p = 1。估計期 Breusch–Godfrey（4 期）p < 0.05 時改成 p = 2，這等於加 Δi_{t−1}，ρ 仍是 a₁ + a₂。
  - 只判斷一次，所有變體用同一個 p。
- **i_t：** 第 t 季內「宣布」的所有決議生效後的重貼現率。2002 年以前用 `EG2AM01` 的季末月值。
- **π 和 y：**
  - π = CPI 季平均指數對去年同季的年增率（%）。
  - y = 100 × ln 實質 GDP，減去單邊 HP 趨勢（λ = 1,600，GDP 從 1982Q1 起，每季只用到該季為止的資料）。
- **bootstrap：** 遞迴殘差 bootstrap，`N_BOOT = 5000`，`SEED = 20261216`。推算路徑是模擬路徑的中位數；90% 區間是第 5、95 百分位。
- **主要檢定：** RMSD 模擬檢定。p =（1 + 模擬 RMSD ≥ 實際 RMSD 的條數）÷（1 + N_BOOT）。
  - p < 0.05 寫「偏離舊習慣」；否則寫「沒有偵測到偏離」，並附 MDE。
  - 其他檢定只報告，不改變結論。
- **原始資料和下載：**
  - 原始下載檔放在 `data/raw/`，進 git，`.gitattributes` 設 `-text` 保持原始位元組。
  - 錯誤回應一律丟錯、不寫快取：不是 JSON、主計總處的「參數錯誤」、FRED 回的不是 CSV。
  - 主計總處用 `webMain.aspx?sys=220&sdmx=...` 格式，匿名每天約 25 次，一律先用快取。
  - FRED 用 Python 預設的 User-Agent，帶瀏覽器的 UA 會逾時。
  - SSL 只關 `VERIFY_X509_STRICT`，憑證鏈和網域照樣驗證。
- **論文：** 英文。結果數字一律從 `results/results.json` 讀，不手打。每篇參考文獻都要實際打開過原文，並附 URL 或 DOI。
- **可重現：** 同一份原始資料重跑，`results.json`、SVG、PDF 的位元組完全相同。SVG 去掉日期、固定 `svg.hashsalt`；PDF 用固定的 `PDF_TIMESTAMP`。
- **git：** 身分已設在這個 repo（Droppey 的 noreply）。只做本機 commit，不 push；公開前要問使用者。不放個資（真實 email、使用者資料夾路徑）。

## Review Focus

1. 主計總處回 HTTP 200，但內容是 `參數錯誤(Parameter error)` 或流量限制的文字：要丟錯、不寫快取，不能當成空資料。→ Task 1 `test_dgbas_error_reply_is_not_cached`
2. 季底宣布、下一季第一天生效的決議（6 次），以及同一季內多次調整（2008Q4 降了 4 次）：季利率是該季最後一次「宣布」之後的利率。→ Task 2 `test_announced_quarter_not_effective_quarter`、`test_multiple_changes_in_a_quarter_use_the_last`
3. 中間少一個月或一季的資料：要丟錯並指出是哪一季，不能默默補值，也不能用不完整的季平均。→ Task 2 `test_incomplete_quarter_raises`、Task 3 `test_design_rejects_missing_values`
4. bootstrap 重估出的 ρ 接近或超過 1：模擬路徑仍然要是有限的數字；長期係數只報原始估計。→ Task 4 `test_paths_are_finite_near_unit_root`
5. 重跑結果不同：同一個 seed 要得到同樣的路徑，圖的位元組也要固定。→ Task 4 `test_same_seed_same_paths`、Task 6 `test_svg_is_deterministic`、Task 8 Step 2

## 檔案

| 檔案 | 負責 |
|---|---|
| `study/config.py` | 期間、參數、網址和查詢 |
| `study/net.py` | 下載、快取、錯誤回應檢查、SSL |
| `study/sources.py` | 解析央行利率表、央行 API、主計總處、FRED；讀宣布日期表 |
| `study/quarterly.py` | 季資料：利率歸季、季平均、年增率、兩種產出缺口、跟官方數字對帳 |
| `study/model.py` | `Spec`、設計矩陣、OLS、長期係數、BG 檢定、逐季和動態推算 |
| `study/inference.py` | bootstrap、區間、RMSD 檢定、Chow、升息期誤差、MDE、B 的 Wald、ordered probit |
| `study/report.py` | 規格定案、跑所有變體、寫 `results/*.json` |
| `study/figures.py` | 三張 SVG 圖 |
| `run.py` | `data`、`freeze`、`results`；不帶參數 = `results` 加論文 |
| `data/announcements.csv` | 從 1-1 原封不動複製：2002 年以後 42 次決議的宣布日期和新聞稿網址 |
| `data/raw/`、`data/quarterly.csv` | 原始下載檔、季資料（都進 git） |
| `results/spec.json`、`results/results.json` | 定案的規格、全部結果 |
| `paper/main.typ`、`paper/refs.bib`、`paper/*.svg`、`paper/taylor-rule-taiwan.pdf` | 論文 |
| `tests/` | 每個模組一個測試檔；`test_live.py` 預設跳過 |

---

### Task 1：專案骨架、下載和原始資料

**Files：** Create `pyproject.toml`、`.python-version`、`.gitignore`、`.gitattributes`、`study/__init__.py`、`study/config.py`、`study/net.py`、`study/sources.py`、`data/announcements.csv`、`data/raw/*`；Test `tests/test_net.py`、`tests/test_sources.py`、`tests/test_live.py`

**Interfaces — Produces：**
- `config`：
  - 路徑：`ROOT`、`RAW`、`DATA`、`RESULTS`、`PAPER`
  - 期間：`FIRST_Q = "1996Q1"`、`GDP_START = "1982Q1"`、`EST = ("2002Q1", "2017Q4")`、`EVAL = ("2018Q1", "2026Q3")`、`LONG_START = "1998Q1"`、`SPLIT_B = "2020Q1"`、`HIKES = ("2022Q1", "2024Q1")`
  - 模型和濾波：`HP_LAMBDA = 1600`、`HP_MIN_OBS = 40`、`HAMILTON_H = 8`、`HAMILTON_P = 4`、`BG_LAGS = 4`
  - 推論：`N_BOOT = 5000`、`SEED = 20261216`、`ALPHA = 0.05`、`BAND = (0.05, 0.95)`、`EPISODE_BAND = (0.025, 0.975)`、`POWER = 0.8`、`MDE_STEP = 0.05`、`MDE_MAX = 2.0`
  - 論文：`PDF_TIMESTAMP = 1797379200`（2026-12-16 00:00 UTC）
- `net.fetch(url: str, cache: Path, check: Callable[[bytes], None], user_agent: str | None = BROWSER_UA) -> bytes`：快取存在就直接讀；否則下載，`check` 通過才寫快取，`check` 丟錯就不寫
- `sources.cbc_rate_table() -> list[tuple[date, float]]`：生效日已套用 1-1 的 `TABLE_ERRATA`
- `sources.cbc_monthly(code: str, column: str) -> pd.Series`：月 `PeriodIndex`、float，`"-"` 去掉
- `sources.dgbas(funid: str, query: str, start: str, end: str) -> pd.DataFrame`：`PeriodIndex`（月或季），每個序列一欄，欄名是主計總處的序列名稱
- `sources.fred(series_id: str) -> pd.Series`：月 `PeriodIndex`
- `sources.announcements() -> pd.DataFrame`：`effective_date`、`announce_date` 是 Timestamp
- `sources.download_all() -> None`：抓齊下表每一個查詢

| 用途 | 查詢 |
|---|---|
| 利率表 | `https://www.cbc.gov.tw/tw/lp-640-1-1-60.html` |
| 重貼現率月底值 | `cbc_monthly("EG2AM01", "重貼現率")` |
| 隔夜拆款利率 | `cbc_monthly("EG37M01", "隔夜-加權平均")` |
| 新台幣兌美元 | `cbc_monthly("BP01M01", "新台幣NTD/USD")` |
| 官方 CPI 年增率（對帳用） | `cbc_monthly("EF07M01", "消費者物價指數年增率")` |
| CPI、核心 CPI（未季調） | `dgbas("A030601015", "1+3...M", "1996-01", "2026-09")` |
| 實質 GDP（季調、連鎖實質值） | `dgbas("A018102030", "1.2.1.Q", "1982-01", "2026-09")` |
| 官方經濟成長率（對帳用） | `dgbas("A018101010", "3...Q", "2019-01", "2023-12")` |
| 聯邦資金利率 | `fred("FEDFUNDS")`，User-Agent 用 Python 預設 |

網址和回應格式：
- **央行 API**：`https://cpx.cbc.gov.tw/API/DataAPI/Get?FileName={code}`。JSON 的 `data.structure.Table1` 是欄名，`data.dataSets` 每列開頭是 `"YYYYMmm"`。
- **主計總處**：`https://nstatdb.dgbas.gov.tw/dgbasAll/webMain.aspx?sys=220&sdmx={funid}/{query}&startTime={start}&endTime={end}`。期別在 `data.structure.dimensions.observation[0].values[*].id`，格式是 `"1998-M1"` 或 `"1998-Q1"`；值在 `data.dataSets[0].series[key].observations[i][0]`。
- **FRED**：`https://fred.stlouisfed.org/graph/fredgraph.csv?id={id}`。

- [ ] **Step 1：建專案，先把計畫存進歷史。**

```bash
mkdir -p scratch && mv README.md scratch/NOTES.md   # 舊工作筆記，不公開
uv init --bare --python 3.12 && uv python pin 3.12
uv add pandas numpy statsmodels matplotlib typst && uv add --dev pytest
mkdir -p data && cp ../1-1-cbc-rates-financial-stocks/data/announcements.csv data/announcements.csv
```

設定檔：
- `.gitignore`：`.venv/`、`__pycache__/`、`.pytest_cache/`、`scratch/`。
- `.gitattributes`：`* text=auto eol=lf`，加上 `data/raw/** -text`。
- pytest 設定照 1-1：`pythonpath = ["."]`、`live` marker、預設 `-m 'not live'`。

**Commit** `PLAN.md` 和這些設定：`Add the plan and project setup`。

- [ ] **Step 2：寫會失敗的測試**
  - `test_net.py`：
    - `test_error_reply_is_not_cached`：`check` 丟錯 → 例外往外傳，快取檔不存在
    - `test_cache_hit_skips_download`：把 `_download` 換成會丟錯的函式，快取存在時仍回傳內容
    - `test_ssl_context_is_not_strict_but_verifies`：照 1-1
  - `test_sources.py`（用小段假的回應當 fixture）：
    - `test_parse_rate_table`
    - `test_rate_table_errata`：2004-12-13 → 2004-12-31
    - `test_cbc_monthly_parses_and_drops_dash`
    - `test_dgbas_parses_months_and_quarters`
    - `test_dgbas_error_reply_is_not_cached`：內容是 `參數錯誤(Parameter error)` → `RuntimeError`，訊息含這段文字，快取不存在
    - `test_fred_parses_csv`
    - `test_fred_html_reply_is_not_cached`
  - `test_live.py`（`@pytest.mark.live`）：央行利率表、央行 API、主計總處、FRED 各抓一次到暫存資料夾，格式跟快取裡的一樣

- [ ] **Step 3：** `uv run pytest` → FAIL

- [ ] **Step 4：實作。**
  - `ssl_context`、`_download`、`_write`、`parse_rate_table`、`TABLE_ERRATA` 從 1-1 複製。
  - 快取檔名：`cbc_rates.html`、`cbc_{code}.json`、`dgbas_{funid}_{query 裡的 + 和 . 換成 _}_{start}_{end}.json`、`fred_{id}.csv`。

- [ ] **Step 5：驗證並 commit。**
  - `uv run pytest` → 通過。
  - `uv run python -c "from study import sources; sources.download_all()"` → `data/raw/` 有 9 個檔。
  - `uv run pytest -m live` → 通過。
  - **Commit** `Add cached downloads and the raw data snapshot`

### Task 2：季資料

**Files：** Create `study/quarterly.py`、`run.py`（先只有 `data`）、`data/quarterly.csv`（產生）；Test `tests/test_quarterly.py`

**Interfaces — Consumes：** Task 1 的 `sources.*`、`config.*`

**Interfaces — Produces：**
- `policy_rate(table, announcements, month_end: pd.Series, start: str, end: str) -> pd.Series`：季 `PeriodIndex`
  - 2002Q1 起，每次調整按 `announce_date` 歸季；季值 = 到該季為止最後宣布的利率。
  - 更早的季用 `month_end` 的季末月值。
  - 表上 2002 年以後的調整找不到宣布日期就丟錯。
- `quarterly_mean(m: pd.Series, start: str, end: str) -> pd.Series`：範圍內任何一季少於 3 個月就丟錯，訊息含那一季
- `yoy(q: pd.Series) -> pd.Series`：100 ×（本季 ÷ 去年同季 − 1）
- `hp_gap_one_sided(log_gdp: pd.Series, lamb: float = HP_LAMBDA, min_obs: int = HP_MIN_OBS) -> pd.Series`：第 t 季的值只用到 t 為止的資料（statsmodels `hpfilter`，每季重算一次，取最後一個 cycle）；前 `min_obs − 1` 季是 NaN
- `hamilton_gap(log_gdp: pd.Series, h: int = HAMILTON_H, p: int = HAMILTON_P) -> pd.Series`：y_t 對常數和 y_{t−h}…y_{t−h−p+1} 做全期 OLS，殘差就是缺口
- `build() -> pd.DataFrame`：季 `PeriodIndex` 從 `FIRST_Q` 到 `EVAL[1]`
  - 欄位：`rate`、`rate_on`、`cpi_yoy`、`core_yoy`、`gap_hp`、`gap_hamilton`、`fedfunds`、`ntd_yoy`。
  - log GDP 一律用 100 × 自然對數，缺口單位是 %。
- `check(df: pd.DataFrame) -> list[str]`：跟官方數字對帳，回傳問題清單；空的就是通過
- `run.py data`：`download_all` → `build` → `check`（有問題就丟錯）→ 寫 `data/quarterly.csv`

- [ ] **Step 1：寫會失敗的測試**
  - `test_announced_quarter_not_effective_quarter`：2016-06-30 宣布、07-01 生效 → 算在 2016Q2
  - `test_multiple_changes_in_a_quarter_use_the_last`：2008Q4 = 2.0
  - `test_pre_2002_uses_month_end`：2001Q4 = 2.125；1998Q1 = `month_end` 的 1998-03
  - `test_change_without_announcement_raises`
  - `test_incomplete_quarter_raises`：少一個月 → 錯誤訊息含 `2005Q2`
  - `test_yoy_by_hand`
  - `test_hamilton_gap_of_a_line_is_zero`
  - `test_one_sided_gap_ignores_future`：把第 t 季以後的 GDP 全部改掉，t 季和之前的缺口不變
  - 用 repo 裡的真實資料（離線）：
    - `test_rate_matches_month_end_except_six_quarters`：跟 `EG2AM01` 季末值不同的季，恰好是 2004Q3、2005Q2、2010Q3、2011Q1、2011Q2、2016Q2
    - `test_check_passes`：`check(build())` 回傳空清單。對帳內容：
      - CPI 月年增率跟 `EF07M01` 每個重疊月份的差距 ≤ 0.02（2026-12-16 實測 334 個月，最大 0.019）。
      - GDP 季年增率跟 `A018101010` 的 2019Q1–2023Q4 比：每季差距 < 0.6，平均差距的絕對值 < 0.1。季調序列和原始序列本來就有小差距，實測最大 0.52、平均 0.005。

- [ ] **Step 2：** 跑 → FAIL。

- [ ] **Step 3：** 實作。

- [ ] **Step 4：** 跑 → 通過；`uv run python run.py data` 寫出 `data/quarterly.csv`。

- [ ] **Step 5：Commit** `Build the quarterly dataset`

### Task 3：模型

**Files：** Create `study/model.py`；Test `tests/test_model.py`

**Interfaces — Produces：**
- `@dataclass(frozen=True) Spec`：`name: str = "main"`、`rate: str = "rate"`、`inflation: str = "cpi_yoy"`、`gap: str = "gap_hp"`、`extra: tuple[str, ...] = ()`、`est_start: str = "2002Q1"`、`ar_lags: int = 1`
- `design(df, spec, start: str, end: str) -> tuple[pd.Series, pd.DataFrame]`
  - y 是 `df[spec.rate]` 在 [start, end] 的值。
  - X 欄位依序是 `const`、`{rate}_lag1`…`{rate}_lag{p}`、`{inflation}_lag1`、`{gap}_lag1`、每個 extra 的 `_lag1`。
  - 範圍內有 NaN 就丟錯，並指出是哪一季。
- `fit(df, spec, start: str, end: str) -> RegressionResults`：statsmodels OLS，一般標準誤
- `long_run(res, spec) -> dict`：`rho`，以及 inflation、gap、每個 extra 的長期係數和 delta method 標準誤；鍵是 `{欄名}` 和 `{欄名}_se`
- `bg_pvalue(res, lags: int = BG_LAGS) -> float`：`acorr_breusch_godfrey` 的 LM p 值
- `one_step(params: np.ndarray, df, spec, start, end) -> pd.Series`：用實際的前期利率
- `simulate(params: np.ndarray, x: np.ndarray, init: np.ndarray, shocks: np.ndarray | None) -> np.ndarray`：向量化的動態推算
  - `params` 的形狀是 (n, k) 或 (k,)。
  - `x` 是比較期每季的外生變數（H × m），不含 const 和利率落後項。
  - `init` 是出發前最後 p 季的實際利率，由舊到新。
  - `shocks` 是 (n, H) 或 None。
  - 回傳 (n, H)。

- [ ] **Step 1：寫會失敗的測試**
  - `test_design_lags_and_columns`：p = 1 和 p = 2 時的欄名正確，數值都往後錯一季
  - `test_design_rejects_missing_values`：錯誤訊息含缺值的那一季
  - `test_fit_recovers_known_params`：假資料 i_t = 0.2 + 0.9·i_{t−1} + 0.15·π + 0.05·y + N(0, 0.05²)，400 季 → 每個係數離真值不超過 3 個標準誤
  - `test_long_run_by_hand`：ρ = 0.8、b_π = 0.3 → β = 1.5；指定 cov 時，標準誤等於手算的 delta method
  - `test_one_step_uses_actual_lags`
  - `test_simulate_by_hand`：3 季，手算
  - `test_simulate_with_two_lags`
  - `test_bg_detects_autocorrelation`：誤差 AR(1) 係數 0.6 → p < 0.05；獨立誤差 → p > 0.05（固定 seed）

- [ ] **Step 2：** 跑 → FAIL。

- [ ] **Step 3：** 實作。

- [ ] **Step 4：** 跑 → 通過。

- [ ] **Step 5：Commit** `Add the policy rule model`

### Task 4：推論

**Files：** Create `study/inference.py`；Test `tests/test_inference.py`

**Interfaces — Consumes：** Task 3 的 `Spec`、`design`、`fit`、`one_step`、`simulate`

**Interfaces — Produces：**
- `@dataclass Boot`：`quarters: pd.PeriodIndex`、`paths: np.ndarray`（n × H）、`params: np.ndarray`（n × k）、`base: np.ndarray`（k）、`resid: np.ndarray`
- `bootstrap(df, spec, evaluate: tuple[str, str] = EVAL, n: int = N_BOOT, seed: int = SEED) -> Boot`
- `band(boot, q: tuple[float, float] = BAND) -> pd.DataFrame`：欄位 `median`、`lo`、`hi`
- `rmsd_test(actual: pd.Series, boot) -> dict`：`rmsd`、`p`
- `chow(df, spec, evaluate=EVAL) -> dict`：`F`、`df1`、`df2`、`p`
- `episode(df, spec, boot, window: tuple[str, str] = HIKES) -> dict`：`mean`、`lo`、`hi`
- `mde(boot) -> float | None`：到 `MDE_MAX` 都測不到 80% 就回傳 None
- `split_wald(df, spec, split: str = SPLIT_B, end: str = EVAL[1]) -> dict`：`F`、`df1`、`df2`、`p`
- `ordered_probit(df, spec, evaluate=EVAL) -> pd.DataFrame`：比較期每季的 `p_cut`、`p_hold`、`p_hike`、`actual`（−1、0、1）
- `verdict(p: float) -> str`：`"deviation"` 或 `"no deviation detected"`

演算法（簽名和測試決定不了的部分）：

```text
bootstrap：估計期 OLS → 參數 θ̂、置中殘差 ê；rng = default_rng(seed)
  每一次 j：
    從 ê 重抽 T 個衝擊，用 θ̂、實際的外生變數、估計期開始前的實際利率，遞迴重建估計期的利率
    用重建的序列重估 → θ_j（用 numpy 解，不要每次建 statsmodels 物件）
    從 ê 再重抽 H 個衝擊，用 θ_j 從 2017Q4（p = 2 時加上 2017Q3）的實際利率往前 simulate
rmsd_test：m = 每季的中位數；實際 RMSD = √mean((實際 − m)²)；每條模擬路徑同樣算
  p = (1 + 模擬 ≥ 實際 的條數) ÷ (1 + n)
chow：RSS₁ = 估計期 OLS 的殘差平方和；RSS_p = 估計期加比較期一起 OLS 的殘差平方和
  F = ((RSS_p − RSS₁) ÷ n₂) ÷ (RSS₁ ÷ (n₁ − k))，自由度 (n₂, n₁ − k)
episode：觀察值 = 升息期每季「實際 − 用 θ̂ 的 one_step」的平均
  虛無分布：每次 j 算「(θ̂ 的 one_step + 重抽的 ê) − θ_j 的 one_step」的平均；lo、hi 取 EPISODE_BAND 分位
mde：d 從 MDE_STEP 到 MDE_MAX，每次加 MDE_STEP
  對每條模擬路徑 k 和正負號 s，把 paths[k] + s·d 當實際值算 p（虛無分布用全部 n 條）
  測到的比例 = p < ALPHA 的比例；回傳第一個比例 ≥ POWER 的 d
split_wald：全期 OLS 加入 post·const、post·π、post·y（post = split 以後），對三個交乘項做 F 檢定
ordered_probit：決定 = sign(i_t − i_{t−1})；statsmodels OrderedModel(distr="probit")
  X 去掉 const，用估計期估計，預測比較期
```

- [ ] **Step 1：寫會失敗的測試**（假資料：ρ = 0.9、σ = 0.1、64 + 35 季；測試裡 n 用 500 加快速度）
  - `test_same_seed_same_paths`
  - `test_false_positive_rate`：沒有偏離，200 組資料 → p < 0.05 的比例在 0.01–0.10 之間
  - `test_detects_a_one_point_shift`：比較期的實際值整段加 1 個百分點，50 組資料 → 至少 80% 測到
  - `test_paths_are_finite_near_unit_root`：真值 ρ = 0.99 → 路徑全部是有限值
  - `test_chow_matches_formula`：跟手算的兩次 OLS 比
  - `test_chow_detects_a_decision_change`
  - `test_episode_band_contains_zero_without_change`
  - `test_mde_detection_rises_with_d`
  - `test_mde_none_when_undetectable`
  - `test_split_wald_detects_break`
  - `test_split_wald_no_break`
  - `test_ordered_probit_hikes_when_inflation_high`
  - `test_verdict_wording`：0.03 → `"deviation"`；0.2 → `"no deviation detected"`

- [ ] **Step 2：** 跑 → FAIL。

- [ ] **Step 3：** 實作。

- [ ] **Step 4：** 跑 → 通過。

- [ ] **Step 5：Commit** `Add bootstrap and tests of the rule`

### Task 5：規格定案

**Files：** Create `study/report.py`（先只有 `freeze`）、`results/spec.json`（產生）；Modify `run.py`（加 `freeze`）；Test `tests/test_report.py`

**Interfaces — Produces：**
- `report.freeze(df: pd.DataFrame) -> dict`：只用估計期
  - 先用 p = 1 的主要模型算 `bg_pvalue`；p < 0.05 就改成 p = 2。
  - 回傳並寫入 `results/spec.json`：`ar_lags`、`bg_p`、`est`、`n`、`params`（名稱 → 估計值）、`long_run`。
- `run.py freeze`：讀 `data/quarterly.csv` → `freeze` → 印出 `ar_lags`、`bg_p` 和估計期係數

- [ ] **Step 1：寫會失敗的測試**
  - `test_freeze_uses_only_estimation_data`：把 2018Q1 以後的所有欄位設成 NaN，`freeze` 的結果跟原本完全一樣
  - `test_freeze_adds_lag_only_when_bg_rejects`：把 `bg_pvalue` 換成回傳 0.01 和 0.5 → `ar_lags` 分別是 2 和 1

- [ ] **Step 2：** 跑 → FAIL。

- [ ] **Step 3：** 實作。

- [ ] **Step 4：** 跑 → 通過。

- [ ] **Step 5：定案。**
  - 確認 Task 1–4 的程式都已 commit、測試全過，再跑 `uv run python run.py freeze`。
  - **Commit** `Freeze the specification before any post-2017 computation`，只含 `study/report.py`、`run.py`、`tests/test_report.py`、`results/spec.json`。
  - 這個 commit 之後才能開始 Task 6。

### Task 6：跑出結果和圖

**Files：** Modify `study/report.py`（加 `VARIANTS`、`build`、`write_json`）、`run.py`（加 `results`）；Create `study/figures.py`、`results/results.json`、`paper/fig1_path.svg`、`paper/fig2_data.svg`、`paper/fig3_errors.svg`（產生）；Test `tests/test_report.py`、`tests/test_figures.py`

**Interfaces — Consumes：** Task 4 的全部函式；`results/spec.json` 的 `ar_lags`

**Interfaces — Produces：**
- `VARIANTS`，全部用定案的 `ar_lags`：
  - `main`：`Spec()`
  - `core`：`inflation="core_yoy"`
  - `hamilton`：`gap="gap_hamilton"`
  - `overnight`：`rate="rate_on"`
  - `fed_fx`：`extra=("fedfunds", "ntd_yoy")`
  - `since_1998`：`est_start="1998Q1"`
- `results.json` 的鍵：
  - `meta`：`est`、`eval`、`n_boot`、`seed`、`ar_lags`、`bg_p`
  - `variants.{name}`：`coef`（名稱 → `b`、`se`、`p`）、`long_run`、`n`、`r2`、`sigma`、`rmsd`、`p`、`verdict`、`chow`、`episode`、`path`（`quarter`、`actual`、`median`、`lo`、`hi`）、`one_step`（`quarter`、`error`）
  - `mde`（只算 `main`）、`split_2020`、`probit`（`quarter`、`p_cut`、`p_hold`、`p_hike`、`actual`）
  - `series`：2002Q1–2026Q3 每季的 `quarter`、`rate`、`cpi_yoy`、`gap_hp`
  - 季用 `"2018Q1"` 這種字串；NaN 寫成 null
- `figures.path(results, out)`、`figures.data(results, out)`、`figures.errors(results, out)`：英文標籤；圖 1、2、3 的內容照 `DESIGN.md` 第 7 節
- `run.py results`：沒有 `results/spec.json` 就丟錯，並提示先跑 `freeze`

- [ ] **Step 1：寫會失敗的測試**
  - `test_every_variant_is_reported`：`variants` 的鍵正好是上面 6 個
  - `test_no_nan_in_json`
  - `test_results_refuse_without_spec`
  - `test_svg_is_deterministic`：同樣的輸入畫兩次，位元組相同（固定 `svg.hashsalt`，`metadata={"Date": None}`）

- [ ] **Step 2：** 跑 → FAIL。

- [ ] **Step 3：實作。** 先讀 dataviz skill 再畫圖。

- [ ] **Step 4：** 跑 → 通過。

- [ ] **Step 5：跑真實資料並 commit。**
  - `uv run python run.py results` → 印出每個變體的 `rmsd`、`p`、`verdict`，以及 `mde`、Chow、升息期誤差。
  - 再跑一次，`git status` 沒有變化。
  - **Commit** `Add results and figures`

- [ ] **Step 6：把主要結果告訴使用者，附上一句話結論的草稿，等確認。**
  - 草稿照 `DESIGN.md` 第 5 節的寫法：p < 0.05 才寫「偏離」；否則寫「沒有偵測到偏離」，並附 MDE。
  - 也要講升息期誤差和 Chow 的結果，以及穩健性檢查有沒有讓結論翻轉。

### Task 7：論文

**Files：** Create `paper/main.typ`、`paper/refs.bib`、`paper/taylor-rule-taiwan.pdf`（產生）；Modify `run.py`（不帶參數 = `results` 再編譯論文）；Test `tests/test_paper.py`

**Interfaces — Consumes：** `results/results.json`、三張 SVG

- [ ] **Step 1：查證事實和文獻，每一項都要打開原文。**
  - 背景要用的事實：
    - 兩任總裁的就任日期
    - 央行對 CPI 0%–2% 中期參考區間的說法
    - 2024 年調升存款準備率、加強信用管制的日期
    - IMF 對台灣貨幣政策架構的分類
  - 文獻至少要有：Taylor (1993)、Clarida–Galí–Gertler (2000)、Orphanides (2001)、Chow (1960)、Hodrick–Prescott (1997)、Hamilton (2018)、Breusch (1978)、Godfrey (1978)，再加上查得到原文的台灣央行反應函數研究。
  - 每一筆寫進 `refs.bib`，要有 `url` 或 `doi`；查不到原文的不收。

- [ ] **Step 2：寫會失敗的測試**
  - `test_every_reference_has_url_or_doi`
  - `test_no_result_numbers_typed_by_hand`：`main.typ` 裡帶小數點的數字只能是設定值（0.05、0.9、0.95、0.8 這類）；結果一律用 `json("/results/results.json")` 讀進來
  - `test_paper_compiles`：編譯到暫存資料夾，產生非空的 PDF

- [ ] **Step 3：寫 `main.typ`。**
  - 章節、圖 1–3、表 1–3 照 `DESIGN.md` 第 7 節。
  - 摘要和結論的措辭，用 Task 6 使用者確認過的版本。
  - 限制至少要寫：
    - 比較期只有 35 季、7 次調整。
    - 用的是修正後的 GDP。
    - 同時期有疫情、2022 年全球通膨、存款準備率和信用管制，差別不能全部歸給換總裁。
    - Hamilton 濾波的係數用了全期資料。
  - 平鋪直敘，不灌水。

- [ ] **Step 4：編譯並檢查。**
  - `run.py` 用 `typst.compile("paper/main.typ", output="paper/taylor-rule-taiwan.pdf", root=str(ROOT), timestamp=PDF_TIMESTAMP)`。
  - `uv run python run.py` → 產生 PDF。
  - 逐頁看 PDF：約 10 頁，圖表清楚、沒有溢出、沒有未定義的引用。用 Read 工具打開；打不開就用 `uv run --with pypdfium2` 轉成 PNG 再看。
  - `uv run pytest` → 通過。

- [ ] **Step 5：** 把 PDF 給使用者看，等確認。**Commit** `Add the paper`

### Task 8：收尾

- [ ] **Step 1：寫英文 `README.md`。** 內容：
  - 一句話結論、論文連結
  - 做法
  - 資料來源和授權：政府資料開放授權條款、FRED／聯準會；實際確認過再寫
  - 宣布日期表來自 1-1
  - 怎麼重跑：`uv sync`、`uv run python run.py`、`uv run pytest`
  - 檔案說明

- [ ] **Step 2：從頭重跑一次。**
  - 刪掉 `data/quarterly.csv`、`results/results.json`、`paper/*.svg`、`paper/*.pdf`；保留 `data/raw/` 和 `results/spec.json`。
  - 依序跑 `uv sync`、`uv run python run.py`、`uv run pytest`、`uv run pytest -m live` → 都成功，`git status` 沒有變化。

- [ ] **Step 3：** 檢查 repo 裡沒有個資（真實 email、使用者資料夾路徑）。**Commit** `Write the public README`

- [ ] **Step 4：問使用者公開的事。** 要不要公開、repo 名稱、論文上放什麼名字。提醒使用者：`DESIGN.md` 和 `PLAN.md` 裡寫到這是履歷作品。
