"""
Carregamento de dados: MongoDB com fallback automático para JSONs locais.
Usa @st.cache_data para evitar re-leituras desnecessárias.
"""
import json
from pathlib import Path

import pandas as pd
import streamlit as st

from db.mongo_client import fetch_all_prices, test_connection
from utils.formatters import source_display_name

# Diretório dos JSONs de fallback
_DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "final"


def _load_from_json() -> pd.DataFrame:
    """Lê todos os arquivos JSON de data/final/ e combina em um único DataFrame."""
    frames = []
    for json_file in sorted(_DATA_DIR.glob("*.json")):
        try:
            with open(json_file, encoding="utf-8") as f:
                records = json.load(f)
            if isinstance(records, list) and records:
                frames.append(pd.DataFrame(records))
        except Exception:
            continue

    if not frames:
        return pd.DataFrame()

    df = pd.concat(frames, ignore_index=True)
    return df


def _load_from_mongo() -> pd.DataFrame:
    """Carrega todos os registros do MongoDB."""
    records = fetch_all_prices()
    if not records:
        return pd.DataFrame()
    return pd.DataFrame(records)


def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normaliza o DataFrame independente da origem (MongoDB ou JSON).
    Garante tipos corretos e colunas derivadas.
    """
    if df.empty:
        return df

    # Garante colunas essenciais existam
    required = ["description", "price", "source", "location", "year_month"]
    for col in required:
        if col not in df.columns:
            df[col] = None

    # Converte preço para float
    df["price"] = pd.to_numeric(df["price"], errors="coerce")

    # Cria data_coleta a partir do year_month (YYYY-MM) para suportar filtros de data
    if "year_month" in df.columns:
        df["data_coleta"] = pd.to_datetime(df["year_month"], format="%Y-%m", errors="coerce")
    else:
        df["data_coleta"] = None

    # Normaliza categoria
    if "desc_ref" not in df.columns:
        df["desc_ref"] = "Sem categoria"
    df["desc_ref"] = df["desc_ref"].fillna("Sem categoria").str.strip().str.title()

    # Nome amigável do fornecedor
    df["fornecedor"] = df["source"].apply(source_display_name)

    # Remove linhas sem preço válido
    df = df.dropna(subset=["price"])
    df = df[df["price"] > 0]

    # Garante string em descrição
    df["description"] = df["description"].fillna("Produto sem descrição")

    return df.reset_index(drop=True)


@st.cache_data(ttl=300, show_spinner=False)
def load_data() -> tuple[pd.DataFrame, str]:
    """
    Carregamento principal com cache de 5 minutos.
    Retorna (DataFrame, fonte) onde fonte é 'mongodb' ou 'json'.

    Returns:
        tuple: (df, source_label)
    """
    # Tenta MongoDB primeiro
    if test_connection():
        df = _load_from_mongo()
        if not df.empty:
            return _clean_dataframe(df), "mongodb"

    # Fallback: arquivos JSON locais
    df = _load_from_json()
    return _clean_dataframe(df), "json"


def apply_filters(
    df: pd.DataFrame,
    keyword: str = "",
    price_range: tuple[float, float] | None = None,
    categories: list[str] | None = None,
    sources: list[str] | None = None,
    locations: list[str] | None = None,
    date_range: tuple | None = None,
) -> pd.DataFrame:
    """
    Aplica filtros interativos ao DataFrame já carregado.
    Todos os filtros são opcionais e acumulativos.
    """
    filtered = df.copy()

    # Busca por keyword na descrição
    if keyword and keyword.strip():
        mask = filtered["description"].str.contains(
            keyword.strip(), case=False, na=False
        )
        filtered = filtered[mask]

    # Faixa de preço
    if price_range:
        filtered = filtered[
            (filtered["price"] >= price_range[0])
            & (filtered["price"] <= price_range[1])
        ]

    # Categorias
    if categories:
        filtered = filtered[filtered["desc_ref"].isin(categories)]

    # Fornecedores
    if sources:
        filtered = filtered[filtered["fornecedor"].isin(sources)]

    # Localização
    if locations:
        filtered = filtered[filtered["location"].isin(locations)]

    # Intervalo de datas
    if date_range and "data_coleta" in filtered.columns:
        start, end = date_range
        if start and end:
            mask = (filtered["data_coleta"].dt.date >= start) & (
                filtered["data_coleta"].dt.date <= end
            )
            filtered = filtered[mask]

    return filtered.reset_index(drop=True)
