"""
Componente de Cards de Métricas — opera sobre price_stats agregado.
"""
import streamlit as st

from utils.formatters import fmt_brl


def render_metrics(agg: dict, agg_full: dict) -> None:
    """
    Renderiza 4 cards de métricas usando dados pré-agregados do MongoDB.

    Args:
        agg      : aggregates com filtros aplicados
        agg_full : aggregates sem filtros (para deltas)
    """
    ps = agg.get("price_stats", {})
    ps_full = agg_full.get("price_stats", {})

    count_f = ps.get("count", 0)
    if count_f == 0:
        st.warning("⚠️ Nenhum produto encontrado com os filtros selecionados.")
        return

    avg_f   = ps.get("mean", 0) or 0
    min_f   = ps.get("min",  0) or 0
    max_f   = ps.get("max",  0) or 0

    avg_all = ps_full.get("mean", avg_f) or avg_f
    min_all = ps_full.get("min",  min_f) or min_f
    max_all = ps_full.get("max",  max_f) or max_f
    cnt_all = ps_full.get("count", count_f) or count_f

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            label="📊 Preço Médio",
            value=fmt_brl(avg_f),
            delta=f"{avg_f - avg_all:+.2f} vs. média geral",
            delta_color="inverse",
            help="Média dos preços filtrados vs. média geral do banco.",
        )

    with col2:
        st.metric(
            label="📉 Menor Preço",
            value=fmt_brl(min_f),
            delta=f"{min_f - min_all:+.2f} vs. mínimo geral",
            delta_color="inverse",
            help="Menor preço nos produtos filtrados.",
        )

    with col3:
        st.metric(
            label="📈 Maior Preço",
            value=fmt_brl(max_f),
            delta=f"{max_f - max_all:+.2f} vs. máximo geral",
            delta_color="normal",
            help="Maior preço nos produtos filtrados.",
        )

    with col4:
        st.metric(
            label="🔢 Produtos Encontrados",
            value=f"{count_f:,}".replace(",", "."),
            delta=f"{count_f - cnt_all:+d} vs. total",
            delta_color="off",
            help="Número de produtos após aplicação dos filtros.",
        )
