"""
Banco de Preços ALTA/CNPq — Dashboard Principal
Aplicação Streamlit para visualização e busca avançada dos dados coletados pelo CNPQ-ETL.

Arquitetura de carregamento (v3 — aggregation-first):
  1. fetch_sidebar_options()        → opções dos dropdowns via $group (< 100 ms)
  2. render_sidebar()               → usuário define filtros
  3. fetch_dashboard_aggregates()   → stats + dados dos gráficos via pipeline
                                      (~200–500 ms, cacheado 5 min por conjunto de filtros)
  4. render_data_table(filters)     → busca 50 docs/página server-side

  Nenhum documento bruto completo é carregado na memória do cliente.
  Múltiplos usuários compartilham o mesmo cache de agregação.

Execução (a partir da raiz do projeto):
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
# Configuração da página (DEVE ser o primeiro comando Streamlit)
# ==============================================================================
st.set_page_config(
    page_title='Banco de Preços · ALTA/CNPq',
    page_icon='💰',
    layout='wide',
    initial_sidebar_state='expanded',
    menu_items={
        'About': (
            '## Banco de Preços ALTA/CNPq\n\n'
            'Dashboard de monitoramento de preços de supermercados do Nordeste Brasileiro.\n\n'
            '**Projeto:** ALTA/CNPq · **Lab:** LEMA/UFPB'
        ),
    },
)

# ==============================================================================
# Injeção de CSS customizado
# ==============================================================================
_CSS_PATH = _DASHBOARD_DIR / 'styles' / 'main.css'
with open(_CSS_PATH, encoding='utf-8') as _f:
    st.markdown(f'<style>{_f.read()}</style>', unsafe_allow_html=True)


# ==============================================================================
# Autenticação Simples (st.secrets)
# ==============================================================================
def check_password():
    """Retorna True se a senha inserida estiver correta."""

    def password_entered():
        if st.session_state['password_input'] == st.secrets.get('password', 'lema123'):
            st.session_state['password_correct'] = True
            del st.session_state['password_input']
        else:
            st.session_state['password_correct'] = False

    if st.session_state.get('password_correct', False):
        return True

    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.markdown('<br><br><br>', unsafe_allow_html=True)
        st.markdown(
            """
            <div style="text-align:center; margin-bottom: 2rem;">
                <div style="
                    font-size: 2.2rem;
                    font-weight: 800;
                    background: linear-gradient(135deg, #F77709, #CD480B);
                    -webkit-background-clip: text;
                    -webkit-text-fill-color: transparent;
                    background-clip: text;
                    letter-spacing: -0.02em;
                    display: block;
                    line-height: 1.6;
                    padding: 15px 0;
                    margin: 0 auto;
                    overflow: visible;
                ">💰 Banco de Preços</div>
                <div style="color: #8da0cc; font-size: 0.9rem; margin-top: 0.5rem; line-height:1.6;">
                    <span style="color:#F77709; font-weight:700;">ALTA/CNPq</span>
                    &nbsp;·&nbsp; LEMA/UFPB
                </div>
            </div>
            <div style="text-align:center; margin-bottom: 1rem;">
                <h3 style="color:#F77709; font-size: 1.2rem; margin-bottom: 0.5rem;">🔒 Acesso Restrito</h3>
                <p style="color:#8da0cc; font-size: 0.85rem;">Por favor, insira a senha para acessar a plataforma.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.text_input(
            'Senha',
            type='password',
            on_change=password_entered,
            key='password_input',
            label_visibility='collapsed',
            placeholder='Digite a senha...',
        )
        if (
            'password_correct' in st.session_state
            and not st.session_state['password_correct']
        ):
            st.error('😕 Senha incorreta.')

    return False


if not check_password():
    st.stop()

# Imports pós-autenticação
from components.charts import render_charts                    # noqa: E402
from components.data_table import render_data_table            # noqa: E402
from components.metrics_cards import render_metrics            # noqa: E402
from components.sidebar import render_sidebar                  # noqa: E402
from db.aggregations import _cache_key, fetch_dashboard_aggregates, fetch_sidebar_options  # noqa: E402
from db.mongo_client import get_collection_stats, test_connection  # noqa: E402

# ==============================================================================
# Estado inicial da sessão
# ==============================================================================
def _init_session_state():
    defaults = {
        'keyword':    '',
        'price_min':  0.0,
        'price_max':  9999.0,
        'categories': [],
        'sources':    [],
        'locations':  [],
        'table_page': 1,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


_init_session_state()

# ==============================================================================
# Sidebar options (distinct queries — ultra rápido)
# ==============================================================================
sidebar_opts = fetch_sidebar_options()

# ==============================================================================
# Sidebar — Filtros avançados
# ==============================================================================
filters = render_sidebar(sidebar_opts)

# ==============================================================================
# Agregações do dashboard (métricas + gráficos)
# Duas chamadas: com filtros e sem filtros (para calcular deltas)
# ==============================================================================
fk          = _cache_key(filters)
fk_full     = _cache_key({})  # sem filtros

with st.spinner('Calculando estatísticas…'):
    agg_filtered = fetch_dashboard_aggregates(fk, filters)
    agg_full     = fetch_dashboard_aggregates(fk_full, {})

# ==============================================================================
# HEADER — Título + status da conexão
# ==============================================================================
header_col, status_col = st.columns([3, 1])

with header_col:
    st.markdown('<br>', unsafe_allow_html=True)
    st.markdown(
        """
        <div style="display:flex; align-items:center; gap:0.8rem; flex-wrap:wrap;">
            <div>
                <h1 class="dashboard-title">💰 Banco de Preços</h1>
                <p style="
                    color:#8da0cc;
                    font-size:0.82rem;
                    margin-top:0.25rem;
                    margin-bottom:0;
                    line-height:1.5;
                ">
                    Monitoramento automatizado de preços de supermercados do Nordeste Brasileiro
                    <br class="mobile-break" style="display:none;">
                    <span class="desktop-sep">&nbsp;·&nbsp;</span>
                    <span style="color:#F77709; font-weight:600;">ALTA/CNPq</span>
                    &nbsp;·&nbsp;
                    <span style="color:#8da0cc;">LEMA/UFPB</span>
                </p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with status_col:
    st.markdown(
        "<div style='margin-top:0.8rem; text-align:right;'>", unsafe_allow_html=True
    )

    if test_connection():
        stats = get_collection_stats()
        total_docs = stats.get('total', 0)
        st.markdown(
            f"""
            <div class="status-badge status-mongo" style="justify-content:flex-end; float:right;">
                🟢 MongoDB &nbsp;·&nbsp; {total_docs:,} docs
            </div>
            """.replace(',', '.'),
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            """
            <div class="status-badge status-json" style="float:right;">
                🟡 Modo JSON Local
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown('</div>', unsafe_allow_html=True)

st.markdown(
    "<hr style='border:none; border-top:1px solid rgba(247,119,9,0.2);"
    " margin:1rem 0 1.4rem; clear:both;'>",
    unsafe_allow_html=True,
)

# ==============================================================================
# Verifica se há dados
# ==============================================================================
if agg_full.get("price_stats", {}).get("count", 0) == 0:
    st.error(
        '❌ **Nenhum dado encontrado.**\n\n'
        'Verifique se o MongoDB está rodando e possui dados, ou se os arquivos JSON '
        'estão presentes em `data/final/`.\n\n'
        'Para inserir dados no MongoDB, execute:\n'
        '```bash\n'
        'python dashboard/seed_mongo.py\n'
        '```'
    )
    st.stop()

# ==============================================================================
# SEÇÃO 1 — Cards de Métricas
# ==============================================================================
st.markdown(
    '<p class="section-label">📊 Resumo Estatístico</p>', unsafe_allow_html=True
)
render_metrics(agg_filtered, agg_full)

st.markdown('<br>', unsafe_allow_html=True)

# ==============================================================================
# SEÇÃO 2 — Tabela de dados (paginação server-side)
# ==============================================================================
render_data_table(filters)

st.markdown('<br>', unsafe_allow_html=True)

# ==============================================================================
# SEÇÃO 3 — Gráficos (Abas)
# ==============================================================================
st.markdown('<p class="section-label">📉 Análise Visual</p>', unsafe_allow_html=True)
st.caption(
    '💡 **Dica:** Os gráficos ficam mais precisos quando você seleciona um ou mais '
    '**Produtos Base** no filtro lateral.'
)

with st.container():
    render_charts(agg_filtered)

st.markdown('<br>', unsafe_allow_html=True)

# ==============================================================================
# SEÇÃO 4 — Análise Detalhada por Produto Base
# ==============================================================================
st.markdown(
    '<p class="section-label">🔬 Análise Detalhada por Produto Base</p>',
    unsafe_allow_html=True,
)

cat_df = agg_filtered.get("category_stats")
if cat_df is not None and not cat_df.empty:
    import pandas as pd  # noqa: E402

    display_cat = cat_df.copy()
    display_cat = display_cat.rename(columns={
        "desc_ref": "Produto Base",
        "count":    "Qtd",
        "min":      "Mínimo",
        "mean":     "Médio",
        "max":      "Máximo",
    })
    for col in ["Mínimo", "Médio", "Máximo"]:
        if col in display_cat.columns:
            display_cat[col] = display_cat[col].apply(lambda v: f"R$ {v:.2f}")

    st.dataframe(
        display_cat,
        use_container_width=True,
        hide_index=True,
        height=min(500, len(display_cat) * 35 + 50),
    )

# ==============================================================================
# FOOTER
# ==============================================================================
total_count = agg_full.get("price_stats", {}).get("count", 0)
st.markdown(
    f"""
    <div style="
        margin-top: 3rem;
        padding: 1.2rem 0;
        border-top: 1px solid rgba(247,119,9,0.15);
        text-align: center;
        color: #8da0cc;
        font-size: 0.72rem;
    ">
        <span style="color: #F77709; font-weight: 700;">Banco de Preços · ALTA/CNPq</span>
        &nbsp;·&nbsp; Laboratório de Estudos em Modelagem Aplicada (LEMA) · UFPB
        &nbsp;·&nbsp; {total_count:,} produtos no banco
        &nbsp;·&nbsp; Fonte: <b>MongoDB</b>
    </div>
    """.replace(',', '.'),
    unsafe_allow_html=True,
)
