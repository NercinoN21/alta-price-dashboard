"""
Componente Sidebar — Filtros avançados, design Apple-like.

Reatividade automática:
  Cada widget usa `on_change` para gravar o novo valor no session_state e
  acionar `st.rerun()` imediatamente — assim as outras listas se atualizam
  sem precisar clicar em nenhum botão.

O filtro de localidade opera por estado (texto antes da primeira vírgula
no campo location do MongoDB).
"""

import streamlit as st

from db.aggregations import _cache_key, fetch_sidebar_options
from utils.formatters import source_display_name


# ── Callbacks de reatividade ──────────────────────────────────────────────────

def _on_change_categories():
    st.session_state["categories"] = st.session_state.get("categories_select", [])
    st.rerun()


def _on_change_sources():
    st.session_state["_selected_friendly_sources"] = st.session_state.get("sources_select", [])
    st.rerun()


def _on_change_states():
    st.session_state["states"] = st.session_state.get("states_select", [])
    st.rerun()


def _on_change_keyword():
    st.session_state["keyword"] = st.session_state.get("keyword_input", "")
    st.rerun()


# ── Render principal ──────────────────────────────────────────────────────────

def render_sidebar(sidebar_opts_full: dict) -> dict:
    """
    Renderiza a sidebar com todos os filtros avançados.

    Os filtros são reativos: ao selecionar qualquer valor, a página é
    rerenderizada imediatamente e as outras listas se atualizam com base
    no contexto atual.

    Args:
        sidebar_opts_full: resultado de fetch_sidebar_options() sem filtros,
            usado para resolver nomes amigáveis de fontes.

    Returns:
        dict com os valores de todos os filtros ativos.
    """
    # ── Lê valores atuais da sessão ───────────────────────────────────────
    kw_val       = st.session_state.get("keyword", "")
    cats_val     = st.session_state.get("categories", [])
    friendly_val = st.session_state.get("_selected_friendly_sources", [])
    states_val   = st.session_state.get("states", [])

    # Converte nomes amigáveis → técnicos usando o mapa completo
    _raw_sources_full = sidebar_opts_full.get("sources", [])
    _source_map_full  = {source_display_name(s): s for s in _raw_sources_full}
    sources_val = [_source_map_full[fn] for fn in friendly_val if fn in _source_map_full]

    # ── Busca opções reativas (filtradas pelo contexto atual) ─────────────
    partial_filters = {
        "keyword":    kw_val,
        "categories": cats_val,
        "sources":    sources_val,
        "states":     states_val,
    }
    partial_key = _cache_key(partial_filters)
    sidebar_opts = fetch_sidebar_options(filters_key=partial_key, filters=partial_filters)

    categories     = sidebar_opts.get("categories", [])
    raw_sources    = sidebar_opts.get("sources", [])
    source_map     = {source_display_name(s): s for s in raw_sources}
    friendly_names = sorted(source_map.keys())
    states         = sidebar_opts.get("states", [])

    with st.sidebar:
        # --- Logo / Header ---
        st.markdown(
            """
            <div style="text-align:center; margin-bottom: 1.5rem; padding-top: 0.5rem;">
                <div style="font-size: 2rem; margin-bottom: 0.3rem;">💰</div>
                <div style="
                    font-size: 1.1rem;
                    font-weight: 700;
                    color: #f0f2f8;
                    letter-spacing: -0.02em;
                ">Banco de Preços</div>
                <div style="
                    color: #5c6785;
                    font-size: 0.68rem;
                    margin-top: 0.2rem;
                    font-weight: 400;
                ">
                    <span style="color:#F77709; font-weight:500;">ALTA/CNPq</span>
                    &nbsp;·&nbsp; LEMA/UFPB
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.divider()

        # --- Busca por palavra-chave ---
        st.markdown(
            '<p class="section-label">Busca por Descrição</p>',
            unsafe_allow_html=True,
        )
        st.text_input(
            label="Busca por descrição",
            placeholder="Ex: Leite, Coca-Cola, Arroz…",
            value=kw_val,
            label_visibility="collapsed",
            key="keyword_input",
            on_change=_on_change_keyword,
        )

        st.divider()

        # --- Produto Base ---
        st.markdown(
            '<p class="section-label">Produto Base</p>',
            unsafe_allow_html=True,
        )
        st.multiselect(
            label="Produto Base",
            options=categories,
            default=[c for c in cats_val if c in categories],
            placeholder="Todos os produtos…",
            label_visibility="collapsed",
            key="categories_select",
            on_change=_on_change_categories,
        )

        st.divider()

        # --- Fornecedores / Fonte ---
        st.markdown(
            '<p class="section-label">Fornecedor</p>',
            unsafe_allow_html=True,
        )
        st.multiselect(
            label="Fornecedores",
            options=friendly_names,
            default=[fn for fn in friendly_val if fn in friendly_names],
            placeholder="Todos os mercados…",
            label_visibility="collapsed",
            key="sources_select",
            on_change=_on_change_sources,
        )

        st.divider()

        # --- Localização por Estado ---
        st.markdown(
            '<p class="section-label">Estado</p>',
            unsafe_allow_html=True,
        )
        st.multiselect(
            label="Estado",
            options=states,
            default=[s for s in states_val if s in states],
            placeholder="Todos os estados…",
            label_visibility="collapsed",
            key="states_select",
            on_change=_on_change_states,
        )

        # --- Sync do banco ---
        st.divider()
        st.markdown(
            """
            <div style="
                font-size:0.6rem; color:#5c6785;
                letter-spacing:0.08em; text-transform:uppercase;
                font-weight:600; margin-bottom:0.4rem;
            ">Sincronização</div>
            <div style="
                font-size:0.62rem; color:#4e5873;
                line-height:1.6; margin-bottom:0.7rem;
            ">
                Força nova leitura do banco MongoDB,
                descartando o cache local (30 min).
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button(
            "🔃  Sincronizar com o Banco",
            use_container_width=True,
            help=(
                "Descarta o cache e busca dados atualizados diretamente "
                "do MongoDB. Use apenas quando souber que novos dados "
                "foram inseridos."
            ),
        ):
            st.cache_data.clear()
            st.rerun()

        # --- Rodapé ---
        st.markdown(
            """
            <div style="
                margin-top: 2rem;
                padding-top: 1rem;
                border-top: 1px solid rgba(255,255,255,0.04);
                text-align: center;
                color: #5c6785;
                font-size: 0.62rem;
                line-height: 1.7;
                letter-spacing: 0.02em;
            ">
                Coleta automatizada<br>
                <span style="color:#F77709">ALTA/CNPq</span> · LEMA/UFPB
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ── Lê os valores definitivos após o render ───────────────────────────
    selected_categories = st.session_state.get("categories_select", [])
    selected_friendly   = st.session_state.get("sources_select", [])
    selected_states     = st.session_state.get("states_select", [])
    keyword             = st.session_state.get("keyword_input", "")

    # Converte nomes amigáveis → técnicos para o retorno
    selected_sources = [source_map[fn] for fn in selected_friendly if fn in source_map]

    # Persiste no session_state para a próxima rodada reativa
    st.session_state["keyword"]                    = keyword
    st.session_state["categories"]                 = selected_categories
    st.session_state["_selected_friendly_sources"] = selected_friendly
    st.session_state["states"]                     = selected_states

    return {
        "keyword":    keyword,
        "categories": selected_categories,
        "sources":    selected_sources,
        "states":     selected_states,
    }
