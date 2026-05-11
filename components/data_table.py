"""
Componente de Tabela de Dados — Exibe os preços com formatação customizada.
"""
import pandas as pd
import streamlit as st

from utils.formatters import fmt_brl, truncate

@st.cache_data(show_spinner=False)
def convert_df_to_csv(df: pd.DataFrame) -> bytes:
    """Gera CSV de forma parseada e com cache para evitar lentidão no rerender."""
    return df.to_csv(index=False).encode("utf-8")


def render_data_table(df: pd.DataFrame) -> None:
    """
    Renderiza a tabela de dados com formatação customizada e paginação.
    Exibe colunas selecionadas em ordem lógica com labels amigáveis.
    """
    if df.empty:
        st.info("Nenhum produto encontrado para os filtros aplicados.")
        return

    # --- Constrói DataFrame de exibição ---
    display_cols = {
        "description": "Descrição",
        "codg_item": "Cód. Produto",
        "desc_ref": "Produto Base",
        "fornecedor": "Fornecedor",
        "location": "Localidade",
        "price": "Preço (R$)",
        "und_val": "Qtd.",
        "und_med": "Unid.",
        "preco_kg": "R$/kg",
        "match_score": "Relevância",
        "year_month": "Mês Referência",
    }

    # Seleciona apenas colunas que existem no df
    available = {k: v for k, v in display_cols.items() if k in df.columns}
    display_df = df[list(available.keys())].copy()
    display_df = display_df.rename(columns=available)

    # Formatações específicas
    if "Descrição" in display_df.columns:
        display_df["Descrição"] = display_df["Descrição"].apply(truncate)

    if "Cód. Produto" in display_df.columns:
        display_df["Cód. Produto"] = display_df["Cód. Produto"].apply(
            lambda v: f"{int(v)}" if pd.notna(v) else "—"
        )

    if "Produto Base" in display_df.columns:
        display_df["Produto Base"] = display_df["Produto Base"].apply(
            lambda v: str(v).strip() if pd.notna(v) and str(v).strip() != "" else "—"
        )

    if "Preço (R$)" in display_df.columns:
        display_df["Preço (R$)"] = display_df["Preço (R$)"].apply(fmt_brl)

    if "R$/kg" in display_df.columns:
        display_df["R$/kg"] = display_df["R$/kg"].apply(
            lambda v: fmt_brl(v) if pd.notna(v) else "—"
        )

    if "Mês Referência" in display_df.columns:
        display_df["Mês Referência"] = display_df["Mês Referência"].apply(
            lambda v: str(v) if pd.notna(v) else "—"
        )

    if "Relevância" in display_df.columns:
        display_df["Relevância"] = display_df["Relevância"].apply(
            lambda v: f"{v:.0%}" if pd.notna(v) else "—"
        )

    if "Qtd." in display_df.columns:
        display_df["Qtd."] = display_df["Qtd."].apply(
            lambda v: f"{v:g}" if pd.notna(v) else "—"
        )

    # --- Pesquisa Global ---
    st.markdown('<p class="section-label" style="margin-top:2rem; margin-bottom:0.2rem;">🔍 Filtrar nos Resultados</p>', unsafe_allow_html=True)
    st.caption("💡 **Nota:** A coluna **Relevância** indica a probabilidade (chance) de que o produto coletado corresponda de fato ao **Produto Base** classificado.")
    
    search_query = st.text_input(
        "Busca textual",
        placeholder="Pesquisar por nome, código, localidade, preço, etc...",
        label_visibility="collapsed"
    )

    filtered_df = display_df.copy()
    if search_query:
        search_query = search_query.lower()
        # Busca vetorizada e otimizada: checa colunas específicas ao invés de concatenar tudo 
        mask = pd.Series(False, index=filtered_df.index)
        search_cols = ["Descrição", "Cód. Produto", "Produto Base", "Fornecedor", "Localidade", "Preço (R$)"]
        for col in search_cols:
            if col in filtered_df.columns:
                mask |= filtered_df[col].astype(str).str.lower().str.contains(search_query, regex=False)
        filtered_df = filtered_df[mask]

    # --- Header da seção ---
    col_hdr, col_info = st.columns([3, 1])
    with col_hdr:
        st.markdown(
            '<p class="section-label" style="margin-top:1rem;">📋 Listagem de Produtos</p>',
            unsafe_allow_html=True,
        )
    with col_info:
        st.markdown(
            f'<div style="text-align:right; color:#8da0cc; font-size:0.8rem; '
            f'padding-top:1.15rem;">'
            f'<b style="color:#F77709">{len(filtered_df):,}</b> registros'.replace(",", ".")
            + "</div>",
            unsafe_allow_html=True,
        )

    # --- Paginação ---
    PAGE_SIZE = 50
    total_pages = max(1, (len(filtered_df) - 1) // PAGE_SIZE + 1)

    if total_pages > 1:
        col_pg_l, col_pg_c, col_pg_r = st.columns([1, 2, 1])
        with col_pg_c:
            if total_pages > 1:
                # Criamos 5 colunas para centralizar os botões e o texto no meio
                col_prev, col_text, col_next = st.columns([1, 2, 1])
                
                current_page = st.session_state.get("table_page", 1)

                with col_prev:
                    if st.button("⬅️", use_container_width=True, disabled=(current_page <= 1)):
                        st.session_state["table_page"] = current_page - 1
                        st.rerun()

                with col_text:
                    st.markdown(
                        f"<div style='text-align: center; padding-top: 5px; color: #8da0cc;'>"
                        f"Página <b>{current_page}</b> de {total_pages}"
                        f"</div>", 
                        unsafe_allow_html=True
                    )

                with col_next:
                    if st.button("➡️", use_container_width=True, disabled=(current_page >= total_pages)):
                        st.session_state["table_page"] = current_page + 1
                        st.rerun()
                
                page = st.session_state["table_page"]
            else:
                page = 1
            st.session_state["table_page"] = page
    else:
        page = 1

    start_idx = (page - 1) * PAGE_SIZE
    end_idx = start_idx + PAGE_SIZE
    page_df = filtered_df.iloc[start_idx:end_idx]

    st.dataframe(page_df, use_container_width=True)

    # --- Export CSV ---
    csv_data = convert_df_to_csv(filtered_df)
    st.download_button(
        label="⬇️ Exportar Dados",
        data=csv_data,
        file_name="banco_precos_export.csv",
        mime="text/csv",
        key="export_csv",
    )
