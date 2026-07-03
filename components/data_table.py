"""
Componente de Tabela de Dados — paginação server-side no MongoDB.
Busca apenas 50 documentos por página diretamente do banco.
Design Apple-like: clean, minimal, functional.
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
    "codg_item":   "Cód.",
    "desc_ref":    "Produto Base",
    "fornecedor":  "Fornecedor",
    "location":    "Cidade",
    "price":       "Preço",
    "und_val":     "Qtd.",
    "und_med":     "Unid.",
    "preco_kg":    "R$/kg",
    "match_score": "Relevância",
    "year_month":  "Mês Ref.",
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

    if "Cód." in display_df.columns:
        display_df["Cód."] = display_df["Cód."].apply(
            lambda v: f"{int(v)}" if pd.notna(v) else "—"
        )

    if "Produto Base" in display_df.columns:
        display_df["Produto Base"] = display_df["Produto Base"].apply(
            lambda v: str(v).strip() if pd.notna(v) and str(v).strip() else "—"
        )

    if "Preço" in display_df.columns:
        display_df["Preço"] = display_df["Preço"].apply(fmt_brl)

    if "R$/kg" in display_df.columns:
        display_df["R$/kg"] = display_df["R$/kg"].apply(
            lambda v: fmt_brl(v) if pd.notna(v) else "—"
        )

    if "Mês Ref." in display_df.columns:
        display_df["Mês Ref."] = display_df["Mês Ref."].apply(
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
    Renderiza a tabela com paginação server-side.

    Args:
        filters: dicionário de filtros da sidebar
    """
    fk = _cache_key(filters)

    # --- Header ---
    st.markdown(
        """
        <div class="section-header">
            <span class="title">Listagem de Produtos</span>
            <span class="subtitle">
                A coluna Relevância indica a probabilidade de correspondência ao Produto Base
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Total de registros (server-side)
    total = fetch_total_count(fk, filters)

    if total == 0:
        st.info("Nenhum produto encontrado para os filtros aplicados.")
        return

    total_pages = max(1, (total - 1) // PAGE_SIZE + 1)

    # Contagem + Paginação inline
    current_page = st.session_state.get("table_page", 1)
    # Reset de página se os filtros mudaram
    if st.session_state.get("_last_filters_key") != fk:
        current_page = 1
        st.session_state["table_page"] = 1
        st.session_state["_last_filters_key"] = fk

    # Top bar: count + pagination
    top_left, top_center, top_right = st.columns([2, 3, 2])

    with top_left:
        st.markdown(
            f"""
            <div style="
                color: #8a95b4;
                font-size: 0.75rem;
                padding-top: 0.5rem;
            ">
                <span style="color:#F77709; font-weight:600;">{total:,}</span> resultados
            </div>
            """.replace(",", "."),
            unsafe_allow_html=True,
        )

    if total_pages > 1:
        with top_center:
            col_prev, col_text, col_next = st.columns([1, 2, 1])

            with col_prev:
                if st.button("←", use_container_width=True, disabled=(current_page <= 1),
                             key="page_prev"):
                    st.session_state["table_page"] = current_page - 1
                    st.rerun()

            with col_text:
                st.markdown(
                    f"""<div style='text-align:center; padding-top:5px; color:#8a95b4;
                        font-size:0.78rem;'>
                        {current_page} <span style='color:#5c6785'>de</span> {total_pages}
                    </div>""",
                    unsafe_allow_html=True,
                )

            with col_next:
                if st.button("→", use_container_width=True, disabled=(current_page >= total_pages),
                             key="page_next"):
                    st.session_state["table_page"] = current_page + 1
                    st.rerun()

    with top_right:
        pass  # Reserved for export button alignment

    page = st.session_state.get("table_page", 1)

    # --- Fetch da página atual ---
    skip = (page - 1) * PAGE_SIZE
    records = fetch_raw_page(fk, filters, skip=skip, limit=PAGE_SIZE)
    display_df = _build_display_df(records)

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # --- Export CSV (busca all sob demanda) ---
    if st.button("Exportar CSV", key="export_csv_btn"):
        with st.spinner("Preparando exportação…"):
            all_records = fetch_all_for_export(fk, filters)
            all_df = _build_display_df(all_records)
            csv_bytes = all_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Baixar CSV",
            data=csv_bytes,
            file_name="banco_precos_export.csv",
            mime="text/csv",
            key="export_csv_download",
        )
