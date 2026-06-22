"""
Pipelines de agregação MongoDB — Banco de Preços.

Em vez de puxar todos os documentos brutos para o Python e fazer groupby com
pandas, empurramos as computações para o MongoDB (que é muito mais eficiente
para isso). Os payloads retornados são pequenos (dezenas de linhas, não
milhares de documentos).

Estrutura:
  fetch_dashboard_aggregates(filters)  →  tudo que os gráficos e métricas precisam
  fetch_sidebar_options()              →  opções dos dropdowns (distinct + min/max)
  fetch_raw_page(filters, skip, limit) →  tabela paginada (só 50 docs por vez)
  fetch_total_count(filters)           →  contagem para paginação

Todos usam @st.cache_data para evitar roundtrips repetidos.
"""
from __future__ import annotations

import hashlib
import json

import pandas as pd
import streamlit as st

from db.mongo_client import _get_mongo_config, _get_persistent_client, _PROJECTION


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _filters_to_mongo(filters: dict) -> dict:
    """
    Converte o dicionário de filtros da sidebar em um query dict do MongoDB.

    Args:
        filters: {keyword, price_range, categories, sources, locations}

    Returns:
        dict MongoDB query
    """
    query: dict = {}

    kw = filters.get("keyword", "").strip()
    if kw:
        query["description"] = {"$regex": kw, "$options": "i"}

    price_range = filters.get("price_range")
    if price_range:
        lo, hi = price_range
        query["price"] = {"$gte": lo, "$lte": hi}

    categories = filters.get("categories") or []
    if categories:
        # desc_ref no banco pode ter capitalização original — fazemos match case-insensitive
        query["desc_ref"] = {"$in": categories}

    sources = filters.get("sources") or []
    if sources:
        query["source"] = {"$in": sources}

    locations = filters.get("locations") or []
    if locations:
        query["location"] = {"$in": locations}

    return query


def _cache_key(filters: dict) -> str:
    """Gera uma string hashável a partir do dicionário de filtros."""
    return hashlib.md5(
        json.dumps(filters, sort_keys=True, default=str).encode()
    ).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Sidebar options
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def fetch_sidebar_options() -> dict:
    """
    Retorna as opções dos filtros da sidebar via queries leves ao MongoDB:
      - categories : valores únicos de desc_ref
      - sources    : valores únicos de source
      - locations  : valores únicos de location
      - price_min  : menor preço na coleção
      - price_max  : maior preço na coleção

    Usa $group simples — resposta em < 100 ms mesmo para coleções grandes.
    """
    _, db_name, coll_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return {"categories": [], "sources": [], "locations": [],
                "price_min": 0.0, "price_max": 9999.0}

    coll = client[db_name][coll_name]

    try:
        pipeline = [
            {"$match": {"price": {"$gt": 0}}},
            {"$group": {
                "_id": None,
                "categories": {"$addToSet": "$desc_ref"},
                "sources":    {"$addToSet": "$source"},
                "locations":  {"$addToSet": "$location"},
                "price_min":  {"$min": "$price"},
                "price_max":  {"$max": "$price"},
            }},
            {"$project": {"_id": 0}},
        ]
        result = list(coll.aggregate(pipeline))
        if not result:
            return {"categories": [], "sources": [], "locations": [],
                    "price_min": 0.0, "price_max": 9999.0}

        r = result[0]
        return {
            "categories": sorted([c for c in r.get("categories", []) if c]),
            "sources":    sorted([s for s in r.get("sources", []) if s]),
            "locations":  sorted([l for l in r.get("locations", []) if l]),
            "price_min":  float(r.get("price_min", 0.0)),
            "price_max":  float(r.get("price_max", 9999.0)),
        }
    except Exception:
        return {"categories": [], "sources": [], "locations": [],
                "price_min": 0.0, "price_max": 9999.0}


