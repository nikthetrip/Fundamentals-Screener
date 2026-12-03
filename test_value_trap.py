#!/usr/bin/env python3
"""Test offline dei segnali value trap."""
import numpy as np
import pandas as pd

import value_trap as vt

GOOD = {"sector": "Technology", "cagr_revenue_3y": 5.0, "cagr_fcf_3y": 5.0,
        "ocf_ttm": 120.0, "net_income_ttm": 100.0, "net_debt": 100.0,
        "ebit_ttm": 100.0, "eps_vs_normalized_pct": 10.0, "eps_ttm": 2.0,
        "ret_12m_pct": 8.0}


def _verdict(**change):
    return vt.verdict(vt.evaluate(pd.Series({**GOOD, **change})))


def test_clean_company_is_low():
    assert _verdict() == (vt.LOW, [], 6)


def test_levels():
    assert _verdict(cagr_revenue_3y=-1)[0] == vt.WATCH
    level, flagged, _ = _verdict(cagr_revenue_3y=-1, net_debt=400, ret_12m_pct=-30)
    assert level == vt.HIGH and len(flagged) == 3


def test_thresholds_are_strict():
    assert _verdict(net_debt=300, eps_vs_normalized_pct=50, ret_12m_pct=-15,
                    cagr_revenue_3y=0, ocf_ttm=100)[1] == []


def test_missing_data_never_reads_as_safe():
    level, _, checked = _verdict(cagr_revenue_3y=np.nan, cagr_fcf_3y=np.nan)
    assert level == vt.PARTIAL and checked == 4
    assert _verdict(sector=vt.FINANCIALS)[0] == vt.PARTIAL


def test_debt_edge_cases():
    assert "high_debt" in _verdict(ebit_ttm=-10)[1]
    assert "high_debt" not in _verdict(net_debt=-50, ebit_ttm=-10)[1]


def test_only_cheap_stocks_are_judged():
    d = pd.DataFrame([{**GOOD, "Value": 8.0}, {**GOOD, "Value": 5.0},
                      {**GOOD, "Value": np.nan}])
    out = vt.add_columns(d)
    assert out["trap_risk"].iloc[0] == vt.LOW
    assert out["trap_risk"].iloc[1:].isna().all()


if __name__ == "__main__":
    for k, v in list(globals().items()):
        if k.startswith("test_"):
            v(); print("ok", k)
