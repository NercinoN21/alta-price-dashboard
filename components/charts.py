"""
Gráficos do BI — Data Storytelling para leigos.

Princípios:
  - Títulos são PERGUNTAS que o usuário quer responder
  - Só bar charts e line charts (os mais intuitivos para leigos)
  - Cores funcionais: verde = barato, vermelho = caro, laranja = neutro
  - Sem gráficos confusos (range, donut, scatter)
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from utils.formatters import fmt_brl, source_display_name

# ── Colors ────────────────────────────────────────────────────
BG     = "#060b18"
ACC    = "#F77709"
GREEN  = "#34c759"
RED    = "#ff453a"
TXT    = "#f2f4fa"
TXT2   = "#8a95b8"
TXT3   = "#4e5873"
PALETTE = ["#F77709", "#ff9f43", "#ee5a24", "#ffc048", "#e17055", "#fdcb6e"]

_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Inter, -apple-system, sans-serif", color=TXT, size=12),
    margin=dict(l=8, r=16, t=8, b=8),
    xaxis=dict(gridcolor="rgba(255,255,255,0.03)", linecolor="rgba(0,0,0,0)",
               tickfont=dict(color=TXT2, size=10), zeroline=False),
    yaxis=dict(gridcolor="rgba(255,255,255,0.03)", linecolor="rgba(0,0,0,0)",
               tickfont=dict(color=TXT2, size=10), zeroline=False),
    legend=dict(bgcolor="rgba(0,0,0,0)", borderwidth=0,
                font=dict(color=TXT2, size=10), orientation="h",
                yanchor="bottom", y=1.02, xanchor="left", x=0),
    hoverlabel=dict(bgcolor="#141c3a", bordercolor=ACC,
                    font=dict(color=TXT, size=12, family="Inter")),
)


def _L(**kw):
    r = {**_BASE}
    for k, v in kw.items():
        r[k] = {**r[k], **v} if isinstance(v, dict) and k in r and isinstance(r[k], dict) else v
    return r


def _card(fig, question: str, context: str = "", msg: str = "Dados insuficientes."):
    """Glass card with question title."""
    st.markdown(
        f'<div class="chart-card">'
        f'<div class="chart-question">{question}</div>'
        f'<div class="chart-context">{context}</div>',
        unsafe_allow_html=True,
    )
    if fig:
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    else:
        st.caption(f"_{msg}_")
    st.markdown("</div>", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════
# 1. ONDE COMPRAR MAIS BARATO?
#    Bar chart horizontal — fornecedor × preço médio
#    Verde no mais barato, vermelho no mais caro
# ═══════════════════════════════════════════════════════════════
def _supplier_bars(sup_df: pd.DataFrame) -> go.Figure | None:
    if sup_df.empty or "source" not in sup_df.columns:
        return None

    d = sup_df.copy()
    d["nome"] = d["source"].apply(source_display_name)
    d = d.sort_values("mean", ascending=True)

    colors = [GREEN if i == 0 else (RED if i == len(d) - 1 else ACC) for i in range(len(d))]

    fig = go.Figure(go.Bar(
        y=d["nome"], x=d["mean"], orientation="h",
        marker=dict(color=colors, cornerradius=5),
        text=d["mean"].apply(lambda v: f"R$ {v:.2f}"),
        textposition="outside",
        textfont=dict(size=11, color=TXT2),
        hovertemplate="<b>%{y}</b><br>Preço médio: R$ %{x:.2f}<br>%{customdata} produtos<extra></extra>",
        customdata=d["count"].values,
    ))
    fig.update_layout(**_L(
        yaxis=dict(tickfont=dict(color=TXT, size=12)),
        xaxis=dict(tickprefix="R$ "),
        height=max(200, len(d) * 50 + 40),
        bargap=0.32, showlegend=False,
    ))
    return fig


# ═══════════════════════════════════════════════════════════════
# 2. QUAIS PRODUTOS SÃO MAIS CAROS?
#    Bar chart horizontal — produto × preço médio (simples e claro)
# ═══════════════════════════════════════════════════════════════
def _product_bars(cat_df: pd.DataFrame) -> go.Figure | None:
    if cat_df.empty or "desc_ref" not in cat_df.columns:
        return None

    d = cat_df.head(12).sort_values("mean", ascending=True)

    # Gradiente do mais barato (verde) ao mais caro (vermelho)
    n = len(d)
    colors = []
    for i in range(n):
        ratio = i / max(n - 1, 1)
        if ratio < 0.3:
            colors.append(GREEN)
        elif ratio > 0.7:
            colors.append(RED)
        else:
            colors.append(ACC)

    fig = go.Figure(go.Bar(
        y=d["desc_ref"], x=d["mean"], orientation="h",
        marker=dict(color=colors, cornerradius=5),
        text=d["mean"].apply(lambda v: f"R$ {v:.2f}"),
        textposition="outside",
        textfont=dict(size=10, color=TXT2),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Média: R$ %{x:.2f}<br>"
            "Menor: R$ %{customdata[0]:.2f}<br>"
            "Maior: R$ %{customdata[1]:.2f}<br>"
            "%{customdata[2]} registros"
            "<extra></extra>"
        ),
        customdata=d[["min", "max", "count"]].values,
    ))
    fig.update_layout(**_L(
        yaxis=dict(tickfont=dict(color=TXT, size=11)),
        xaxis=dict(tickprefix="R$ "),
        height=max(260, len(d) * 38 + 40),
        bargap=0.28, showlegend=False,
    ))
    return fig


# ═══════════════════════════════════════════════════════════════
# 3. ONDE OS PREÇOS SÃO MAIS ALTOS? (por estado)
#    Envelope: barra de min a max com ponto na média
# ═══════════════════════════════════════════════════════════════
def _location_bars(loc_df: pd.DataFrame) -> go.Figure | None:
    if loc_df.empty or "state" not in loc_df.columns:
        return None

    d = loc_df.copy().sort_values("mean", ascending=True).reset_index(drop=True)
    if d.empty:
        return None

    n = len(d)
    bar_colors = []
    for i in range(n):
        ratio = i / max(n - 1, 1)
        if ratio < 0.35:
            bar_colors.append(GREEN)
        elif ratio > 0.65:
            bar_colors.append(RED)
        else:
            bar_colors.append(ACC)

    fig = go.Figure()

    # Linha de amplitude (envelope min->max)
    for _, row in d.iterrows():
        fig.add_shape(
            type="line",
            x0=row["min"], x1=row["max"],
            y0=row["state"], y1=row["state"],
            line=dict(color="rgba(255,255,255,0.15)", width=7),
        )

    # Barras de média
    fig.add_trace(go.Bar(
        y=d["state"],
        x=d["mean"],
        orientation="h",
        marker=dict(color=bar_colors, cornerradius=5),
        text=d["mean"].apply(lambda v: f"R$ {v:.2f}"),
        textposition="outside",
        textfont=dict(size=10, color=TXT2),
        hovertemplate=(
            "<b>%{y}</b><br>"
            "Média: R$ %{x:.2f}<br>"
            "Mínimo: R$ %{customdata[0]:.2f}<br>"
            "Máximo: R$ %{customdata[1]:.2f}<br>"
            "%{customdata[2]} registros"
            "<extra></extra>"
        ),
        customdata=d[["min", "max", "count"]].values,
        name="Preço médio",
    ))

    fig.update_layout(**_L(
        yaxis=dict(tickfont=dict(color=TXT, size=12)),
        xaxis=dict(tickprefix="R$ "),
        height=max(220, n * 52 + 50),
        bargap=0.32, showlegend=False,
    ))
    return fig


# ═══════════════════════════════════════════════════════════════
# 4. QUANTOS PRODUTOS CADA MERCADO MONITORA?
#    Bar chart horizontal (muito mais legível que donut)
# ═══════════════════════════════════════════════════════════════
def _supplier_volume(sup_df: pd.DataFrame) -> go.Figure | None:
    if sup_df.empty or "source" not in sup_df.columns:
        return None

    d = sup_df.copy()
    d["nome"] = d["source"].apply(source_display_name)
    d = d.sort_values("count", ascending=True)
    total = d["count"].sum()
    d["pct"] = (d["count"] / total * 100).round(1)

    fig = go.Figure(go.Bar(
        y=d["nome"], x=d["count"], orientation="h",
        marker=dict(color=ACC, opacity=0.8, cornerradius=5),
        text=d.apply(lambda r: f"{int(r['count']):,} ({r['pct']:.0f}%)"
                     .replace(",", "."), axis=1),
        textposition="outside",
        textfont=dict(size=10, color=TXT2),
        hovertemplate="<b>%{y}</b><br>%{x} produtos<extra></extra>",
    ))
    fig.update_layout(**_L(
        yaxis=dict(tickfont=dict(color=TXT, size=12)),
        xaxis=dict(title=None),
        height=max(200, len(d) * 50 + 40),
        bargap=0.32, showlegend=False,
    ))
    return fig


# ═══════════════════════════════════════════════════════════════
# 5. OS PREÇOS ESTÃO SUBINDO OU CAINDO?
#    Line chart (temporal)
# ═══════════════════════════════════════════════════════════════
def _temporal(time_df: pd.DataFrame) -> go.Figure | None:
    if time_df.empty or "year_month" not in time_df.columns:
        return None

    d = time_df.copy()
    d["nome"] = d["source"].apply(source_display_name)
    d["data"] = pd.to_datetime(d["year_month"], format="%Y-%m", errors="coerce")
    d = d.dropna(subset=["data"])
    if d["data"].nunique() < 2:
        return None

    fig = px.line(
        d, x="data", y="mean", color="nome", markers=True,
        color_discrete_sequence=PALETTE,
        labels={"data": "", "mean": "", "nome": ""},
    )
    fig.update_traces(line=dict(width=2.5), marker=dict(size=6))
    fig.update_layout(**_L(yaxis=dict(tickprefix="R$ "), height=320))
    return fig


# ═══════════════════════════════════════════════════════════════
# RENDER
# ═══════════════════════════════════════════════════════════════
def render_charts(agg: dict) -> None:
    cat  = agg.get("category_stats", pd.DataFrame())
    sup  = agg.get("supplier_stats", pd.DataFrame())
    time = agg.get("temporal_stats", pd.DataFrame())
    loc  = agg.get("location_stats", pd.DataFrame())

    if all(df.empty if isinstance(df, pd.DataFrame) else not df
           for df in [cat, sup, time, loc]):
        st.info("Nenhum dado para exibir.")
        return

    # Row 1: Fornecedor + preço por estado
    c1, c2 = st.columns([1.2, 1])
    with c1:
        _card(_supplier_bars(sup),
              "Onde comprar mais barato?",
              "🟢 Mais barato · 🟠 Intermediário · 🔴 Mais caro")
    with c2:
        _card(_location_bars(loc),
              "Quais estados têm preços mais altos?",
              "Preço médio por estado · Linha cinza = amplitude mínimo–máximo")

    # Row 2: Produtos + Volume por fornecedor
    c3, c4 = st.columns([1.2, 1])
    with c3:
        _card(_product_bars(cat),
              "Quais produtos são mais caros?",
              "Preço médio por produto base · Passe o mouse para ver min/máx",
              "Selecione Produtos Base no filtro lateral.")
    with c4:
        _card(_supplier_volume(sup),
              "Quantos produtos cada mercado monitora?",
              "Volume de itens coletados por fornecedor")

    # Row 3: Temporal (full-width, só se houver dados)
    trend = _temporal(time)
    if trend:
        _card(trend,
              "Os preços estão subindo ou caindo?",
              "Evolução do preço médio mensal por fornecedor")
