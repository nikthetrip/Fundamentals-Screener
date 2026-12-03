#!/usr/bin/env python3
"""
quick_view.py — Lo Screener rapido: un filtro pronto, tre menu, una tabella.

La griglia dettagliata resta nella vista "Screener"; qui c'e' solo quello che
si legge in pochi secondi.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

import help_view
import scores
import value_trap


@st.cache_data(show_spinner=False)
def _scored(fund: pd.DataFrame, history: pd.DataFrame) -> pd.DataFrame:
    return value_trap.add_columns(scores.compute(fund, history))


def trap_box(ticker: str, fund: pd.DataFrame, history: pd.DataFrame) -> None:
    """Riquadro value trap della pagina di dettaglio, con gli stessi punteggi."""
    d = _scored(fund, history)
    row = d[d["ticker"] == ticker]
    if not row.empty:
        help_view.trap_box(row.iloc[0])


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

    show = f[["ticker", "company", "Score", "trap_risk", *scores.PILLARS,
              "current_price", "discount_vs_peg_pct", "pe_ratio",
              "fcf_yield_pct", "fcf_growth_yoy_pct", "trap_signs"]].copy()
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
            "trap_risk": st.column_config.TextColumn(
                "Trap risk",
                help="Only for cheap stocks (Value 7 or more). See How the scores work."),
            "trap_signs": st.column_config.TextColumn(
                "Warning signs", width="large"),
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

    help_view.render()

    rows = sel.selection.rows
    return str(f.iloc[rows[0]]["ticker"]) if rows else None
