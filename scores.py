#!/usr/bin/env python3
"""
scores.py — Punteggi 0-10 per lo Screener rapido. Logica pura, niente Streamlit.

Ogni pilastro e' la media dei PERCENTILI delle sue metriche, riportata a 0-10:
10 = fra i migliori del dataset, 5 = nella mediana. Qualita' e solidita' si
confrontano dentro il SETTORE (margini e leva di una banca non si misurano
contro quelli di un software), il resto contro tutto il dataset.

Regole:
  * un dato mancante non vale zero: la metrica si salta;
  * un multiplo negativo (utile o EBIT in perdita) e' il PEGGIORE, non il piu'
    economico;
  * un pilastro con meno di due metriche (una per il momentum) resta vuoto;
  * il totale richiede almeno quattro pilastri su cinque.

Va calcolato sull'INTERO dataset, prima di qualunque filtro, altrimenti il voto
di un titolo cambierebbe a seconda di cosa gli sta accanto in tabella.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import edgar_logic
import value_trap

PILLARS = ["Value", "Quality", "Growth", "Strength", "Momentum"]
MIN_SECTOR = 10
FINANCIALS = "Financial Services"


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df.columns:
        return pd.Series(np.nan, index=df.index, dtype=float)
    return pd.to_numeric(df[col], errors="coerce").replace([np.inf, -np.inf], np.nan)


def _pct(s: pd.Series, higher_is_better: bool = True,
         group: pd.Series | None = None) -> pd.Series:
    """Percentile 0-1 (0 = peggiore). Con `group`, dentro il gruppo se ampio."""
    def rank(x: pd.Series) -> pd.Series:
        n = x.notna().sum()
        if n < 2:
            return pd.Series(np.nan, index=x.index)
        return (x.rank(ascending=higher_is_better) - 1) / (n - 1)

    out = rank(s)
    if group is not None:
        for _, idx in s.groupby(group).groups.items():
            if s.loc[idx].notna().sum() >= MIN_SECTOR:
                out.loc[idx] = rank(s.loc[idx])
    return out


def _worst_if_negative(s: pd.Series) -> pd.Series:
    """Per i multipli 'piu' basso e' meglio': <= 0 diventa il peggiore."""
    return s.mask(s <= 0, np.inf)


def _pillar(parts: list[pd.Series], min_n: int = 2) -> pd.Series:
    m = pd.concat(parts, axis=1)
    return (m.mean(axis=1) * 10).where(m.notna().sum(axis=1) >= min_n).round(1)


def momentum(history: pd.DataFrame) -> pd.DataFrame:
    """Rendimento a 6 e 12 mesi (%) per ticker, dalla storia dei prezzi."""
    h = history[["ticker", "date", "price"]].dropna().copy()
    h["date"] = pd.to_datetime(h["date"])
    h = h.sort_values("date")
    last = h.groupby("ticker").tail(1)
    out = last.set_index("ticker")[[]].copy()
    for months in (6, 12):
        target = last[["ticker", "date", "price"]].copy()
        target["cut"] = target["date"] - pd.DateOffset(months=months)
        past = pd.merge_asof(
            target.sort_values("cut"),
            h.rename(columns={"date": "past_date", "price": "past_price"}),
            left_on="cut", right_on="past_date", by="ticker",
            # senza tolleranza un buco nella serie darebbe un "6 mesi" di anni
            tolerance=pd.Timedelta(days=21),
        ).set_index("ticker")
        out[f"ret_{months}m_pct"] = (past["price"] / past["past_price"] - 1) * 100
    return out


def compute(fund: pd.DataFrame, history: pd.DataFrame | None = None) -> pd.DataFrame:
    """Copia di `fund` con i cinque pilastri, 'Score' e i rendimenti."""
    df = fund.copy()
    sector = df["sector"] if "sector" in df.columns else None
    fin = (sector == FINANCIALS) if sector is not None else pd.Series(False, index=df.index)

    if history is not None:
        mom = momentum(history)
        for c in mom.columns:
            df[c] = df["ticker"].map(mom[c])

    # --- valutazione ------------------------------------------------------
    pe = _worst_if_negative(_num(df, "pe_ratio"))
    # in perdita il dataset lascia il P/E VUOTO, non negativo
    pe = pe.mask(_num(df, "eps_ttm") <= 0, np.inf)
    # EV/EBIT e FCF non significano nulla per banche e assicurazioni
    ev_ebit = _worst_if_negative(_num(df, "ev_to_ebit")).mask(fin)
    df["Value"] = _pillar([
        _pct(_num(df, "discount_vs_peg_pct"), False),
        _pct(pe, False),
        _pct(ev_ebit, False),
        _pct(_num(df, "fcf_yield_pct").mask(fin)),
        _pct(_worst_if_negative(_num(df, "price_to_book")).where(fin), False),
    ])

    # --- qualita' ---------------------------------------------------------
    # con patrimonio negativo il ROE cambia di segno e non si legge
    roe = _num(df, "roe_pct").mask(_num(df, "equity") <= 0)
    df["Quality"] = _pillar([
        _pct(roe, group=sector),
        _pct(_num(df, "operating_margin_pct"), group=sector),
        _pct(_num(df, "net_margin_pct"), group=sector),
        _pct(_num(df, "earning_power_pct"), group=sector),
    ])

    # --- crescita ---------------------------------------------------------
    df["Growth"] = _pillar([
        _pct(_num(df, "cagr_revenue_5y")),
        _pct(_num(df, "growth_5y_cagr")),
        _pct(_num(df, "cagr_fcf_5y").mask(fin)),
    ])

    # --- solidita' --------------------------------------------------------
    ebit, nd = _num(df, "ebit_ttm"), _num(df, "net_debt")
    lev = _num(df, "net_debt_to_ebit")
    lev = lev.mask((ebit <= 0) & (nd > 0), np.inf)   # debito senza utile: peggio
    lev = lev.mask((ebit <= 0) & (nd <= 0), 0.0)     # cassa netta: non e' leva
    interest = _num(df, "interest_expense_ttm")
    cover = ebit / interest.where(interest > 0)
    df["Strength"] = _pillar([
        _pct(lev.mask(fin), False, group=sector),
        _pct(cover.mask(fin), group=sector),
        _pct(_num(df, "equity_ratio_pct"), group=sector),
    ], min_n=1)
    # una sola metrica basta solo per i finanziari, che le altre non le hanno
    n_strength = (lev.notna().astype(int) + cover.notna().astype(int)
                  + _num(df, "equity_ratio_pct").notna().astype(int))
    df.loc[~fin & (n_strength < 2), "Strength"] = np.nan

    # --- momentum ---------------------------------------------------------
    df["Momentum"] = _pillar([_pct(_num(df, "ret_6m_pct")),
                              _pct(_num(df, "ret_12m_pct"))], min_n=1)

    p = df[PILLARS]
    df["Score"] = p.mean(axis=1).where(p.notna().sum(axis=1) >= 4).round(1)
    return df


def normalized_eps_history(h: pd.DataFrame) -> pd.Series:
    """
    EPS normalizzato riga per riga, per UN ticker: mediana dei dati depositati
    nei 3 anni che finiscono all'ultimo deposito noto a quella data.
    """
    when = pd.to_datetime(h["eps_date"], errors="coerce")
    points = (pd.DataFrame({"when": when, "eps": h["eps"]}).dropna()
              .drop_duplicates("when", keep="last").sort_values("when"))
    series = [(w.date(), float(v)) for w, v in zip(points["when"], points["eps"])]
    by_date = {points["when"].iloc[i]: edgar_logic.normalized_eps(series[:i + 1])
               for i in range(len(series))}
    return pd.to_numeric(when.map(by_date), errors="coerce")


# --- filtri pronti ----------------------------------------------------------
# nome -> (spiegazione in una riga, maschera)
PRESETS = {
    "All": ("Every company, best score first.",
            lambda d: pd.Series(True, index=d.index)),
    "Cheap, no red flags": (
        "Value ≥ 7 and no value trap warning (at least 5 of 6 signs checked).",
        lambda d: d["trap_risk"] == value_trap.LOW),
    "Quality at a fair price": (
        "Quality ≥ 7 and Value ≥ 5.",
        lambda d: (d["Quality"] >= 7) & (d["Value"] >= 5)),
    "Below Lynch fair value": (
        "Price at least 20% under the category fair value, confidence not low.",
        lambda d: (_num(d, "discount_vs_peg_pct") <= -20)
        & (d["lynch_confidence"] != "low")),
    "Compounders": (
        "Growth ≥ 7 and Quality ≥ 7.",
        lambda d: (d["Growth"] >= 7) & (d["Quality"] >= 7)),
    "Strong balance sheet": (
        "Strength ≥ 7 and Quality ≥ 5.",
        lambda d: (d["Strength"] >= 7) & (d["Quality"] >= 5)),
    "Dividend": (
        "Yield ≥ 3% and Strength ≥ 5.",
        lambda d: (_num(d, "dividend_yield") >= 3) & (d["Strength"] >= 5)),
}


def apply_preset(df: pd.DataFrame, name: str) -> pd.DataFrame:
    return df[PRESETS[name][1](df).fillna(False)].sort_values(
        "Score", ascending=False, na_position="last")
