"""
Carregamento de dados: MongoDB com fallback automático para JSONs locais.

Estratégia de cache em duas camadas:

  Camada 1 — @st.cache_data no fetch_all_prices() (mongo_client.py):
    Resultado do MongoDB fica em memória do servidor por TTL=5min.
    Compartilhado entre TODOS os usuários: o 1º acesso vai ao Mongo,
    os demais recebem o snapshot já carregado.

  Camada 2 — st.session_state em load_data_into_session():
    Por sessão/usuário, o DataFrame processado fica em session_state.
    Evita re-processar (_clean_dataframe) e re-hashear o retorno do
    cache global a cada rerun causado por interações na sidebar.

  Filtragem em memória — apply_filters():
    Sem @st.cache_data. Pandas puro em memória é muito mais rápido
    que o overhead de hash/serialize de DataFrames grandes.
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
    """
    Carrega registros do MongoDB via fetch_all_prices(), que já tem
    @st.cache_data(ttl=300) e projeção de campos — resultado vem da
    memória do servidor na maioria das chamadas.
    """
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


def _load_from_source() -> tuple[pd.DataFrame, str]:
    """
    Faz a leitura real dos dados (Mongo ou JSON).
    NÃO deve ser chamada diretamente — use load_data_into_session().
    """
    if test_connection():
        df = _load_from_mongo()
        if not df.empty:
            return _clean_dataframe(df), "mongodb"

    df = _load_from_json()
    return _clean_dataframe(df), "json"


def load_data_into_session(force_reload: bool = False) -> tuple[pd.DataFrame, str]:
    """
    Garante que os dados processados fiquem no st.session_state do usuário.

    - Na primeira rerun da sessão (ou após login), lê da fonte.
    - Nas reruns seguintes (filtros, cliques) devolve o DataFrame em memória.
    - force_reload=True força nova leitura da fonte (botão "Atualizar dados").

    Como fetch_all_prices() tem @st.cache_data(ttl=300), a "leitura da fonte"
    já costuma ser memória do servidor, não uma query ao Mongo.

    Args:
        force_reload: Se True, ignora o cache de sessão e relê a fonte.

    Returns:
        tuple: (df_full, source_label)
    """
    if force_reload or "_df_full" not in st.session_state:
        df, source = _load_from_source()
        st.session_state["_df_full"] = df
        st.session_state["_data_source"] = source

    return st.session_state["_df_full"], st.session_state["_data_source"]


# Mantém compatibilidade com código legado que chame load_data() diretamente
def load_data() -> tuple[pd.DataFrame, str]:
    """Alias para load_data_into_session(). Preferir load_data_into_session()."""
    return load_data_into_session()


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
    Aplica filtros interativos ao DataFrame já carregado (em memória pura).
    Todos os filtros são opcionais e acumulativos.

    Sem @st.cache_data: filtragem pandas pura é mais rápida que o overhead
    de serialização/hash do cache para DataFrames grandes.
    """
    filtered = df

    # Busca por keyword na descrição (regex=False é ~3x mais rápido)
    if keyword and keyword.strip():
        kw = keyword.strip()
        mask = filtered["description"].str.contains(kw, case=False, na=False, regex=False)
        filtered = filtered[mask]

    # Faixa de preço
    if price_range:
        lo, hi = price_range
        filtered = filtered[(filtered["price"] >= lo) & (filtered["price"] <= hi)]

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