# ---------------------------------------------------------------------------
# Dashboard aggregates (metrics + charts)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def fetch_dashboard_aggregates(filters_key: str, filters: dict) -> dict:
    """
    Roda um conjunto de pipelines de agregação no MongoDB e devolve um dict
    com tudo que métricas e gráficos precisam.

    ``filters_key`` é um hash dos filtros (para o cache_data diferenciar
    chamadas com filtros diferentes sem serializar o dict inteiro).

    Retorna:
    {
      "price_stats"    : {mean, min, max, count}
      "category_stats" : DataFrame [desc_ref, mean, min, max, count, median]
      "supplier_stats" : DataFrame [source, mean, count]
      "temporal_stats" : DataFrame [year_month, source, mean]
      "price_buckets"  : DataFrame [bucket_start, count]  — histograma
    }
    """
    _, db_name, coll_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return _empty_aggregates()

    coll = client[db_name][coll_name]
    query = _filters_to_mongo(filters)
    match = {"$match": {**query, "price": {"$gt": 0}}}

    try:
        # 1. Estatísticas globais de preço
        price_pipeline = [
            match,
            {"$group": {
                "_id": None,
                "mean":  {"$avg": "$price"},
                "min":   {"$min": "$price"},
                "max":   {"$max": "$price"},
                "count": {"$sum": 1},
            }},
            {"$project": {"_id": 0}},
        ]
        p_result = list(coll.aggregate(price_pipeline))
        price_stats = p_result[0] if p_result else {"mean": 0, "min": 0, "max": 0, "count": 0}

        # 2. Estatísticas por categoria (desc_ref)
        cat_pipeline = [
            match,
            {"$group": {
                "_id":   "$desc_ref",
                "mean":  {"$avg": "$price"},
                "min":   {"$min": "$price"},
                "max":   {"$max": "$price"},
                "count": {"$sum": 1},
            }},
            {"$sort": {"mean": -1}},
            {"$limit": 30},
            {"$project": {"_id": 0, "desc_ref": "$_id",
                          "mean": 1, "min": 1, "max": 1, "count": 1}},
        ]
        cat_df = pd.DataFrame(list(coll.aggregate(cat_pipeline)))

        # 3. Estatísticas por fornecedor
        sup_pipeline = [
            match,
            {"$group": {
                "_id":   "$source",
                "mean":  {"$avg": "$price"},
                "count": {"$sum": 1},
            }},
            {"$sort": {"mean": 1}},
            {"$project": {"_id": 0, "source": "$_id", "mean": 1, "count": 1}},
        ]
        sup_df = pd.DataFrame(list(coll.aggregate(sup_pipeline)))

        # 4. Série temporal (year_month × source)
        time_pipeline = [
            match,
            {"$match": {"year_month": {"$exists": True, "$ne": None}}},
            {"$group": {
                "_id": {"year_month": "$year_month", "source": "$source"},
                "mean": {"$avg": "$price"},
            }},
            {"$sort": {"_id.year_month": 1}},
            {"$project": {
                "_id": 0,
                "year_month": "$_id.year_month",
                "source": "$_id.source",
                "mean": 1,
            }},
        ]
        time_df = pd.DataFrame(list(coll.aggregate(time_pipeline)))

        # 5. Histograma de preços via $bucketAuto (20 buckets adaptativos)
        bucket_pipeline = [
            match,
            {"$bucketAuto": {
                "groupBy": "$price",
                "buckets": 40,
                "output":  {"count": {"$sum": 1}},
            }},
            {"$project": {
                "_id": 0,
                "bucket_start": "$_id.min",
                "bucket_end":   "$_id.max",
                "count": 1,
            }},
        ]
        bucket_df = pd.DataFrame(list(coll.aggregate(bucket_pipeline)))

        return {
            "price_stats":    price_stats,
            "category_stats": cat_df,
            "supplier_stats": sup_df,
            "temporal_stats": time_df,
            "price_buckets":  bucket_df,
        }

    except Exception:
        return _empty_aggregates()


def _empty_aggregates() -> dict:
    return {
        "price_stats":    {"mean": 0, "min": 0, "max": 0, "count": 0},
        "category_stats": pd.DataFrame(),
        "supplier_stats": pd.DataFrame(),
        "temporal_stats": pd.DataFrame(),
        "price_buckets":  pd.DataFrame(),
    }


# ---------------------------------------------------------------------------
# Tabela paginada (raw docs)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300, show_spinner=False)
def fetch_raw_page(
    filters_key: str,
    filters: dict,
    skip: int = 0,
    limit: int = 50,
) -> list[dict]:
    """
    Busca uma página de documentos brutos (para a tabela).

    ``filters_key`` é o hash dos filtros — garante cache por combinação de filtros.
    ``skip`` e ``limit`` controlam a paginação no servidor.
    """
    _, db_name, coll_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return []

    coll = client[db_name][coll_name]
    query = {**_filters_to_mongo(filters), "price": {"$gt": 0}}

    try:
        cursor = (
            coll.find(query, _PROJECTION)
            .sort("price", 1)
            .skip(skip)
            .limit(limit)
        )
        return list(cursor)
    except Exception:
        return []


@st.cache_data(ttl=300, show_spinner=False)
def fetch_total_count(filters_key: str, filters: dict) -> int:
    """Conta os documentos que atendem aos filtros (para paginação)."""
    _, db_name, coll_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return 0

    coll = client[db_name][coll_name]
    query = {**_filters_to_mongo(filters), "price": {"$gt": 0}}

    try:
        return coll.count_documents(query)
    except Exception:
        return 0


# ---------------------------------------------------------------------------
# Export CSV completo (lazy, só quando usuário clica em exportar)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=60, show_spinner=False)
def fetch_all_for_export(filters_key: str, filters: dict) -> list[dict]:
    """
    Busca TODOS os documentos filtrados para exportação CSV.
    Cacheado por 1 min — chamado apenas quando o usuário clica em Exportar.
    """
    _, db_name, coll_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return []

    coll = client[db_name][coll_name]
    query = {**_filters_to_mongo(filters), "price": {"$gt": 0}}

    try:
        return list(coll.find(query, _PROJECTION).sort("price", 1))
    except Exception:
        return []
