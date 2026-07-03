"""
Componente Sidebar — Filtros avançados, design Apple-like.
As opções dos filtros são populadas com dados pré-agregados do MongoDB
(distinct queries) em vez de derivados do DataFrame completo.
"""
import streamlit as st

from utils.formatters import source_display_name


def render_sidebar(sidebar_options: dict) -> dict:
    """
    Renderiza a sidebar com todos os filtros avançados.

    Args:
        sidebar_options: resultado de fetch_sidebar_options() contendo:
            {categories, sources, locations, price_min, price_max}

    Returns:
        dict com os valores de todos os filtros ativos.
    """
    # Traduz sources técnicas para nomes amigáveis
    raw_sources    = sidebar_options.get("sources", [])
    source_map     = {source_display_name(s): s for s in raw_sources}
    friendly_names = sorted(source_map.keys())

    categories = sidebar_options.get("categories", [])
    locations  = sidebar_options.get("locations", [])
    p_min      = float(sidebar_options.get("price_min", 0.0))
    p_max      = float(sidebar_options.get("price_max", 9999.0))
    if p_min == p_max:
        p_max = p_min + 1.0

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
            '<p class="section-label">Busca por Produto</p>',
            unsafe_allow_html=True,
        )
        keyword = st.text_input(
            label="Busca por produto",
            placeholder="Ex: Leite, Coca-Cola, Arroz…",
            value=st.session_state.get("keyword", ""),
            label_visibility="collapsed",
            key="keyword_input",
        )

        st.divider()

        # --- Faixa de preço ---
        st.markdown(
            '<p class="section-label">Faixa de Preço</p>',
            unsafe_allow_html=True,
        )
        price_range = st.slider(
            label="Faixa de preço",
            min_value=p_min,
            max_value=p_max,
            value=(
                max(p_min, st.session_state.get("price_min", p_min)),
                min(p_max, st.session_state.get("price_max", p_max)),
            ),
            step=0.50,
            format="R$ %.2f",
            label_visibility="collapsed",
            key="price_slider",
        )

        st.divider()

        # --- Produto Base (desc_ref) ---
        st.markdown(
            '<p class="section-label">Produto Base</p>',
            unsafe_allow_html=True,
        )
        selected_categories = st.multiselect(
            label="Produto Base",
            options=categories,
            default=[c for c in st.session_state.get("categories", []) if c in categories],
            placeholder="Todos os produtos…",
            label_visibility="collapsed",
            key="categories_select",
        )

        st.divider()

        # --- Fornecedores / Fonte ---
        st.markdown(
            '<p class="section-label">Fornecedor</p>',
            unsafe_allow_html=True,
        )
        selected_friendly = st.multiselect(
            label="Fornecedores",
            options=friendly_names,
            default=[
                fn for fn in st.session_state.get("_selected_friendly_sources", [])
                if fn in friendly_names
            ],
            placeholder="Todos os mercados…",
            label_visibility="collapsed",
            key="sources_select",
        )
        # Converte de volta para os nomes técnicos usados no MongoDB
        selected_sources = [source_map[fn] for fn in selected_friendly if fn in source_map]

        st.divider()

        # --- Localização ---
        st.markdown(
            '<p class="section-label">Localização</p>',
            unsafe_allow_html=True,
        )
        selected_locations = st.multiselect(
            label="Localização",
            options=locations,
            default=[l for l in st.session_state.get("locations", []) if l in locations],
            placeholder="Todas as cidades…",
            label_visibility="collapsed",
            key="locations_select",
        )

        # --- Botão de atualização manual ---
        st.divider()
        if st.button(
            "Atualizar dados",
            use_container_width=True,
            help="Recarrega os dados do banco MongoDB.",
        ):
            st.cache_data.clear()
            st.rerun()

        # --- Rodapé da sidebar ---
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

    # Persiste no session_state
    st.session_state["keyword"]  = keyword
    st.session_state["price_min"] = price_range[0]
    st.session_state["price_max"] = price_range[1]
    st.session_state["categories"] = selected_categories
    st.session_state["_selected_friendly_sources"] = selected_friendly
    st.session_state["locations"] = selected_locations

    return {
        "keyword":     keyword,
        "price_range": price_range,
        "categories":  selected_categories,
        "sources":     selected_sources,
        "locations":   selected_locations,
    }
