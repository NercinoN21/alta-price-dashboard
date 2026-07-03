"""
Smart Narratives — Traduz dados em frases humanas para leigos.

Cada insight gerado responde a uma pergunta de negócio clara,
sem jargão técnico, como se um analista estivesse explicando.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from utils.formatters import fmt_brl, source_display_name


def render_executive_summary(agg: dict, agg_full: dict) -> None:
    """
    Renderiza o bloco executivo no topo do dashboard:
    métricas-chave + narrativa inteligente lado a lado.
    """
    ps = agg.get("price_stats", {})
    ps_full = agg_full.get("price_stats", {})
    sup_df = agg.get("supplier_stats", pd.DataFrame())
    cat_df = agg.get("category_stats", pd.DataFrame())

    count   = ps.get("count", 0)
    avg     = ps.get("mean", 0) or 0
    mn      = ps.get("min", 0) or 0
    mx      = ps.get("max", 0) or 0
    savings = avg - mn if avg and mn else 0

    # ── Métricas em 4 cards ───────────────────────────────────
    st.markdown(
        '<div class="section-header">'
        '<span class="title">Visão Geral</span>'
        '</div>',
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.metric("Preço Médio", fmt_brl(avg),
                  help="Média de todos os preços nos filtros atuais")
    with m2:
        st.metric("Menor Preço", fmt_brl(mn),
                  help="O preço mais baixo encontrado")
    with m3:
        st.metric("Economia Potencial", fmt_brl(savings),
                  help="Quanto você economiza comprando pelo menor preço vs. a média")
    with m4:
        st.metric("Produtos Monitorados",
                  f"{count:,}".replace(",", "."),
                  help="Total de registros de preços nos filtros atuais")

    # ── Narrativa Inteligente ─────────────────────────────────
    insights = _build_insights(ps, sup_df, cat_df, count, avg, mn, mx, savings)

    st.markdown(
        '<div style="height: 0.8rem;"></div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="narrative-card">
            <div class="narrative-icon">💡</div>
            <div class="narrative-body">
                <div class="narrative-title">O que os dados dizem</div>
                <div class="narrative-text">{insights}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _build_insights(
    ps: dict,
    sup_df: pd.DataFrame,
    cat_df: pd.DataFrame,
    count: int,
    avg: float,
    mn: float,
    mx: float,
    savings: float,
) -> str:
    """Gera texto narrativo com os principais insights."""
    parts: list[str] = []

    # Frase 1: visão geral
    parts.append(
        f"Estamos monitorando <b>{count:,}</b> registros de preços.".replace(",", ".")
    )

    # Frase 2: faixa de preço
    if avg > 0:
        parts.append(
            f"O preço médio é <b>{fmt_brl(avg)}</b>, "
            f"variando de <b>{fmt_brl(mn)}</b> a <b>{fmt_brl(mx)}</b>."
        )

    # Frase 3: fornecedor mais barato
    if not sup_df.empty and "source" in sup_df.columns:
        cheapest = sup_df.sort_values("mean").iloc[0]
        name = source_display_name(cheapest["source"])
        price = cheapest["mean"]
        parts.append(
            f"O fornecedor com os menores preços médios é "
            f"<b style='color:#34c759;'>{name}</b> "
            f"(média de <b>{fmt_brl(price)}</b>)."
        )

    # Frase 4: economia
    if savings > 0.5:
        pct = (savings / avg * 100) if avg else 0
        parts.append(
            f"Comprando sempre pelo menor preço, a economia potencial é de "
            f"<b style='color:#F77709;'>{fmt_brl(savings)}</b> por produto "
            f"(<b>{pct:.0f}%</b> abaixo da média)."
        )

    # Frase 5: produto mais caro
    if not cat_df.empty and "desc_ref" in cat_df.columns:
        most_expensive = cat_df.sort_values("mean", ascending=False).iloc[0]
        parts.append(
            f"O produto base mais caro é <b>{most_expensive['desc_ref']}</b> "
            f"com preço médio de <b>{fmt_brl(most_expensive['mean'])}</b>."
        )

    return " ".join(parts)
