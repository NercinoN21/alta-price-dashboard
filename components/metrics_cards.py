"""
Componente de Cards de Métricas — Preço Médio, Menor e Maior.
"""
import pandas as pd
import streamlit as st

from utils.formatters import fmt_brl


def render_metrics(df_filtered: pd.DataFrame, df_full: pd.DataFrame) -> None:
    """
    Renderiza 3 cards de métricas em colunas:
    - Preço Médio (delta vs. média geral)
    - Menor Preço
    - Maior Preço

    Args:
        df_filtered: DataFrame com os filtros aplicados.
        df_full:     DataFrame completo (para calcular deltas).
    """
    if df_filtered.empty:
        st.warning("⚠️ Nenhum produto encontrado com os filtros selecionados.")
        return

    prices_f = df_filtered["price"]
    prices_all = df_full["price"] if not df_full.empty else prices_f

    avg_f = prices_f.mean()
    avg_all = prices_all.mean()
    min_f = prices_f.min()
    max_f = prices_f.max()
    count_f = len(df_filtered)

    delta_avg = avg_f - avg_all
    delta_min = min_f - prices_all.min()
    delta_max = max_f - prices_all.max()

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            label="📊 Preço Médio",
            value=fmt_brl(avg_f),
            delta=f"{delta_avg:+.2f} vs. média geral",
            delta_color="inverse",
            help="Média dos preços dos produtos filtrados vs. média geral do banco.",
        )

    with col2:
        st.metric(
            label="📉 Menor Preço",
            value=fmt_brl(min_f),
            delta=f"{delta_min:+.2f} vs. mínimo geral",
            delta_color="inverse",
            help="Menor preço encontrado nos produtos filtrados.",
        )

    with col3:
        st.metric(
            label="📈 Maior Preço",
            value=fmt_brl(max_f),
            delta=f"{delta_max:+.2f} vs. máximo geral",
            delta_color="normal",
            help="Maior preço encontrado nos produtos filtrados.",
        )

    with col4:
        st.metric(
            label="🔢 Produtos Encontrados",
            value=f"{count_f:,}".replace(",", "."),
            delta=f"{count_f - len(df_full):+d} vs. total",
            delta_color="off",
            help="Número de produtos após aplicação dos filtros.",
        )
