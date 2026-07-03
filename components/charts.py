"""
Componente de Gráficos Plotly — Apple-inspired design.
Opera sobre dados pré-agregados do MongoDB.

Layout: grid 2×2 em vez de abas, com gráficos adicionais relevantes para
comparação de preços de produtos.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from utils.formatters import source_display_name

# ── Apple-like color palette ──────────────────────────────────
BG_BASE   = "#0a0f1e"
BG_CARD   = "#141c3a"
ACCENT    = "#F77709"
ACCENT2   = "#ff8c2a"
TEXT_PRI  = "#f0f2f8"
TEXT_SEC  = "#8a95b4"
TEXT_TERT = "#5c6785"
BORDER    = "rgba(255,255,255,0.06)"

# Multi-series palette (warm, harmonious)
PALETTE = ["#F77709", "#ff9f43", "#ee5a24", "#ffc048", "#e17055", "#fdcb6e"]

# ── Base Plotly layout ────────────────────────────────────────
_BASE_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, -apple-system, sans-serif", color=TEXT_PRI, size=12),
    margin=dict(l=12, r=12, t=40, b=12),
    xaxis=dict(
        gridcolor="rgba(255,255,255,0.03)",
        linecolor=BORDER,
        tickcolor=TEXT_TERT,
        tickfont=dict(color=TEXT_SEC, size=10),
        zeroline=False,
    ),
    yaxis=dict(
        gridcolor="rgba(255,255,255,0.03)",
        linecolor=BORDER,
        tickcolor=TEXT_TERT,
        tickfont=dict(color=TEXT_SEC, size=10),
        zeroline=False,
    ),
    legend=dict(
        bgcolor="rgba(0,0,0,0)",
        borderwidth=0,
        font=dict(color=TEXT_SEC, size=10),
        orientation="h",
        yanchor="bottom",
        y=1.02,
        xanchor="left",
        x=0,
    ),
    hoverlabel=dict(
        bgcolor=BG_CARD,
        bordercolor=ACCENT,
        font=dict(color=TEXT_PRI, size=12, family="Inter"),
    ),
)


def _layout(**overrides) -> dict:
    """Merge base layout with overrides."""
    result = {**_BASE_LAYOUT}
    for k, v in overrides.items():
        if isinstance(v, dict) and k in result and isinstance(result[k], dict):
            result[k] = {**result[k], **v}
        else:
            result[k] = v
    return result


# ── Chart wrapper (glass card) ────────────────────────────────
def _chart_card(fig: go.Figure | None, title: str, subtitle: str = "",
                no_data_msg: str = "Dados insuficientes.") -> None:
    """Renders a chart inside a styled glass card."""
    st.markdown(
        f"""
        <div style="
            background: rgba(22,30,58,0.45);
            border: 1px solid rgba(255,255,255,0.05);
            border-radius: 18px;
            padding: 1.2rem 1.2rem 0.4rem;
            margin-bottom: 0.5rem;
            backdrop-filter: saturate(180%) blur(20px);
        ">
            <div style="margin-bottom: 0.5rem;">
                <span style="color:{TEXT_PRI}; font-size:0.85rem; font-weight:600;">
                    {title}
                </span>
                <span style="color:{TEXT_TERT}; font-size:0.7rem; margin-left:0.5rem;">
                    {subtitle}
                </span>
            </div>
        """,
        unsafe_allow_html=True,
    )
    if fig:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.caption(f"_{no_data_msg}_")
    st.markdown("</div>", unsafe_allow_html=True)


# ── 1. Preço Médio por Produto Base (Horizontal bars) ─────────
def _category_chart(cat_df: pd.DataFrame) -> go.Figure | None:
    if cat_df.empty or "desc_ref" not in cat_df.columns:
        return None

    df = cat_df.head(15).sort_values("mean", ascending=True)

    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=df["desc_ref"],
        x=df["mean"],
        orientation="h",
        marker=dict(
            color=ACCENT,
            line=dict(width=0),
            cornerradius=4,
        ),
        text=df["mean"].apply(lambda v: f"R$ {v:.2f}"),
        textposition="outside",
        textfont=dict(size=10, color=TEXT_SEC),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Média: R$ %{x:.2f}<br>"
            "Mín: R$ %{customdata[0]:.2f}<br>"
            "Máx: R$ %{customdata[1]:.2f}<br>"
            "Qtd: %{customdata[2]}<extra></extra>"
        ),
        customdata=df[["min", "max", "count"]].values,
    ))
    fig.update_layout(**_layout(
        title=None,
        yaxis=dict(tickfont=dict(color=TEXT_PRI, size=11)),
        xaxis=dict(tickprefix="R$ ", title=None),
        height=max(280, len(df) * 32 + 60),
        bargap=0.25,
        showlegend=False,
    ))
    return fig


# ── 2. Distribuição de Preços (Histograma) ────────────────────
def _distribution_chart(bucket_df: pd.DataFrame, price_stats: dict) -> go.Figure | None:
    if bucket_df.empty or "bucket_start" not in bucket_df.columns:
        return None

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=bucket_df["bucket_start"],
        y=bucket_df["count"],
        marker=dict(
            color=ACCENT,
            opacity=0.7,
            line=dict(width=0),
            cornerradius=3,
        ),
        hovertemplate="R$ %{x:.2f}<br>%{y} produtos<extra></extra>",
    ))

    avg = price_stats.get("mean", 0) or 0
    if avg:
        fig.add_vline(
            x=avg,
            line_dash="dot",
            line_color=TEXT_SEC,
            line_width=1,
            annotation_text=f"Média R$ {avg:.2f}",
            annotation_font_color=TEXT_SEC,
            annotation_font_size=10,
        )

    fig.update_layout(**_layout(
        title=None,
        xaxis=dict(tickprefix="R$ ", title=None),
        yaxis=dict(tickprefix="", title=None),
        height=300,
        showlegend=False,
        bargap=0.08,
    ))
    return fig


# ── 3. Comparativo por Fornecedor (Dot plot) ─────────────────
def _supplier_chart(sup_df: pd.DataFrame) -> go.Figure | None:
    if sup_df.empty or "source" not in sup_df.columns:
        return None

    df = sup_df.copy()
    df["fornecedor"] = df["source"].apply(source_display_name)
    df = df.sort_values("mean", ascending=True)

    fig = go.Figure()

    # Range lines
    for i, row in df.iterrows():
        fig.add_shape(
            type="line",
            y0=row["fornecedor"], y1=row["fornecedor"],
            x0=0, x1=row["mean"],
            line=dict(color="rgba(255,255,255,0.04)", width=1),
        )

    fig.add_trace(go.Scatter(
        y=df["fornecedor"],
        x=df["mean"],
        mode="markers+text",
        marker=dict(
            color=ACCENT,
            size=12,
            line=dict(color=BG_BASE, width=2),
        ),
        text=df["mean"].apply(lambda v: f"  R$ {v:.2f}"),
        textposition="middle right",
        textfont=dict(size=10, color=TEXT_SEC),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Preço Médio: R$ %{x:.2f}<br>"
            "Produtos: %{customdata}<extra></extra>"
        ),
        customdata=df["count"].values,
    ))
    fig.update_layout(**_layout(
        title=None,
        xaxis=dict(tickprefix="R$ ", title=None, showgrid=False),
        yaxis=dict(
            tickfont=dict(color=TEXT_PRI, size=11),
            showgrid=False,
        ),
        height=max(240, len(df) * 40 + 60),
        showlegend=False,
    ))
    return fig


# ── 4. Evolução Temporal ─────────────────────────────────────
def _temporal_chart(time_df: pd.DataFrame) -> go.Figure | None:
    if time_df.empty or "year_month" not in time_df.columns:
        return None

    df = time_df.copy()
    df["fornecedor"] = df["source"].apply(source_display_name)
    df["data"] = pd.to_datetime(df["year_month"], format="%Y-%m", errors="coerce")
    df = df.dropna(subset=["data"])

    if df["data"].nunique() < 2:
        return None

    fig = px.line(
        df, x="data", y="mean", color="fornecedor",
        markers=True,
        color_discrete_sequence=PALETTE,
        labels={"data": "", "mean": "", "fornecedor": ""},
    )
    fig.update_traces(
        line=dict(width=2),
        marker=dict(size=5),
    )
    fig.update_layout(**_layout(
        title=None,
        yaxis=dict(tickprefix="R$ ", title=None),
        xaxis=dict(title=None),
        height=300,
    ))
    return fig


# ── 5. Min/Média/Máx por Produto (Range chart) ───────────────
def _price_range_chart(cat_df: pd.DataFrame) -> go.Figure | None:
    """Dumbbell chart showing min–max range per product category."""
    if cat_df.empty or "desc_ref" not in cat_df.columns:
        return None

    df = cat_df.head(12).sort_values("mean", ascending=True)

    fig = go.Figure()

    # Range lines (min → max)
    for _, row in df.iterrows():
        fig.add_shape(
            type="line",
            y0=row["desc_ref"], y1=row["desc_ref"],
            x0=row["min"], x1=row["max"],
            line=dict(color="rgba(247,119,9,0.2)", width=3),
        )

    # Min markers
    fig.add_trace(go.Scatter(
        y=df["desc_ref"], x=df["min"],
        mode="markers",
        name="Mínimo",
        marker=dict(color="#34c759", size=8, line=dict(color=BG_BASE, width=1.5)),
        hovertemplate="<b>%{y}</b><br>Mínimo: R$ %{x:.2f}<extra></extra>",
    ))

    # Max markers
    fig.add_trace(go.Scatter(
        y=df["desc_ref"], x=df["max"],
        mode="markers",
        name="Máximo",
        marker=dict(color="#ff3b30", size=8, line=dict(color=BG_BASE, width=1.5)),
        hovertemplate="<b>%{y}</b><br>Máximo: R$ %{x:.2f}<extra></extra>",
    ))

    # Mean markers
    fig.add_trace(go.Scatter(
        y=df["desc_ref"], x=df["mean"],
        mode="markers",
        name="Média",
        marker=dict(color=ACCENT, size=10, symbol="diamond",
                    line=dict(color=BG_BASE, width=1.5)),
        hovertemplate="<b>%{y}</b><br>Média: R$ %{x:.2f}<extra></extra>",
    ))

    fig.update_layout(**_layout(
        title=None,
        xaxis=dict(tickprefix="R$ ", title=None, showgrid=True,
                   gridcolor="rgba(255,255,255,0.02)"),
        yaxis=dict(tickfont=dict(color=TEXT_PRI, size=10), showgrid=False),
        height=max(280, len(df) * 34 + 60),
    ))
    return fig


# ── 6. Proporção por Fornecedor (Donut) ──────────────────────
def _supplier_donut(sup_df: pd.DataFrame) -> go.Figure | None:
    if sup_df.empty or "source" not in sup_df.columns:
        return None

    df = sup_df.copy()
    df["fornecedor"] = df["source"].apply(source_display_name)

    fig = go.Figure(go.Pie(
        labels=df["fornecedor"],
        values=df["count"],
        hole=0.6,
        marker=dict(
            colors=PALETTE[:len(df)],
            line=dict(color=BG_BASE, width=2),
        ),
        textinfo="percent",
        textfont=dict(size=10, color=TEXT_PRI),
        hovertemplate="<b>%{label}</b><br>%{value} produtos<br>%{percent}<extra></extra>",
    ))
    fig.update_layout(**_layout(
        title=None,
        height=300,
        showlegend=True,
        legend=dict(
            font=dict(color=TEXT_SEC, size=10),
            orientation="h",
            yanchor="bottom",
            y=-0.15,
            xanchor="center",
            x=0.5,
        ),
    ))
    return fig


# ══════════════════════════════════════════════════════════════
# Render principal — grid 2×3 layout
# ══════════════════════════════════════════════════════════════

def render_charts(agg: dict) -> None:
    """
    Renderiza todos os gráficos em um grid limpo estilo Apple.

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
        st.info("Nenhum dado para exibir.")
        return

    # Row 1: Preço Médio + Distribuição
    col1, col2 = st.columns(2)
    with col1:
        _chart_card(
            _category_chart(cat_df),
            "Preço Médio por Produto",
            "Top 15 categorias",
            "Selecione produtos base no filtro.",
        )
    with col2:
        _chart_card(
            _distribution_chart(bucket_df, p_stats),
            "Distribuição de Preços",
            "Frequência por faixa",
            "Dados insuficientes para o histograma.",
        )

    # Row 2: Range chart + Fornecedores
    col3, col4 = st.columns(2)
    with col3:
        _chart_card(
            _price_range_chart(cat_df),
            "Faixa de Preço",
            "Min · Média · Máx por produto",
            "Selecione produtos base no filtro.",
        )
    with col4:
        _chart_card(
            _supplier_chart(sup_df),
            "Preço Médio por Fornecedor",
            "Comparativo de mercados",
            "Dados insuficientes.",
        )

    # Row 3: Temporal + Donut
    col5, col6 = st.columns(2)
    with col5:
        _chart_card(
            _temporal_chart(time_df),
            "Evolução Temporal",
            "Preço médio por mês",
            "Dados em múltiplas datas são necessários.",
        )
    with col6:
        _chart_card(
            _supplier_donut(sup_df),
            "Proporção por Fornecedor",
            "Distribuição de produtos coletados",
            "Dados insuficientes.",
        )
