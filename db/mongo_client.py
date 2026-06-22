"""
MongoDB client para o dashboard Banco de Preços.
Reutiliza a mesma lógica de configuração do loader.py do ETL.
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


def get_mongo_client() -> MongoClient | None:
    """Tenta criar e validar um MongoClient. Retorna None se falhar."""
    uri, _, _ = _get_mongo_config()
    if not uri:
        return None
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=3000)
        client.admin.command("ping")
        return client
    except (ConnectionFailure, ServerSelectionTimeoutError):
        return None


@st.cache_data(ttl=60, show_spinner=False)
def test_connection() -> bool:
    """Retorna True se a conexão com o MongoDB estiver ativa. Cache de 60s."""
    client = get_mongo_client()
    if client:
        client.close()
        return True
    return False


def fetch_all_prices(filters: dict | None = None) -> list[dict]:
    """
    Busca todos os documentos da coleção 'prices' no MongoDB,
    aplicando filtros opcionais do tipo MongoDB query dict.

    Args:
        filters: Dicionário de filtros MongoDB (ex: {"source": "atacadao_api"})

    Returns:
        Lista de dicionários com os dados dos preços.
    """
    uri, db_name, collection_name = _get_mongo_config()
    client = get_mongo_client()
    if not client:
        return []

    try:
        db = client[db_name]
        collection = db[collection_name]
        query = filters or {}
        cursor = collection.find(query, {"_id": 0})
        return list(cursor)
    except Exception:
        return []
    finally:
        client.close()


@st.cache_data(ttl=300, show_spinner=False)
def get_collection_stats() -> dict:
    """Retorna estatísticas básicas da coleção (total de documentos) com cache."""
    uri, db_name, collection_name = _get_mongo_config()
    client = get_mongo_client()
    if not client:
        return {"total": 0, "connected": False}

    try:
        db = client[db_name]
        collection = db[collection_name]
        total = collection.count_documents({})
        return {"total": total, "connected": True}
    except Exception:
        return {"total": 0, "connected": False}
    finally:
        client.close()
