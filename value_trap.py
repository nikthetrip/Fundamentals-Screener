#!/usr/bin/env python3
"""
value_trap.py — Il titolo e' a buon prezzo o c'e' un motivo? Logica pura.

Sei segnali con soglie ASSOLUTE (non percentili): un debito alto resta alto
anche se tutto il settore e' indebitato. Ogni segnale vale True (scattato),
False (controllato e a posto) o None (non controllabile: dato mancante o
metrica senza senso per quel tipo di azienda). None non e' mai "a posto".

Le soglie sono scelte di buon senso, NON testate sui rendimenti.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

CHEAP_VALUE = 7.0       # il giudizio si applica da questo punteggio Value in su
RED_FROM = 3            # segnali per "possibile value trap"
MIN_FOR_GREEN = 5       # controlli necessari per poter dire "basso rischio"
FINANCIALS = "Financial Services"

HIGH = "🔴 Possible trap"
WATCH = "🟡 Check"
LOW = "🟢 Low"
PARTIAL = "⚪ Partial check"


@dataclass(frozen=True)
class Signal:
    key: str
    name: str           # come appare in tabella
    rule: str           # quando scatta
    meaning: str        # cosa puo' indicare
    check: str          # cosa andare a guardare


SIGNALS = [
    Signal("revenue_down", "Revenue falling", "3-year revenue CAGR below 0%",
           "The business may be shrinking.",
           "Is it a lost market, a disposal or a cycle? Look at revenue by segment."),
    Signal("fcf_down", "Cash flow falling", "3-year free cash flow CAGR below 0%",
           "Less cash is being generated.",
           "Is capex temporarily high, or is operating cash flow itself dropping?"),
    Signal("cash_gap", "Profit not backed by cash", "Operating cash flow below net income",
           "Reported profit is not turning into money.",
           "Receivables, inventory and one-off gains in the latest 10-K / 10-Q."),
    Signal("high_debt", "High debt", "Net debt above 3× operating profit (EBIT)",
           "Little room for mistakes or higher rates.",
           "Debt maturities, interest cost and covenants."),
    Signal("peak_earnings", "Peak earnings", "EPS more than 50% above its 3-year average",
           "The low P/E may rest on profit that will not last.",
           "Is the industry cyclical? What happened to margins in past downturns?"),
    Signal("price_falling", "Price falling", "12-month price return below −15%",
           "The market may be seeing a problem.",
           "News, guidance cuts and the last earnings reports."),
]
BY_KEY = {s.key: s for s in SIGNALS}


def _v(row, key) -> float | None:
    x = pd.to_numeric(row.get(key), errors="coerce")
    return None if pd.isna(x) else float(x)


def evaluate(row) -> dict[str, tuple[bool | None, str]]:
    """Per ogni segnale: (scattato / a posto / None, valore leggibile)."""
    fin = row.get("sector") == FINANCIALS
    na_fin = (None, "not applied to financials")
    missing = (None, "no data")
    out: dict[str, tuple[bool | None, str]] = {}

    g = _v(row, "cagr_revenue_3y")
    out["revenue_down"] = missing if g is None else (g < 0, f"{g:+.1f}% a year")

    g = _v(row, "cagr_fcf_3y")
    out["fcf_down"] = na_fin if fin else (
        missing if g is None else (g < 0, f"{g:+.1f}% a year"))

    ocf, ni = _v(row, "ocf_ttm"), _v(row, "net_income_ttm")
    if fin:
        out["cash_gap"] = na_fin
    elif ocf is None or ni is None:
        out["cash_gap"] = missing
    elif ni <= 0:
        out["cash_gap"] = (None, "no profit to compare")
    else:
        out["cash_gap"] = (ocf < ni, f"cash flow is {ocf / ni:.2f}× net income")

    nd, ebit = _v(row, "net_debt"), _v(row, "ebit_ttm")
    if fin:
        out["high_debt"] = na_fin
    elif nd is not None and nd <= 0:
        out["high_debt"] = (False, "more cash than debt")
    elif nd is None or ebit is None:
        out["high_debt"] = missing
    elif ebit <= 0:
        out["high_debt"] = (True, "debt with no operating profit")
    else:
        out["high_debt"] = (nd / ebit > 3, f"{nd / ebit:.1f}× EBIT")

    gap, eps = _v(row, "eps_vs_normalized_pct"), _v(row, "eps_ttm")
    if eps is not None and eps <= 0:
        out["peak_earnings"] = (None, "company is loss-making")
    elif gap is None:
        out["peak_earnings"] = missing
    else:
        out["peak_earnings"] = (gap > 50, f"{gap:+.0f}% vs 3-year average")

    ret = _v(row, "ret_12m_pct")
    out["price_falling"] = missing if ret is None else (ret < -15, f"{ret:+.0f}%")
    return out


def verdict(result: dict) -> tuple[str, list[str], int]:
    """(livello, chiavi scattate, numero di controlli fatti)."""
    flagged = [k for k, (state, _) in result.items() if state is True]
    checked = sum(state is not None for state, _ in result.values())
    if len(flagged) >= RED_FROM:
        level = HIGH
    elif flagged:
        level = WATCH
    elif checked >= MIN_FOR_GREEN:
        level = LOW
    else:
        level = PARTIAL
    return level, flagged, checked


def add_columns(scored: pd.DataFrame) -> pd.DataFrame:
    """
    Aggiunge 'trap_risk' e 'trap_signs' ai soli titoli che sembrano economici.
    Per gli altri restano vuote: la domanda "e' una trappola?" non si pone.
    """
    df = scored.copy()
    risk, signs = [], []
    for _, row in df.iterrows():
        if not (pd.notna(row["Value"]) and row["Value"] >= CHEAP_VALUE):
            risk.append(None)
            signs.append(None)
            continue
        level, flagged, _n = verdict(evaluate(row))
        risk.append(level)
        signs.append(", ".join(BY_KEY[k].name for k in flagged) or None)
    df["trap_risk"], df["trap_signs"] = risk, signs
    return df
