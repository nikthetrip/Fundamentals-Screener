#!/usr/bin/env python3
"""
help_view.py — Le spiegazioni dei punteggi e del value trap.

Una scheda per argomento invece di una pagina sola: si legge quello che serve.
Va tenuto allineato a scores.py e value_trap.py.
"""

from __future__ import annotations

import streamlit as st

import value_trap as vt

# nome -> (domanda, confronto, minimo, [(metrica, significato, meglio se)], note)
PILLAR_HELP = {
    "Value": (
        "How cheap is the price?", "All companies", "2 metrics",
        [("Price vs Lynch fair value", "Distance from the category fair value", "⬇️ Lower"),
         ("P/E", "Price paid for 1 dollar of earnings", "⬇️ Lower"),
         ("EV/EBIT", "Like P/E, but counting debt and cash", "⬇️ Lower"),
         ("FCF yield", "Free cash flow as % of market cap", "⬆️ Higher"),
         ("P/B (financials only)", "Price compared with book value", "⬇️ Lower")],
        "A company with losses ranks **worst** on earnings multiples, not cheapest."),
    "Quality": (
        "How profitable is the business?", "Its own sector", "2 metrics",
        [("ROE", "Net profit on shareholders' money", "⬆️ Higher"),
         ("Operating margin", "Operating profit per dollar of sales", "⬆️ Higher"),
         ("Net margin", "Final profit per dollar of sales", "⬆️ Higher"),
         ("Earning power", "Operating profit on total assets", "⬆️ Higher")],
        "ROE is ignored when shareholders' equity is negative."),
    "Growth": (
        "Is the company getting bigger?", "All companies", "2 metrics",
        [("Revenue growth", "Sales, 5-year CAGR", "⬆️ Higher"),
         ("EPS growth", "Earnings per share, 5-year trend or fallback", "⬆️ Higher"),
         ("FCF growth", "Free cash flow, 5-year CAGR", "⬆️ Higher")],
        "Not the same as the *FCF growth YoY* column, which covers one year."),
    "Strength": (
        "Can the balance sheet take a hit?", "Its own sector",
        "2 metrics (1 for financials)",
        [("Net debt / EBIT", "Years of operating profit to repay net debt", "⬇️ Lower"),
         ("Interest cover", "Times operating profit pays the interest", "⬆️ Higher"),
         ("Equity ratio", "Assets funded by shareholders", "⬆️ Higher")],
        "Debt with no operating profit ranks worst. Financials use the equity ratio only."),
    "Momentum": (
        "How has the price been moving?", "All companies", "1 metric",
        [("6-month return", "Price change over 6 months", "⬆️ Higher"),
         ("12-month return", "Price change over 12 months", "⬆️ Higher")],
        "It looks only at the price, not at the business."),
}


