#!/usr/bin/env python3
"""
quick_view.py — Lo Screener rapido: un filtro pronto, tre menu, una tabella.

La griglia dettagliata resta nella vista "Screener"; qui c'e' solo quello che
si legge in pochi secondi.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import scores


# Va tenuto allineato a scores.py: se cambia una metrica, cambia anche qui.
HOW_IT_WORKS = """
#### How to read a score

Every score goes from **0 to 10** and is a **ranking, not a grade**. For each
metric the app ranks the companies: the best gets 10, the median about 5, the
worst 0. A pillar is the simple average of its metrics.

*Example: Value 8 means the company ranks well above most others on the
valuation metrics. It does not mean the stock is 80% cheap.*

Green bar = upper half, red bar = lower half.

---

#### Value: how cheap is the price?
Compared with **all companies**. Needs at least 2 metrics.

| Metric | What it asks | Better when |
|---|---|---|
| Price vs Lynch fair value | How far is the price from the category fair value? | Lower (further below) |
| P/E | Price paid for 1 dollar of yearly earnings | Lower |
| EV/EBIT | Like P/E, but counting debt and cash, on operating profit | Lower |
| FCF yield | Free cash flow as a % of market cap | Higher |
| P/B *(financials only)* | Price compared with book value | Lower |

A company with losses ranks **worst** on the earnings multiples, not cheapest.

#### Quality: how profitable is the business?
Compared with its **own sector**. Needs at least 2 metrics.

| Metric | What it asks | Better when |
|---|---|---|
| ROE | Net profit on shareholders' money | Higher |
| Operating margin | Operating profit left from 1 dollar of sales | Higher |
| Net margin | Final profit left from 1 dollar of sales | Higher |
| Earning power | Operating profit on total assets | Higher |

ROE is ignored when shareholders' equity is negative.

#### Growth: is the company getting bigger?
Compared with **all companies**, over about 5 years. Needs at least 2 metrics.

| Metric | What it asks | Better when |
|---|---|---|
| Revenue growth | Yearly growth of sales (5-year CAGR) | Higher |
| EPS growth | Yearly growth of earnings per share (5-year trend where available, otherwise a fallback measure) | Higher |
| FCF growth | Yearly growth of free cash flow (5-year CAGR) | Higher |

This is **not** the *FCF growth YoY* column, which covers one year only.

#### Strength: can the balance sheet take a hit?
Compared with its **own sector**. Needs at least 2 metrics.

| Metric | What it asks | Better when |
|---|---|---|
| Net debt / EBIT | Years of operating profit needed to repay debt net of cash | Lower |
| Interest cover | How many times operating profit pays the interest bill | Higher |
| Equity ratio | Share of assets funded by shareholders, not by debt | Higher |

Debt with no operating profit ranks worst. Financials use the equity ratio only.

#### Momentum: how has the price been moving?
Compared with **all companies**.

| Metric | What it asks | Better when |
|---|---|---|
| 6-month return | Price change over the last 6 months | Higher |
| 12-month return | Price change over the last 12 months | Higher |

It looks only at price, not at the business.

---

#### Score (total)
The simple average of the five pillars, all with the same weight. It needs at
least 4 pillars.

#### Before you rely on it
- **Blank** means not enough data. It does not mean zero.
- A sector with fewer than 10 companies with data is compared with all companies.
- **Financials** (the whole *Financial Services* sector) skip EV/EBIT, FCF
  metrics and debt ratios in the scores.
