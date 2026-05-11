"""
Componente de Gráficos Plotly — Banco de Preços.
Implementa gráficos de barras por categoria e linha temporal.
"""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Paleta de cores do design system
BG_COLOR = "#000923"
BG_PAPER = "#061547"
ORANGE = "#F77709"
RED = "#CD480B"
MUTED = "#8da0cc"
WHITE = "#FFFFFF"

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

# Helper: mescla o dict-base do layout com overrides sem conflito de chaves
def _xaxis(**overrides) -> dict:
    return {**PLOTLY_LAYOUT["xaxis"], **overrides}


def _yaxis(**overrides) -> dict:
    return {**PLOTLY_LAYOUT["yaxis"], **overrides}

@st.cache_data(show_spinner=False)
def _get_category_bar_df(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("desc_ref")["price"]
        .agg(["mean", "min", "max", "count"])
        .reset_index()
        .rename(columns={"mean": "Média", "min": "Mínimo", "max": "Máximo", "count": "Qtd"})
        .sort_values("Média", ascending=False)
        .head(20)
    )

def _category_bar_chart(df: pd.DataFrame) -> go.Figure:
    """Gráfico de barras: preço médio por produto base (desc_ref)."""
    cat_df = _get_category_bar_df(df)

    color_scale = [
        [0.0, RED],
        [0.5, ORANGE],
        [1.0, "#FFB347"],
    ]

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=cat_df["desc_ref"],
            y=cat_df["Média"],
            name="Preço Médio",
            marker=dict(
                color=cat_df["Média"],
                colorscale=color_scale,
                line=dict(color="rgba(255,255,255,0.1)", width=0.5),
            ),
            text=cat_df["Média"].apply(lambda v: f"R$ {v:.2f}"),
            textposition="outside",
            textfont=dict(size=10, color=MUTED),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Média: R$ %{y:.2f}<br>"
                "Mín: R$ %{customdata[0]:.2f}<br>"
                "Máx: R$ %{customdata[1]:.2f}<br>"
                "Qtd: %{customdata[2]}<extra></extra>"
            ),
            customdata=cat_df[["Mínimo", "Máximo", "Qtd"]].values,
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


def _price_distribution_chart(df: pd.DataFrame) -> go.Figure:
    """Histograma de distribuição de preços."""
    fig = go.Figure()

    fig.add_trace(
        go.Histogram(
            x=df["price"],
            nbinsx=40,
            name="Distribuição",
            marker=dict(
                color=ORANGE,
                opacity=0.8,
                line=dict(color=RED, width=0.5),
            ),
            hovertemplate="Faixa: R$ %{x:.2f}<br>Qtd: %{y}<extra></extra>",
        )
    )

    # Linha da média
    avg = df["price"].mean()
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


@st.cache_data(show_spinner=False)
def _get_supplier_comparison_df(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.groupby("fornecedor")["price"]
        .agg(["mean", "count"])
        .reset_index()
        .rename(columns={"mean": "Média", "count": "Qtd"})
        .sort_values("Média", ascending=True)
    )

def _supplier_comparison_chart(df: pd.DataFrame) -> go.Figure:
    """Gráfico de barras horizontais comparando fornecedores."""
    sup_df = _get_supplier_comparison_df(df)

    colors = [ORANGE if i % 2 == 0 else RED for i in range(len(sup_df))]

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            y=sup_df["fornecedor"],
            x=sup_df["Média"],
            orientation="h",
            name="Preço Médio",
            marker=dict(
                color=colors,
                line=dict(color="rgba(255,255,255,0.1)", width=0.5),
            ),
            text=sup_df["Média"].apply(lambda v: f"R$ {v:.2f}"),
            textposition="outside",
            textfont=dict(size=10, color=MUTED),
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Preço Médio: R$ %{x:.2f}<br>"
                "Produtos: %{customdata}<extra></extra>"
            ),
            customdata=sup_df["Qtd"].values,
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
        height=max(280, len(sup_df) * 42 + 80),
        bargap=0.3,
    )
    return fig


@st.cache_data(show_spinner=False)
def _get_temporal_line_df(df: pd.DataFrame) -> pd.DataFrame:
    df_time = df.dropna(subset=["data_coleta"]).copy()
    df_time["data"] = df_time["data_coleta"].dt.date

    if df_time["data"].nunique() < 2:
        return pd.DataFrame()

    return (
        df_time.groupby(["data", "fornecedor"])["price"]
        .mean()
        .reset_index()
        .rename(columns={"price": "Preço Médio"})
    )

def _temporal_line_chart(df: pd.DataFrame) -> go.Figure | None:
    """Linha temporal de preço médio por data de coleta."""
    if "data_coleta" not in df.columns:
        return None

    time_df = _get_temporal_line_df(df)
    if time_df.empty:
        return None

    color_sequence = [ORANGE, RED, "#FFB347", "#FF6B35", "#E8451C"]

    fig = px.line(
        time_df,
        x="data",
        y="Preço Médio",
        color="fornecedor",
        markers=True,
        color_discrete_sequence=color_sequence,
        labels={"data": "Data", "Preço Médio": "Preço Médio (R$)", "fornecedor": "Fornecedor"},
    )

    fig.update_traces(line=dict(width=2.5), marker=dict(size=6))
    fig.update_layout(**PLOTLY_LAYOUT)
    fig.update_layout(
        title=dict(
            text="Evolução Temporal do Preço Médio por Fornecedor",
            font=dict(size=15, color=ORANGE, weight="bold"),
            x=0.02,
        ),
        height=380,
    )
    return fig


def render_charts(df: pd.DataFrame) -> None:
    """
    Renderiza todos os gráficos do dashboard em abas.
    """
    if df.empty:
        return

    tab1, tab2, tab3, tab4 = st.tabs([
        "📊 Por Produto Base",
        "📈 Distribuição",
        "🏪 Por Fornecedor",
        "📅 Temporal",
    ])

    with tab1:
        st.plotly_chart(
            _category_bar_chart(df),
            use_container_width=True,
            config={"displayModeBar": False},
        )

    with tab2:
        st.plotly_chart(
            _price_distribution_chart(df),
            use_container_width=True,
            config={"displayModeBar": False},
        )

    with tab3:
        st.plotly_chart(
            _supplier_comparison_chart(df),
            use_container_width=True,
            config={"displayModeBar": False},
        )

    with tab4:
        fig_time = _temporal_line_chart(df)
        if fig_time:
            st.plotly_chart(
                fig_time,
                use_container_width=True,
                config={"displayModeBar": False},
            )
        else:
            st.info(
                "📅 O gráfico temporal requer dados coletados em **múltiplas datas**. "
                "Continue coletando dados para visualizar a evolução histórica de preços."
            )
