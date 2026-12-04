#!/usr/bin/env python3
"""Test offline dei punteggi dello Screener rapido."""
import numpy as np
import pandas as pd

import scores
import value_trap


def _fund(n=12, **override):
    base = {
        "ticker": [f"T{i}" for i in range(n)], "sector": ["Technology"] * n,
        "pe_ratio": np.linspace(10, 40, n), "ev_to_ebit": np.linspace(8, 30, n),
        "discount_vs_peg_pct": np.linspace(-40, 60, n),
        "fcf_yield_pct": np.linspace(8, 1, n), "price_to_book": [3.0] * n,
        "roe_pct": np.linspace(5, 40, n), "operating_margin_pct": np.linspace(5, 40, n),
        "net_margin_pct": np.linspace(3, 30, n), "earning_power_pct": np.linspace(3, 25, n),
        "equity": [100.0] * n, "cagr_revenue_5y": np.linspace(0, 20, n),
        "growth_5y_cagr": np.linspace(0, 20, n), "cagr_fcf_5y": np.linspace(0, 20, n),
        "ebit_ttm": [50.0] * n, "net_debt": [100.0] * n,
        "net_debt_to_ebit": np.linspace(0, 5, n), "interest_expense_ttm": [5.0] * n,
        "equity_ratio_pct": np.linspace(20, 70, n),
    }
    base.update(override)
    return pd.DataFrame(base)


def test_range_and_direction():
    d = scores.compute(_fund())
    for c in ["Value", "Quality", "Growth", "Strength"]:
        assert d[c].between(0, 10).all()
    assert d["Value"].iloc[0] > d["Value"].iloc[-1]
    assert d["Quality"].iloc[-1] > d["Quality"].iloc[0]


def test_negative_multiple_is_worst_not_cheapest():
    pe = list(np.linspace(10, 40, 12)); pe[5] = -3.0
    ev = list(np.linspace(8, 30, 12)); ev[5] = -3.0
    ref = scores.compute(_fund())
    d = scores.compute(_fund(pe_ratio=pe, ev_to_ebit=ev))
    assert d["Value"].iloc[5] < ref["Value"].iloc[5]


def test_missing_is_not_zero_and_total_needs_four_pillars():
    nan = [np.nan] * 12
    d = scores.compute(_fund(cagr_revenue_5y=nan, growth_5y_cagr=nan, cagr_fcf_5y=nan))
    assert d["Growth"].isna().all()
    assert d["Score"].isna().all()   # senza momentum restano tre pilastri


def test_financials_get_strength_from_equity_only():
    d = scores.compute(_fund(sector=["Financial Services"] * 12))
    assert d["Strength"].notna().all()


def test_loss_with_blank_pe_is_penalised():
    pe = list(np.linspace(10, 40, 12)); pe[0] = np.nan
    eps = [2.0] * 12
    blank = scores.compute(_fund(pe_ratio=pe, eps_ttm=eps))
    eps[0] = -1.0
    loss = scores.compute(_fund(pe_ratio=pe, eps_ttm=eps))
    assert loss["Value"].iloc[0] < blank["Value"].iloc[0]


def test_momentum_ignores_gaps():
    h = pd.DataFrame({"ticker": ["A"] * 3 + ["B"] * 2,
                      "date": ["2025-01-02", "2025-07-01", "2026-01-02",
                               "2020-01-03", "2026-01-02"],
                      "price": [100, 110, 121, 10, 20]})
    m = scores.momentum(h)
    assert round(m.loc["A", "ret_6m_pct"], 1) == 10.0
    assert round(m.loc["A", "ret_12m_pct"], 1) == 21.0
    assert np.isnan(m.loc["B", "ret_12m_pct"])


def test_normalized_eps_counts_each_filing_once():
    # tre depositi: l'ultimo resta in vigore per molte piu' righe degli altri
    h = pd.DataFrame({
        "eps_date": ["2024-03-31", "2024-06-30"] + ["2024-09-30"] * 40,
        "eps": [1.0, 2.0] + [9.0] * 40})
    out = scores.normalized_eps_history(h)
    assert out.iloc[0] == 1.0
    assert out.iloc[-1] == 2.0


def test_presets_run():
    d = scores.compute(_fund())
    d["lynch_confidence"] = "high"; d["dividend_yield"] = 4.0
    d = value_trap.add_columns(d)
    for name in scores.PRESETS:
        scores.apply_preset(d, name)


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
