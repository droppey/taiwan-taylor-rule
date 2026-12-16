"""Every period, parameter, address and query the study uses, in one place."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = DATA / "raw"
RESULTS = ROOT / "results"
PAPER = ROOT / "paper"

# Periods (DESIGN.md §2, §5)
FIRST_Q = "1996Q1"            # the quarterly file starts here so 1998Q1 has lagged year-on-year rates
GDP_START = "1982Q1"          # first quarter of the official real GDP table
EST = ("2002Q1", "2017Q4")    # estimation period: 64 quarters
EVAL = ("2018Q1", "2026Q3")   # comparison period: 35 quarters
LONG_START = "1998Q1"         # robustness: estimate from 1998
SPLIT_B = "2020Q1"            # supplement B: break test
HIKES = ("2022Q1", "2024Q1")  # hike episode

# Filters and model
HP_LAMBDA = 1600
HP_MIN_OBS = 40               # the one-sided HP gap starts once 10 years of GDP exist
HAMILTON_H = 8
HAMILTON_P = 4
BG_LAGS = 4

# Inference
N_BOOT = 5000
SEED = 20261216
ALPHA = 0.05
BAND = (0.05, 0.95)
EPISODE_BAND = (0.025, 0.975)
POWER = 0.8
MDE_STEP = 0.05
MDE_MAX = 2.0
SIZE_SETS = 400               # calibrated check of the main test's false-positive rate
SIZE_DRAWS = 500

# Paper
PDF_TIMESTAMP = 1797379200    # 2026-12-16 00:00 UTC, so the PDF bytes do not change between runs

# Sources
CBC_URL = "https://www.cbc.gov.tw/tw/lp-640-1-1-60.html"
CBC_API = "https://cpx.cbc.gov.tw/API/DataAPI/Get"
DGBAS = "https://nstatdb.dgbas.gov.tw/dgbasAll/webMain.aspx"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv"

DISCOUNT = ("EG2AM01", "重貼現率")                    # month-end discount rate
OVERNIGHT = ("EG37M01", "隔夜-加權平均")               # overnight call rate, monthly average
NTD_USD = ("BP01M01", "新台幣NTD/USD")                # NT$ per US$, monthly average
CPI_YOY_OFFICIAL = ("EF07M01", "消費者物價指數年增率")  # only to check our own CPI arithmetic
CPI_QUERY = ("A030601015", "1+3...M", "1996-01", "2026-09")    # CPI and core CPI, not seasonally adjusted
GDP_QUERY = ("A018102030", "1.2.1.Q", "1982-01", "2026-09")    # real GDP, seasonally adjusted, chained 2021
GROWTH_QUERY = ("A018101010", "3...Q", "2019-01", "2023-12")   # official growth rate, only to check GDP
FEDFUNDS = "FEDFUNDS"
