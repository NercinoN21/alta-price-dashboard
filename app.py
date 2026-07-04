"""
Banco de Preços ALTA/CNPq — Dashboard Principal (Data Storytelling)

Jornada de leitura top-down:
  1. EXECUTIVE SUMMARY  → KPIs + Smart Narrative (visão macro)
  2. ANÁLISE TÁTICA     → Gráficos com perguntas de negócio
  3. DETALHE GRANULAR   → Tabela de dados paginada

Arquitetura:
  - Aggregation-first: zero docs brutos carregados
  - Cache global multi-usuário (5 min TTL)
  - Paginação server-side na tabela

Execução:
    streamlit run dashboard/app.py
"""

import sys
from pathlib import Path

_DASHBOARD_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _DASHBOARD_DIR.parent
for _p in [str(_ROOT_DIR), str(_DASHBOARD_DIR)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st  # noqa: E402

# ==============================================================================
# Configuração da página
# ==============================================================================
st.set_page_config(
    page_title="Banco de Preços · ALTA/CNPq",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
    menu_items={
        "About": (
            "## Banco de Preços ALTA/CNPq\n\n"
            "Monitoramento de preços de supermercados do Nordeste Brasileiro.\n\n"
            "**Projeto:** ALTA/CNPq · **Lab:** LEMA/UFPB"
        ),
    },
)

# ==============================================================================
# CSS
# ==============================================================================
_CSS_PATH = _DASHBOARD_DIR / "styles" / "main.css"
with open(_CSS_PATH, encoding="utf-8") as _f:
    st.markdown(f"<style>{_f.read()}</style>", unsafe_allow_html=True)


# ==============================================================================
# LOGIN — Cinematográfico
# ==============================================================================
def check_password():
    def password_entered():
        if st.session_state["password_input"] == st.secrets.get("password", "lema123"):
            st.session_state["password_correct"] = True
            del st.session_state["password_input"]
        else:
            st.session_state["password_correct"] = False

    if st.session_state.get("password_correct", False):
        return True

    # Orbs animados
    st.markdown(
        '<div class="login-orb login-orb-1"></div>'
        '<div class="login-orb login-orb-2"></div>'
        '<div class="login-orb login-orb-3"></div>',
        unsafe_allow_html=True,
    )

    _, center, _ = st.columns([1, 1.5, 1])
    with center:
        st.markdown("<br><br><br>", unsafe_allow_html=True)
        st.markdown(
            """
            <div class="login-card">
                <div class="login-logo">💰</div>
                <div class="login-title">Banco de Preços</div>
                <div class="login-sub">
                    <span style="color:#F77709; font-weight:600;">ALTA/CNPq</span>
                    &nbsp;·&nbsp; LEMA/UFPB
                </div>
                <div class="login-access">
                    <div class="login-access-title">Bem-vindo</div>
                    <div class="login-access-sub">Insira a senha para acessar a plataforma</div>
                </div>
            """,
            unsafe_allow_html=True,
        )
        st.text_input(
            "Senha",
            type="password",
            on_change=password_entered,
            key="password_input",
            label_visibility="collapsed",
            placeholder="Digite a senha de acesso…",
        )
        if (
            "password_correct" in st.session_state
            and not st.session_state["password_correct"]
        ):
            st.error("Senha incorreta. Tente novamente.")
        st.markdown("</div>", unsafe_allow_html=True)

    return False


if not check_password():
    st.stop()

# ==============================================================================
# Imports pós-autenticação
# ==============================================================================
from components.charts import render_charts  # noqa: E402
from components.data_table import render_data_table  # noqa: E402
from components.sidebar import render_sidebar  # noqa: E402
from components.smart_narrative import render_executive_summary  # noqa: E402
from db.aggregations import (  # noqa: E402
    _cache_key,
    fetch_dashboard_aggregates,
    fetch_sidebar_options,
)
from db.mongo_client import get_collection_stats, test_connection  # noqa: E402


# ==============================================================================
# Session state
# ==============================================================================
def _init():
    for k, v in {
        "keyword": "",
        "categories": [],
        "sources": [],
        "locations": [],
        "states": [],
        "table_page": 1,
    }.items():
        if k not in st.session_state:
            st.session_state[k] = v


_init()

# ==============================================================================
# Sidebar + Agregações
# ==============================================================================
# sidebar_opts_full traz TODAS as opções (sem filtros) — usado como base
# para resolver nomes amigáveis de fornecedores.
sidebar_opts_full = fetch_sidebar_options()
# A sidebar renderiza e devolve os filtros escolhidos; internamente ela
# chama fetch_sidebar_options com os filtros parciais para ser reativa.
filters = render_sidebar(sidebar_opts_full)

fk = _cache_key(filters)
fk_full = _cache_key({})

# Loading temático alinhado ao design do projeto
_loading_placeholder = st.empty()
_loading_placeholder.markdown(
    """
    <div style="
        display:flex; flex-direction:column; align-items:center;
        justify-content:center; gap:1rem;
        padding: 3rem 1rem;
        animation: fadeIn 0.4s ease both;
    ">
        <div style="font-size:2.4rem; animation: float 2s ease-in-out infinite;">💰</div>
        <div style="
            font-size:0.82rem; font-weight:600; color:#F77709;
            letter-spacing:0.12em; text-transform:uppercase;
        ">Carregando dados</div>
        <div style="
            font-size:0.68rem; color:#5c6785; text-align:center;
            max-width:260px; line-height:1.7;
        ">
            Consultando o banco de preços<br>
            <span style="color:#4e5873;">ALTA/CNPq · LEMA/UFPB</span>
        </div>
        <div style="
            width:180px; height:3px; border-radius:99px;
            background: linear-gradient(90deg, #F77709, #ff9f43, #F77709);
            background-size: 200% 100%;
            animation: shimmer 1.6s linear infinite;
        "></div>
    </div>
    """,
    unsafe_allow_html=True,
)

agg_filtered = fetch_dashboard_aggregates(fk, filters)
agg_full = fetch_dashboard_aggregates(fk_full, {})

_loading_placeholder.empty()

# ==============================================================================
# HEADER
# ==============================================================================
h_left, h_right = st.columns([4, 1])

with h_left:
    st.markdown(
        """
        <div style="animation: fadeInUp 0.5s cubic-bezier(0.4,0,0.2,1) both;">
            <h1 class="dashboard-title">Banco de Preços</h1>
            <p style="color:#8a95b8; font-size:0.76rem; margin-top:0.3rem; margin-bottom:0; font-weight:400;">
                Monitoramento de preços · Supermercados do Nordeste
                <span class="desktop-sep">&nbsp;·&nbsp;</span>
                <span style="color:#F77709; font-weight:500;">ALTA/CNPq</span>
                &nbsp;·&nbsp; LEMA/UFPB
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with h_right:
    st.markdown(
        "<div style='padding-top:0.8rem; text-align:right;'>", unsafe_allow_html=True
    )
    if test_connection():
        stats = get_collection_stats()
        td = stats.get("total", 0)
        st.markdown(
            f'<div class="status-badge status-mongo" style="float:right;">'
            f'<span style="font-size:0.45rem;">●</span> MongoDB · {td:,} docs</div>'.replace(
                ",", "."
            ),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="status-badge status-json" style="float:right;">'
            '<span style="font-size:0.45rem;">●</span> Modo Local</div>',
            unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

st.markdown('<hr class="clean-sep">', unsafe_allow_html=True)

# ==============================================================================
# Sem dados?
# ==============================================================================
if agg_full.get("price_stats", {}).get("count", 0) == 0:
    st.error(
        "**Nenhum dado encontrado.** Execute: `python dashboard/seed_mongo_csv.py`"
    )
    st.stop()

# ==============================================================================
# ╔══════════════════════════════════════════════════════════════╗
# ║  NÍVEL 1 — VISÃO EXECUTIVA (Macro)                         ║
# ║  KPIs + Smart Narrative                                     ║
# ╚══════════════════════════════════════════════════════════════╝
# ==============================================================================
render_executive_summary(agg_filtered, agg_full)

st.markdown('<div style="height:2rem;"></div>', unsafe_allow_html=True)

# ==============================================================================
# ╔══════════════════════════════════════════════════════════════╗
# ║  NÍVEL 2 — ANÁLISE TÁTICA (Gráficos com perguntas)         ║
# ║  Cada gráfico responde a uma pergunta de negócio clara      ║
# ╚══════════════════════════════════════════════════════════════╝
# ==============================================================================
st.markdown(
    '<div class="section-header">'
    '<span class="title">Análise Tática</span>'
    '<span class="subtitle">Clique nos filtros laterais para explorar os dados</span>'
    "</div>",
    unsafe_allow_html=True,
)

with st.container():
    render_charts(agg_filtered)

st.markdown('<div style="height:2rem;"></div>', unsafe_allow_html=True)

# ==============================================================================
# ╔══════════════════════════════════════════════════════════════╗
# ║  NÍVEL 3 — DETALHE GRANULAR (Tabela + Detalhamento)         ║
# ║  Dados brutos para quem quer ir a fundo                     ║
# ╚══════════════════════════════════════════════════════════════╝
# ==============================================================================
render_data_table(filters)

# ==============================================================================
# FOOTER
# ==============================================================================
tc = agg_full.get("price_stats", {}).get("count", 0)
st.markdown(
    f"""
    <div style="
        margin-top:3rem; padding:1rem 0;
        border-top:1px solid rgba(255,255,255,0.04);
        text-align:center; color:#4e5873;
        font-size:0.65rem; letter-spacing:0.03em;
        animation: fadeIn 1s ease both; animation-delay:0.5s;
    ">
        <span style="color:#F77709; font-weight:600;">Banco de Preços
        &nbsp;·&nbsp; ALTA/CNPq · LEMA/UFPB
        &nbsp;·&nbsp; {tc:,} registros</span>
    </div>
    """.replace(",", "."),
    unsafe_allow_html=True,
)
