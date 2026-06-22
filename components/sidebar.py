"""
Componente Sidebar — Filtros avançados do Banco de Preços.
"""
import pandas as pd
import streamlit as st


def render_sidebar(df: pd.DataFrame) -> dict:
    """
    Renderiza a sidebar com todos os filtros avançados.
    Usa st.session_state para manter estado entre interações.

    Args:
        df: DataFrame completo (não filtrado) para popular os selects.

    Returns:
        dict com os valores de todos os filtros ativos.
    """
    with st.sidebar:
        # --- Logo / Header ---
        st.markdown(
            """
            <div style="text-align:center; margin-bottom: 1.2rem;">
                <div style="
                    font-size: 1.4rem;
                    font-weight: 800;
                    background: linear-gradient(135deg, #F77709, #CD480B);
                    -webkit-background-clip: text;
                    -webkit-text-fill-color: transparent;
                    background-clip: text;
                    letter-spacing: -0.02em;
                ">💰 Banco de Preços</div>
                <div style="color: #8da0cc; font-size: 0.72rem; margin-top: 0.3rem; line-height:1.6;">
                    <span style="color:#F77709; font-weight:600;">ALTA/CNPq</span><br>
                    LEMA · UFPB
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.divider()

        # --- Busca por palavra-chave ---
        st.markdown('<p class="section-label">🔍 Busca por Produto</p>', unsafe_allow_html=True)
        keyword = st.text_input(
            label="Busca por produto",
            placeholder="Ex: Leite, Coca-Cola, Arroz…",
            value=st.session_state.get("keyword", ""),
            label_visibility="collapsed",
            key="keyword_input",
        )

        st.divider()

        # --- Faixa de preço ---
        st.markdown('<p class="section-label">💲 Faixa de Preço</p>', unsafe_allow_html=True)
        if not df.empty and "price" in df.columns:
            p_min = float(df["price"].min())
            p_max = float(df["price"].max())
            # Garante que min != max para o slider
            if p_min == p_max:
                p_max = p_min + 1.0
            price_range = st.slider(
                label="Faixa de preço",
                min_value=p_min,
                max_value=p_max,
                value=(
                    st.session_state.get("price_min", p_min),
                    st.session_state.get("price_max", p_max),
                ),
                step=0.50,
                format="R$ %.2f",
                label_visibility="collapsed",
                key="price_slider",
            )
        else:
            price_range = (0.0, 9999.0)

        st.divider()

        # --- Produto Base (desc_ref) ---
        st.markdown('<p class="section-label">🏷️ Produto Base / Referência</p>', unsafe_allow_html=True)
        categories_available = (
            sorted(df["desc_ref"].dropna().unique().tolist()) if not df.empty else []
        )
        selected_categories = st.multiselect(
            label="Produto Base",
            options=categories_available,
            default=st.session_state.get("categories", []),
            placeholder="Todos os produtos base…",
            label_visibility="collapsed",
            key="categories_select",
        )

        st.divider()

        # --- Fornecedores / Fonte ---
        st.markdown('<p class="section-label">🏪 Fornecedor / Mercado</p>', unsafe_allow_html=True)
        sources_available = (
            sorted(df["fornecedor"].dropna().unique().tolist()) if not df.empty else []
        )
        selected_sources = st.multiselect(
            label="Fornecedores",
            options=sources_available,
            default=st.session_state.get("sources", []),
            placeholder="Todos os fornecedores…",
            label_visibility="collapsed",
            key="sources_select",
        )

        st.divider()

        # --- Localização ---
        st.markdown('<p class="section-label">📍 Localização</p>', unsafe_allow_html=True)
        locations_available = (
            sorted(df["location"].dropna().unique().tolist()) if not df.empty else []
        )
        selected_locations = st.multiselect(
            label="Localização",
            options=locations_available,
            default=st.session_state.get("locations", []),
            placeholder="Todas as localidades…",
            label_visibility="collapsed",
            key="locations_select",
        )

        # --- Botão de atualização manual ---
        st.divider()
        if st.button(
            "🔄 Atualizar dados",
            use_container_width=True,
            help="Recarrega os dados do banco MongoDB (ou JSON local).",
        ):
            # Sinaliza para o app.py forçar o reload na próxima rerun
            st.session_state["_force_reload"] = True
            # Limpa o DataFrame em cache para garantir a recarga
            st.session_state.pop("_df_full", None)
            st.session_state.pop("_data_source", None)
            st.rerun()

        # --- Rodapé da sidebar ---
        st.markdown(
            """
            <div style="
            margin-top: 2rem;
            padding-top: 1rem;
            border-top: 1px solid rgba(247,119,9,0.2);
            text-align: center;
            color: #8da0cc;
            font-size: 0.68rem;
            line-height: 1.7;
        ">
            Dados coletados automaticamente<br>
            pelo pipeline <span style="color:#F77709">ALTA/CNPq</span><br>
            LEMA · UFPB
        </div>
            """,
            unsafe_allow_html=True,
        )

    # Persiste no session_state
    st.session_state["keyword"] = keyword
    st.session_state["price_min"] = price_range[0]
    st.session_state["price_max"] = price_range[1]
    st.session_state["categories"] = selected_categories
    st.session_state["sources"] = selected_sources
    st.session_state["locations"] = selected_locations

    return {
        "keyword": keyword,
        "price_range": price_range,
        "categories": selected_categories,
        "sources": selected_sources,
        "locations": selected_locations,
    }