def _table(header: list[str], rows: list[tuple]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(lines)


def _basics() -> None:
    st.markdown("##### A score is a ranking, not a grade")
    a, b, c = st.columns(3)
    for col, big, text in ((a, "10", "Best in its comparison group"),
                           (b, "5", "Middle of the group"),
                           (c, "0", "Worst in the group")):
        with col.container(border=True):
            st.markdown(f"### {big}\n{text}")
    st.markdown(
        "🟢 **Green bar:** upper half  \n🔴 **Red bar:** lower half  \n"
        "**—** Not enough data (it does not mean zero)")
    st.markdown("##### Who is compared with whom")
    st.markdown(_table(["Score", "Compared with"], [
        ("Value, Growth, Momentum", "All companies"),
        ("Quality, Strength", "Companies in the same sector¹"),
        ("**Score** (total)", "Average of the five, equal weight, at least 4 needed")]))
    st.caption("¹ A sector with fewer than 10 companies with data is compared with all.")
    st.info("Scores are relative: they can change because **other companies** "
            "moved. They are not backtested and say nothing about future returns.")


def _pillar(name: str) -> None:
    question, group, minimum, rows, note = PILLAR_HELP[name]
    st.markdown(f"##### {question}")
    a, b = st.columns(2)
    a.markdown(f"**Compared with**  \n{group}")
    b.markdown(f"**Needs at least**  \n{minimum}")
    st.markdown(_table(["Metric", "What it measures", "Better"], rows))
    st.caption(note)
    if name in ("Value", "Growth"):
        st.caption("Financials (whole *Financial Services* sector) skip EV/EBIT "
                   "and free cash flow metrics.")


def _trap() -> None:
    st.markdown("##### Cheap, or cheap for a reason?")
    st.markdown(
        "A **value trap** is a stock that looks inexpensive but stays so, or "
        "falls further, because the business is getting worse.")
    st.markdown("**Step 1.** Only stocks that look cheap are judged: "
                f"**Value ≥ {vt.CHEAP_VALUE:.0f}**.")
    st.markdown("**Step 2.** Six warning signs are checked, with fixed thresholds:")
    st.markdown(_table(["Warning sign", "Triggers when", "Why it matters"],
                       [(f"**{s.name}**", s.rule, s.meaning) for s in vt.SIGNALS]))
    st.markdown("**Step 3.** The signs are counted:")
    st.markdown(_table(["Result", "Meaning"], [
        (vt.LOW, f"No signs, at least {vt.MIN_FOR_GREEN} of 6 checked"),
        (vt.WATCH, "1 or 2 signs: find out why"),
        (vt.HIGH, f"{vt.RED_FROM} or more signs"),
        (vt.PARTIAL, f"No signs, but fewer than {vt.MIN_FOR_GREEN} could be checked"),
        ("—", "Not judged: the stock does not look cheap")]))
    st.warning("🟢 does not mean safe and 🔴 does not mean sell. Thresholds are "
               "judgement calls and **have not been backtested**. *Peak earnings* "
               "can also flag a company that is simply growing very fast.")


def render() -> None:
    with st.expander("📖 How the scores work"):
        tabs = st.tabs(["Basics", *PILLAR_HELP, "Value trap"])
        with tabs[0]:
            _basics()
        for tab, name in zip(tabs[1:-1], PILLAR_HELP):
            with tab:
                _pillar(name)
        with tabs[-1]:
            _trap()


def trap_box(row) -> None:
    """Il riquadro nella scheda Valuation. `row` ha gia' punteggi e rendimenti."""
    result = vt.evaluate(row)
    level, flagged, checked = vt.verdict(result)
    value = row.get("Value")
    cheap = value is not None and value == value and value >= vt.CHEAP_VALUE

    score = "n/a" if value != value else f"{value:.1f}/10"
    signs = f"{len(flagged)} warning sign{'' if len(flagged) == 1 else 's'}"
    summary = f"**{level}** · {signs} · {checked} of 6 checked · Value {score}"
    title = (f"🪤 Value trap check · {level} · {signs}" if cheap else
             f"🪤 Value trap check · not rated (does not look cheap) · {signs}")

    # chiuso di default: il verdetto sta nel titolo, il resto su richiesta.
    # Dentro si usano SCHEDE e non un secondo expander.
    with st.expander(title, expanded=False):
        checks, about = st.tabs(["This company", "What is a value trap"])
    with checks:
        if not cheap:
            st.info(f"This stock does not look cheap (Value {score}, threshold "
                    f"{vt.CHEAP_VALUE:.0f}), so no trap rating is given. The "
                    f"checks below are still useful: {len(flagged)} of {checked} "
                    "triggered.")
        else:
            box = {vt.HIGH: st.error, vt.WATCH: st.warning,
                   vt.LOW: st.success, vt.PARTIAL: st.info}[level]
            box(summary)

        icon = {True: "⚠️ Warning", False: "✅ OK", None: "➖ Not checked"}
        st.markdown(_table(["Check", "Result", "This company", "Triggers when"], [
            (f"**{s.name}**", icon[result[s.key][0]], result[s.key][1], s.rule)
            for s in vt.SIGNALS]))

        if flagged:
            st.markdown("**What to look into**")
            st.markdown("\n".join(
                f"- **{vt.BY_KEY[k].name}:** {vt.BY_KEY[k].meaning} "
                f"{vt.BY_KEY[k].check}" for k in flagged))

    with about:
        st.markdown(
            "A **value trap** looks cheap on P/E or other multiples, but the "
            "low price reflects a business that is getting worse. The price "
            "can stay low for years or keep falling.")
        st.markdown("**Typical causes**")
        st.markdown(
            "- **Structural decline:** technology or habits move away from the product.\n"
            "- **Cyclical peak:** earnings are temporarily high, so P/E looks low.\n"
            "- **Too much debt:** cash goes to lenders instead of the business.\n"
            "- **Weak earnings quality:** profit on paper, little cash.\n"
            "- **Poor capital allocation:** costly acquisitions, dilution, "
            "dividends the company cannot afford.")
        st.markdown("**Before buying a cheap stock, ask**")
        st.markdown(
            "1. Why is it cheap? Can you say it in one sentence?\n"
            "2. Is that problem temporary or permanent?\n"
            "3. Are revenue and free cash flow stable over several years?\n"
            "4. Can it pay its debt in a bad year?\n"
            "5. Are earnings normal, or at the top of a cycle?\n"
            "6. What would have to happen for the market to change its mind?")
        st.caption(
            "The automatic checks cover only part of this: they do not see "
            "competition, management, lawsuits or dilution. Not financial advice.")
