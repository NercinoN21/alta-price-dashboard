"""
Componente de Tabela de Dados — paginação server-side no MongoDB.
Busca apenas 50 documentos por página diretamente do banco.
Design premium: clean, minimal, funcional, com exportação profissional.
"""
from __future__ import annotations

import io
from datetime import datetime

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

    if "source" in df.columns:
        df["fornecedor"] = df["source"].apply(source_display_name)

    available = {k: v for k, v in _DISPLAY_COLS.items() if k in df.columns}
    display_df = df[list(available.keys())].copy()
    display_df = display_df.rename(columns=available)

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
    Renderiza a tabela com paginação server-side e exportação profissional.

    Args:
        filters: dicionário de filtros da sidebar
    """
    fk = _cache_key(filters)

    # ── Header da seção ──────────────────────────────────────────────────
    st.markdown(
        """
        <div class="section-header">
            <span class="title">Listagem de Produtos</span>
            <span class="subtitle">
                Relevância indica a probabilidade de correspondência ao Produto Base
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    total = fetch_total_count(fk, filters)

    if total == 0:
        st.info("Nenhum produto encontrado para os filtros aplicados.")
        return

    total_pages = max(1, (total - 1) // PAGE_SIZE + 1)
    current_page = st.session_state.get("table_page", 1)
    if st.session_state.get("_last_filters_key") != fk:
        current_page = 1
        st.session_state["table_page"] = 1
        st.session_state["_last_filters_key"] = fk

    # ── Barra superior: contagem + paginação ─────────────────────────────
    top_left, top_center, top_right = st.columns([2, 3, 2])

    with top_left:
        st.markdown(
            f"""
            <div style="color:#8a95b4; font-size:0.75rem; padding-top:0.5rem;">
                <span style="color:#F77709; font-weight:600;">{total:,}</span>
                &nbsp;registros encontrados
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

    # ── Tabela ───────────────────────────────────────────────────────────
    page = st.session_state.get("table_page", 1)
    skip = (page - 1) * PAGE_SIZE
    records = fetch_raw_page(fk, filters, skip=skip, limit=PAGE_SIZE)
    display_df = _build_display_df(records)
    st.dataframe(display_df, use_container_width=True, hide_index=True)

    # ── Exportação Profissional ───────────────────────────────────────────
    st.markdown(
        """
        <div style="
            margin-top: 1.8rem;
            padding: 1.4rem 1.6rem;
            background: rgba(18,26,52,0.4);
            border: 1px solid rgba(255,255,255,0.05);
            border-radius: 20px;
            backdrop-filter: saturate(180%) blur(20px);
        ">
            <div style="display:flex; align-items:center; gap:0.6rem; margin-bottom:0.5rem;">
                <span style="font-size:1.1rem;">📥</span>
                <span style="
                    color:#f2f4fa; font-size:0.9rem; font-weight:700;
                    letter-spacing:-0.01em;
                ">Exportar Dados</span>
            </div>
            <p style="
                color:#5c6785; font-size:0.72rem; margin:0 0 1rem 0; line-height:1.6;
            ">
                Baixe os dados filtrados em CSV para uso em planilhas, relatórios
                ou análises externas. O arquivo inclui todos os registros que
                atendem aos filtros ativos — não apenas a página atual.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    exp_left, exp_right = st.columns([3, 1])
    with exp_left:
        st.markdown(
            f"""
            <div style="padding: 0.3rem 0; color:#8a95b4; font-size:0.72rem;">
                <span style="color:#F77709; font-weight:600;">{total:,}</span>
                &nbsp;registros · CSV · UTF-8
            </div>
            """.replace(",", "."),
            unsafe_allow_html=True,
        )

    with exp_right:
        # Pré-gera o CSV sob demanda com spinner temático
        if "export_csv_data" not in st.session_state or \
                st.session_state.get("export_csv_fk") != fk:

            if st.button(
                "⬇ Preparar exportação",
                key="export_prepare_btn",
                use_container_width=True,
            ):
                with st.spinner("Coletando registros do banco…"):
                    all_records = fetch_all_for_export(fk, filters)
                    all_df = _build_display_df(all_records)
                    csv_bytes = all_df.to_csv(index=False).encode("utf-8")
                st.session_state["export_csv_data"] = csv_bytes
                st.session_state["export_csv_fk"]   = fk
                st.rerun()

        else:
            ts = datetime.now().strftime("%Y%m%d_%H%M")
            filename = f"banco_precos_alta_{ts}.csv"
            st.download_button(
                label="⬇ Baixar CSV",
                data=st.session_state["export_csv_data"],
                file_name=filename,
                mime="text/csv",
                key="export_csv_download",
                use_container_width=True,
            )
            # Botão para resetar e preparar nova exportação
            if st.button(
                "↺ Nova exportação",
                key="export_reset_btn",
                use_container_width=True,
            ):
                del st.session_state["export_csv_data"]
                del st.session_state["export_csv_fk"]
                st.rerun()
