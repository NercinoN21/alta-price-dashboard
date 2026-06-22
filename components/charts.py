"""
Componente de Gráficos Plotly — opera sobre dados pré-agregados do MongoDB.
Os DataFrames recebidos já vêm processados pelo pipeline de agregação.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from utils.formatters import source_display_name

# Paleta de cores do design system
BG_COLOR  = "#000923"
BG_PAPER  = "#061547"
ORANGE    = "#F77709"
RED       = "#CD480B"
MUTED     = "#8da0cc"
WHITE     = "#FFFFFF"

PLOTLY_LAYOUT = dict(
    paper_bgcolor=BG_PAPER,
    plot_bgcolor=BG_COLOR,
    font=dict(family="Inter, sans-serif", color=WHITE, size=12),
    margin=dict(l=16, r=16, t=48, b=16),
    xaxis=dict(
        gridcolor="rgba(141,160,204,0.1)",
        linecolor="rgba(141,160,204,0.2)",
        tickcolor=MUTED,
        tickfont=dict(color=MUTED),
    ),
    yaxis=dict(
        gridcolor="rgba(141,160,204,0.1)",
        linecolor="rgba(141,160,204,0.2)",
        tickcolor=MUTED,
        tickfont=dict(color=MUTED),
        tickprefix="R$ ",
    ),
    legend=dict(
        bgcolor="rgba(6,21,71,0.8)",
        bordercolor="rgba(247,119,9,0.3)",
        borderwidth=1,
        font=dict(color=WHITE),
    ),
    hoverlabel=dict(
        bgcolor=BG_PAPER,
        bordercolor=ORANGE,
        font=dict(color=WHITE, size=13),
    ),
)


def _xaxis(**overrides) -> dict:
    return {**PLOTLY_LAYOUT["xaxis"], **overrides}


def _yaxis(**overrides) -> dict:
    return {**PLOTLY_LAYOUT["yaxis"], **overrides}


# ---------------------------------------------------------------------------
# Gráfico 1 — Preço Médio por Produto Base
# ---------------------------------------------------------------------------

def _category_bar_chart(cat_df: pd.DataFrame) -> go.Figure | None:
    if cat_df.empty or "desc_ref" not in cat_df.columns:
        return None

    df = cat_df.head(20)
    color_scale = [[0.0, RED], [0.5, ORANGE], [1.0, "#FFB347"]]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=df["desc_ref"],
            y=df["mean"],
            name="Preço Médio",
            marker=dict(
                color=df["mean"],
                colorscale=color_scale,
                line=dict(color="rgba(255,255,255,0.1)", width=0.5),
            ),
            text=df["mean"].apply(lambda v: f"R$ {v:.2f}"),
            textposition="outside",
            textfont=dict(size=10, color=MUTED),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Média: R$ %{y:.2f}<br>"
                "Mín: R$ %{customdata[0]:.2f}<br>"
                "Máx: R$ %{customdata[1]:.2f}<br>"
                "Qtd: %{customdata[2]}<extra></extra>"
            ),
            customdata=df[["min", "max", "count"]].values,
        )
    )
    fig.update_layout(**PLOTLY_LAYOUT)
    fig.update_layout(
        title=dict(
            text="Preço Médio por Produto Base",
            font=dict(size=15, color=ORANGE, weight="bold"),
            x=0.02,
        ),
        xaxis_tickangle=-35,
        bargap=0.25,
        height=380,
    )
    return fig


# ---------------------------------------------------------------------------
# Gráfico 2 — Histograma de Distribuição de Preços (pré-computado)
# ---------------------------------------------------------------------------

def _price_distribution_chart(bucket_df: pd.DataFrame, price_stats: dict) -> go.Figure | None:
    if bucket_df.empty or "bucket_start" not in bucket_df.columns:
        return None

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=bucket_df["bucket_start"],
            y=bucket_df["count"],
            name="Distribuição",
            marker=dict(
                color=ORANGE,
                opacity=0.8,
                line=dict(color=RED, width=0.5),
            ),
            hovertemplate="Faixa: R$ %{x:.2f}<br>Qtd: %{y}<extra></extra>",
        )
    )

    avg = price_stats.get("mean", 0) or 0
    if avg:
        fig.add_vline(
            x=avg,
            line_dash="dash",
            line_color=RED,
            annotation_text=f"  Média: R$ {avg:.2f}",
            annotation_font_color=RED,
            annotation_font_size=11,
        )

    fig.update_layout(**PLOTLY_LAYOUT)
    fig.update_layout(
        title=dict(
            text="Distribuição de Preços",
            font=dict(size=15, color=ORANGE, weight="bold"),
            x=0.02,
        ),
        xaxis=_xaxis(tickprefix="R$ "),
        yaxis=_yaxis(tickprefix="", title="Quantidade de Produtos"),
        height=380,
        showlegend=False,
    )
    return fig


# ---------------------------------------------------------------------------
# Gráfico 3 — Comparativo por Fornecedor
# ---------------------------------------------------------------------------

def _supplier_comparison_chart(sup_df: pd.DataFrame) -> go.Figure | None:
    if sup_df.empty or "source" not in sup_df.columns:
        return None

    # Converte source → nome amigável
    df = sup_df.copy()
    df["fornecedor"] = df["source"].apply(source_display_name)
    df = df.sort_values("mean", ascending=True)

    colors = [ORANGE if i % 2 == 0 else RED for i in range(len(df))]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            y=df["fornecedor"],
            x=df["mean"],
            orientation="h",
            name="Preço Médio",
            marker=dict(
                color=colors,
                line=dict(color="rgba(255,255,255,0.1)", width=0.5),
            ),
            text=df["mean"].apply(lambda v: f"R$ {v:.2f}"),
            textposition="outside",
            textfont=dict(size=10, color=MUTED),
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Preço Médio: R$ %{x:.2f}<br>"
                "Produtos: %{customdata}<extra></extra>"
            ),
            customdata=df["count"].values,
        )
    )
    fig.update_layout(**PLOTLY_LAYOUT)
    fig.update_layout(
        title=dict(
            text="Comparativo por Fornecedor",
            font=dict(size=15, color=ORANGE, weight="bold"),
            x=0.02,
        ),
        xaxis=_xaxis(title="Preço Médio (R$)", tickprefix="R$ "),
        yaxis=dict(
            gridcolor="rgba(141,160,204,0.05)",
            linecolor="rgba(141,160,204,0.2)",
            tickcolor=MUTED,
            tickfont=dict(color=WHITE, size=11),
        ),
        height=max(280, len(df) * 42 + 80),
        bargap=0.3,
    )
    return fig


# ---------------------------------------------------------------------------
# Gráfico 4 — Linha Temporal
# ---------------------------------------------------------------------------

def _temporal_line_chart(time_df: pd.DataFrame) -> go.Figure | None:
    if time_df.empty or "year_month" not in time_df.columns:
        return None

    df = time_df.copy()
    df["fornecedor"] = df["source"].apply(source_display_name)
    df["data"] = pd.to_datetime(df["year_month"], format="%Y-%m", errors="coerce")
    df = df.dropna(subset=["data"])

    if df["data"].nunique() < 2:
        return None

    color_sequence = [ORANGE, RED, "#FFB347", "#FF6B35", "#E8451C"]

    fig = px.line(
        df,
        x="data",
        y="mean",
        color="fornecedor",
        markers=True,
        color_discrete_sequence=color_sequence,
        labels={"data": "Data", "mean": "Preço Médio (R$)", "fornecedor": "Fornecedor"},
    )
    fig.update_traces(line=dict(width=2.5), marker=dict(size=6))
    fig.update_layout(**PLOTLY_LAYOUT)
    fig.update_layout(
        title=dict(
            text="Evolução Temporal do Preço Médio por Fornecedor",
            font=dict(size=15, color=ORANGE, weight="bold"),
            x=0.02,
        ),
        yaxis=_yaxis(title="Preço Médio (R$)"),
        height=380,
    )
    return fig


# ---------------------------------------------------------------------------
# Render principal
# ---------------------------------------------------------------------------

def render_charts(agg: dict) -> None:
    """
    Renderiza todos os gráficos em abas, consumindo os agregados do MongoDB.

    Args:
        agg: resultado de fetch_dashboard_aggregates()
    """
    cat_df    = agg.get("category_stats", pd.DataFrame())
    sup_df    = agg.get("supplier_stats", pd.DataFrame())
    time_df   = agg.get("temporal_stats", pd.DataFrame())
    bucket_df = agg.get("price_buckets", pd.DataFrame())
    p_stats   = agg.get("price_stats", {})

    if all(df.empty if isinstance(df, pd.DataFrame) else not df
           for df in [cat_df, sup_df, time_df, bucket_df]):
        st.info("Nenhum dado para exibir nos gráficos.")
        return

    tab1, tab2, tab3, tab4 = st.tabs([
        "📊 Por Produto Base",
        "📈 Distribuição",
        "🏪 Por Fornecedor",
        "📅 Temporal",
    ])

    def _show(tab, fig, no_data_msg):
        with tab:
            if fig:
                st.plotly_chart(fig, use_container_width=True,
                                config={"displayModeBar": False})
            else:
                st.info(no_data_msg)

    _show(tab1, _category_bar_chart(cat_df),
          "Dados insuficientes para o gráfico de categorias.")
    _show(tab2, _price_distribution_chart(bucket_df, p_stats),
          "Dados insuficientes para o histograma.")
    _show(tab3, _supplier_comparison_chart(sup_df),
          "Dados insuficientes para o comparativo de fornecedores.")
    _show(tab4, _temporal_line_chart(time_df),
          "📅 O gráfico temporal requer dados em múltiplas datas. "
          "Continue coletando dados para visualizar a evolução histórica.")
