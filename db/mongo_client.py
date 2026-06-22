"""
MongoDB client para o dashboard Banco de Preços.

Otimizações implementadas:
  - @st.cache_resource  : MongoClient singleton por processo — sem overhead de
    handshake TCP a cada requisição. Compartilhado entre todos os usuários.
  - Projeção explícita   : só os campos que o app usa são transferidos pelo fio.
  - @st.cache_data(TTL) : resultado do fetch fica na memória do servidor;
    múltiplos usuários simultâneos reutilizam o mesmo snapshot.
"""
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError

# Carrega o .env local da pasta do dashboard
_DASHBOARD_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_DASHBOARD_DIR / ".env")

# ---------------------------------------------------------------------------
# Campos projetados — apenas o que o app realmente usa:
#   data_table  : description, codg_item, desc_ref, location, price,
#                 und_val, und_med, preco_kg, match_score, year_month, source
#   charts      : desc_ref, price, fornecedor (derivado de source), data_coleta
#   metrics     : price
#   sidebar     : desc_ref, fornecedor, location, price
# ---------------------------------------------------------------------------
_PROJECTION = {
    "_id": 0,
    "description": 1,
    "codg_item": 1,
    "desc_ref": 1,
    "source": 1,
    "location": 1,
    "price": 1,
    "year_month": 1,
    "und_val": 1,
    "und_med": 1,
    "preco_kg": 1,
    "match_score": 1,
}


def _get_mongo_config() -> tuple[str | None, str | None, str | None]:
    """Lê as variáveis de ambiente e retorna (uri, db_name, collection_name)."""
    app_env = os.getenv("APP_ENV", "local").lower()

    if app_env == "server":
        uri = os.getenv("SERVER_MONGODB_URI")
        db_name = os.getenv("SERVER_MONGODB_DB")
    else:
        uri = os.getenv("LOCAL_MONGODB_URI", "mongodb://mongo:mongo@localhost:27017")
        db_name = os.getenv("LOCAL_MONGODB_DB", "cnpq_precos_local_db")

    collection_name = os.getenv("MONGODB_PRICES_COLLECTION", "prices")
    return uri, db_name, collection_name


@st.cache_resource(show_spinner=False)
def _get_persistent_client() -> MongoClient | None:
    """
    Cria e mantém UM ÚNICO MongoClient por processo Streamlit.

    @st.cache_resource persiste entre reruns e entre usuários diferentes.
    Isso elimina o custo de handshake TCP/autenticação em cada requisição.
    O pool interno do PyMongo (padrão: 100 conexões) cuida da concorrência.
    """
    uri, _, _ = _get_mongo_config()
    if not uri:
        return None
    try:
        # maxPoolSize: conexões simultâneas; connectTimeoutMS: falha rápida
        client = MongoClient(
            uri,
            serverSelectionTimeoutMS=3_000,
            connectTimeoutMS=3_000,
            socketTimeoutMS=10_000,
            maxPoolSize=20,
        )
        client.admin.command("ping")
        return client
    except (ConnectionFailure, ServerSelectionTimeoutError):
        return None


def get_mongo_client() -> MongoClient | None:
    """Retorna o cliente persistente (singleton por processo)."""
    return _get_persistent_client()


@st.cache_data(ttl=120, show_spinner=False)
def test_connection() -> bool:
    """
    Verifica se a conexão está ativa. Cache de 2 min para evitar pings
    desnecessários a cada rerun.
    """
    client = _get_persistent_client()
    if client is None:
        return False
    try:
        client.admin.command("ping")
        return True
    except Exception:
        return False


@st.cache_data(ttl=300, show_spinner=False)
def fetch_all_prices(filters: dict | None = None) -> list[dict]:
    """
    Busca documentos da coleção 'prices' com projeção explícita.

    Cache de 5 min compartilhado entre TODOS os usuários:
    o primeiro acesso vai ao Mongo; os demais recebem o snapshot em memória.

    Args:
        filters: Dicionário de filtros MongoDB (ex: {"source": "atacadao_api"})

    Returns:
        Lista de dicionários com os campos projetados.
    """
    _, db_name, collection_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return []

    try:
        collection = client[db_name][collection_name]
        query = filters or {}
        # Projeção: reduz drasticamente o volume de dados transferidos
        cursor = collection.find(query, _PROJECTION)
        return list(cursor)
    except Exception:
        return []


@st.cache_data(ttl=300, show_spinner=False)
def get_collection_stats() -> dict:
    """Retorna estatísticas básicas da coleção (total de documentos). Cache 5 min."""
    _, db_name, collection_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return {"total": 0, "connected": False}

    try:
        collection = client[db_name][collection_name]
        total = collection.estimated_document_count()  # mais rápido que count_documents({})
        return {"total": total, "connected": True}
    except Exception:
        return {"total": 0, "connected": False}
