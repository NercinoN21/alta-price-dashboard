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
        filters: {keyword, price_range, categories, sources, locations, states}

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

    # Filtro por estado (tudo antes da primeira vírgula no campo location)
    states = filters.get("states") or []
    if states and not locations:
        # Usamos regex OR para cada estado selecionado
        state_patterns = [{"location": {"$regex": f"^{s}(,.*)?$", "$options": "i"}} for s in states]
        query["$or"] = state_patterns

    return query


def _cache_key(filters: dict) -> str:
    """Gera uma string hashável a partir do dicionário de filtros."""
    return hashlib.md5(
        json.dumps(filters, sort_keys=True, default=str).encode()
    ).hexdigest()[:12]


# ---------------------------------------------------------------------------
# Sidebar options
# ---------------------------------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
def fetch_sidebar_options(filters_key: str = "", filters: dict | None = None) -> dict:
    """
    Retorna as opções dos filtros da sidebar via queries leves ao MongoDB.
    Quando ``filters`` é fornecido, as opções são reativas (filtradas pelos
    filtros ativos), para que a sidebar mostre apenas valores consistentes
    com a seleção atual.

    Args:
        filters_key: hash dos filtros ativos (para cache diferenciado)
        filters: dicionário de filtros ativos (opcional)
    """
    filters = filters or {}
    _, db_name, coll_name = _get_mongo_config()
    client = _get_persistent_client()
    if not client:
        return {"categories": [], "sources": [], "locations": [], "states": []}

    coll = client[db_name][coll_name]

    try:
        base_query = {"price": {"$gt": 0, "$type": "number"}}

        # Para cada dimensão da sidebar, usamos os filtros das OUTRAS dimensões
        # (não do próprio campo), para que a lista reflita o contexto selecionado.

        def _options_for(exclude_field: str) -> dict:
            """Monta query excluindo filtro do próprio campo."""
            f = {k: v for k, v in filters.items() if k != exclude_field}
            q = {**base_query, **_filters_to_mongo(f)}
            return q

        # ── Categorias disponíveis dado o contexto de fontes + localidades ──
        cat_pipeline = [
            {"$match": _options_for("categories")},
            {"$group": {"_id": None, "categories": {"$addToSet": "$desc_ref"}}},
            {"$project": {"_id": 0}},
        ]

        # ── Fornecedores disponíveis dado o contexto de categorias + localidades ──
        src_pipeline = [
            {"$match": _options_for("sources")},
            {"$group": {"_id": None, "sources": {"$addToSet": "$source"}}},
            {"$project": {"_id": 0}},
        ]

        # ── Localidades disponíveis dado o contexto de categorias + fornecedores ──
        loc_pipeline = [
            {"$match": _options_for("locations")},
            {"$group": {"_id": None, "locations": {"$addToSet": "$location"}}},
            {"$project": {"_id": 0}},
        ]

        cat_res = list(coll.aggregate(cat_pipeline))
        src_res = list(coll.aggregate(src_pipeline))
        loc_res = list(coll.aggregate(loc_pipeline))

        categories = sorted([
            c for c in (cat_res[0].get("categories", []) if cat_res else [])
            if isinstance(c, str) and c.strip()
        ])
        sources = sorted([
            s for s in (src_res[0].get("sources", []) if src_res else [])
            if isinstance(s, str) and s.strip()
        ])
        raw_locations = [
            l for l in (loc_res[0].get("locations", []) if loc_res else [])
            if isinstance(l, str) and l.strip()
        ]
        locations = sorted(raw_locations)

        # Extrai estados únicos (texto antes da primeira vírgula)
        states = sorted(set(
            loc.split(",")[0].strip()
            for loc in raw_locations
            if loc and isinstance(loc, str)
        ))

        return {
            "categories": categories,
            "sources":    sources,
            "locations":  locations,
            "states":     states,
        }

    except Exception as e:
        print(f"Erro em fetch_sidebar_options: {e}")
        return {"categories": [], "sources": [], "locations": [], "states": []}

# ---------------------------------------------------------------------------
# Dashboard aggregates (metrics + charts)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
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

        # 5. Preço médio por localidade (estado = texto antes da 1ª vírgula)
        loc_pipeline = [
            match,
            {"$match": {"location": {"$exists": True, "$ne": None, "$ne": ""}}},
            {"$addFields": {
                "state": {
                    "$trim": {
                        "input": {
                            "$arrayElemAt": [{"$split": ["$location", ","]}, 0]
                        }
                    }
                }
            }},
            {"$group": {
                "_id":   "$state",
                "mean":  {"$avg": "$price"},
                "min":   {"$min": "$price"},
                "max":   {"$max": "$price"},
                "count": {"$sum": 1},
            }},
            {"$sort": {"mean": 1}},
            {"$project": {
                "_id": 0,
                "state": "$_id",
                "mean": 1, "min": 1, "max": 1, "count": 1,
            }},
        ]
        loc_df = pd.DataFrame(list(coll.aggregate(loc_pipeline)))

        return {
            "price_stats":     price_stats,
            "category_stats":  cat_df,
            "supplier_stats":  sup_df,
            "temporal_stats":  time_df,
            "location_stats":  loc_df,
        }

    except Exception:
        return _empty_aggregates()


def _empty_aggregates() -> dict:
    return {
        "price_stats":    {"mean": 0, "min": 0, "max": 0, "count": 0},
        "category_stats": pd.DataFrame(),
        "supplier_stats": pd.DataFrame(),
        "temporal_stats": pd.DataFrame(),
        "location_stats": pd.DataFrame(),
    }


# ---------------------------------------------------------------------------
# Tabela paginada (raw docs)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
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


@st.cache_data(ttl=1800, show_spinner=False)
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