- **Cyclical companies** at peak earnings can look both cheap and high quality.
- Scores are calculated on the full dataset, so filters do not change them.
- They have **not been backtested** and say nothing about future returns.
"""


@st.cache_data(show_spinner=False)
def _scored(fund: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    return scores.compute(fund, history)


def render(fund: pd.DataFrame, history: pd.DataFrame) -> str | None:
    """Disegna la vista e restituisce il ticker cliccato, se c'e'."""
    d = _scored(fund, history)

    preset = st.pills("Preset", list(scores.PRESETS), default="All",
                      key="quick_preset", label_visibility="collapsed") or "All"
    c1, c2, c3 = st.columns([2, 2, 1])
    sectors = c1.multiselect("Sector", sorted(d["sector"].dropna().unique()),
                             key="quick_sector", placeholder="All sectors")
    search = c2.text_input("Search", key="quick_search",
                           placeholder="Ticker or company")
    min_score = c3.number_input("Min score", 0.0, 10.0, step=0.5, key="quick_min")

    f = scores.apply_preset(d, preset)
    if sectors:
        f = f[f["sector"].isin(sectors)]
    if search:
        q = search.strip()
        f = f[f["ticker"].str.contains(q, case=False, regex=False)
              | f["company"].str.contains(q, case=False, regex=False, na=False)]
    if min_score > 0:
        f = f[f["Score"] >= min_score]
    f = f.reset_index(drop=True)

    st.caption(f"**{len(f)} companies** · {scores.PRESETS[preset][0]} "
               "Click the box on the left of a row to open its details.")
    if f.empty:
        st.info("No company matches. Loosen a filter.")
        return None

    show = f[["ticker", "company", "Score", *scores.PILLARS,
              "current_price", "discount_vs_peg_pct", "pe_ratio",
              "fcf_yield_pct", "fcf_growth_yoy_pct"]].copy()
    # per banche e assicurazioni il free cash flow non significa nulla (e il
    # punteggio infatti lo salta): cella vuota invece di un numero fuorviante
    industry = f["industry"].fillna("")
    no_fcf = (industry.str.startswith(("Banks", "Insurance"))
              & (industry != "Insurance Brokers"))
    show.loc[no_fcf,
             ["fcf_yield_pct", "fcf_growth_yoy_pct"]] = None
    bar = lambda label, tip: st.column_config.ProgressColumn(  # noqa: E731
        label, help=tip, min_value=0, max_value=10, format="%.1f", width="small",
        color="auto")
    sel = st.dataframe(
        show, hide_index=True, width="stretch", height=560,
        on_select="rerun", selection_mode="single-row", placeholder="—",
        # la chiave cambia coi filtri: la selezione e' un NUMERO DI RIGA e
        # resterebbe appesa a un altro titolo
        key=f"quick_{preset}_{sectors}_{search}_{min_score}",
        column_config={
            "ticker": st.column_config.TextColumn("Ticker", pinned=True),
            "company": st.column_config.TextColumn("Company", width="medium"),
            "Score": bar("Score", "Average of the five pillars."),
            "Value": bar("Value", "Discount to fair value, P/E, EV/EBIT, FCF yield."),
            "Quality": bar("Quality", "ROE, margins, earning power, vs own sector."),
            "Growth": bar("Growth", "5-year growth of revenue, EPS, free cash flow."),
            "Strength": bar("Strength", "Leverage, interest cover, equity ratio, vs own sector."),
            "Momentum": bar("Momentum", "6 and 12 month price return."),
            "current_price": st.column_config.NumberColumn("Price", format="$%.2f"),
            "discount_vs_peg_pct": st.column_config.NumberColumn(
                "vs Fair Value", format="%+.0f%%",
                help="Lynch category fair value. Negative = price below it."),
            "pe_ratio": st.column_config.NumberColumn("P/E", format="%.1f"),
            "fcf_yield_pct": st.column_config.NumberColumn(
                "FCF yield", format="%.1f%%",
                help="Free cash flow / market cap. Not shown for banks and insurers."),
            "fcf_growth_yoy_pct": st.column_config.NumberColumn(
                "FCF growth YoY", format="%+.1f%%",
                help="Free cash flow growth year on year. Not shown for banks and insurers."),
        })

    with st.expander("How the scores work"):
        st.markdown(HOW_IT_WORKS)

    rows = sel.selection.rows
    return str(f.iloc[rows[0]]["ticker"]) if rows else None
