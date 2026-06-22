"""
Componente de Tabela de Dados — paginação server-side no MongoDB.
Busca apenas 50 documentos por página diretamente do banco.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from db.aggregations import (
    _cache_key,
    fetch_all_for_export,
    fetch_raw_page,
    fetch_total_count,
)
from utils.formatters import fmt_brl, source_display_name, truncate

PAGE_SIZE = 50

# Colunas exibidas e seus rótulos amigáveis
_DISPLAY_COLS = {
    "description": "Descrição",
    "codg_item":   "Cód. Produto",
    "desc_ref":    "Produto Base",
    "fornecedor":  "Fornecedor",
    "location":    "Localidade",
    "price":       "Preço (R$)",
    "und_val":     "Qtd.",
    "und_med":     "Unid.",
    "preco_kg":    "R$/kg",
    "match_score": "Relevância",
    "year_month":  "Mês Referência",
}


def _build_display_df(records: list[dict]) -> pd.DataFrame:
    """Constrói e formata o DataFrame de exibição a partir dos registros brutos."""
    if not records:
        return pd.DataFrame()

    df = pd.DataFrame(records)

    # Adiciona fornecedor (derivado de source)
    if "source" in df.columns:
        df["fornecedor"] = df["source"].apply(source_display_name)

    # Seleciona apenas colunas disponíveis
    available = {k: v for k, v in _DISPLAY_COLS.items() if k in df.columns}
    display_df = df[list(available.keys())].copy()
    display_df = display_df.rename(columns=available)

    # Formatações
    if "Descrição" in display_df.columns:
        display_df["Descrição"] = display_df["Descrição"].apply(truncate)

    if "Cód. Produto" in display_df.columns:
        display_df["Cód. Produto"] = display_df["Cód. Produto"].apply(
            lambda v: f"{int(v)}" if pd.notna(v) else "—"
        )

    if "Produto Base" in display_df.columns:
        display_df["Produto Base"] = display_df["Produto Base"].apply(
            lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else "—"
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

    return display_df


def render_data_table(filters: dict) -> None:
    """
    Renderiza a tabela com paginação server-side:
      - Só 50 docs são transferidos do Mongo por vez
      - Filtros principais (sidebar) aplicados no servidor
      - Busca textual rápida filtra os 50 docs da página atual em memória
      - Export CSV busca todos os docs filtrados sob demanda

    Args:
        filters: dicionário de filtros da sidebar
                 (keyword, price_range, categories, sources, locations)
    """
    fk = _cache_key(filters)

    # --- Busca textual rápida (filtra a página atual em memória) ---
    st.markdown(
        '<p class="section-label" style="margin-top:2rem; margin-bottom:0.2rem;">'
        "🔍 Filtrar nos Resultados</p>",
        unsafe_allow_html=True,
    )
    st.caption(
        "💡 **Nota:** A coluna **Relevância** indica a probabilidade de que o produto "
        "coletado corresponda ao **Produto Base** classificado."
    )
    search_query = st.text_input(
        "Busca textual na página",
        placeholder="Pesquisar por nome, código, localidade, preço…",
        label_visibility="collapsed",
        key="table_search_input",
    )
    st.markdown(
        '<p class="section-label" style="margin-top:1rem;">📋 Listagem de Produtos</p>',
        unsafe_allow_html=True,
    )

    # Total de registros (server-side)
    total = fetch_total_count(fk, filters)

    if total == 0:
        st.info("Nenhum produto encontrado para os filtros aplicados.")
        return

    total_pages = max(1, (total - 1) // PAGE_SIZE + 1)

    # Contagem
    st.markdown(
        f'<div style="text-align:right; color:#8da0cc; font-size:0.8rem; margin-top:-1.5rem;">'
        f'<b style="color:#F77709">{total:,}</b> registros</div>'.replace(",", "."),
        unsafe_allow_html=True,
    )

    # --- Paginação ---
    current_page = st.session_state.get("table_page", 1)
    # Reset de página se os filtros mudaram
    if st.session_state.get("_last_filters_key") != fk:
        current_page = 1
        st.session_state["table_page"] = 1
        st.session_state["_last_filters_key"] = fk

    if total_pages > 1:
        _, col_pg_c, _ = st.columns([1, 2, 1])
        with col_pg_c:
            col_prev, col_text, col_next = st.columns([1, 2, 1])

            with col_prev:
                if st.button("⬅️", use_container_width=True, disabled=(current_page <= 1)):
                    st.session_state["table_page"] = current_page - 1
                    st.rerun()

            with col_text:
                st.markdown(
                    f"<div style='text-align:center; padding-top:5px; color:#8da0cc;'>"
                    f"Página <b>{current_page}</b> de {total_pages}</div>",
                    unsafe_allow_html=True,
                )

            with col_next:
                if st.button("➡️", use_container_width=True, disabled=(current_page >= total_pages)):
                    st.session_state["table_page"] = current_page + 1
                    st.rerun()

    page = st.session_state.get("table_page", 1)

    # --- Fetch da página atual ---
    skip = (page - 1) * PAGE_SIZE
    records = fetch_raw_page(fk, filters, skip=skip, limit=PAGE_SIZE)
    display_df = _build_display_df(records)

    # Aplica busca textual na página atual (filtragem em memória — só 50 linhas)
    if search_query and search_query.strip():
        q = search_query.strip().lower()
        search_cols = ["Descrição", "Cód. Produto", "Produto Base",
                       "Fornecedor", "Localidade", "Preço (R$)"]
        mask = pd.Series(False, index=display_df.index)
        for col in search_cols:
            if col in display_df.columns:
                mask |= display_df[col].astype(str).str.lower().str.contains(q, regex=False)
        display_df = display_df[mask]

    st.dataframe(display_df, use_container_width=True)

    # --- Export CSV (busca all sob demanda) ---
    if st.button("⬇️ Exportar Dados (CSV)", key="export_csv_btn"):
        with st.spinner("Preparando exportação…"):
            all_records = fetch_all_for_export(fk, filters)
            all_df = _build_display_df(all_records)
            csv_bytes = all_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="📥 Baixar CSV",
            data=csv_bytes,
            file_name="banco_precos_export.csv",
            mime="text/csv",
            key="export_csv_download",
        )
