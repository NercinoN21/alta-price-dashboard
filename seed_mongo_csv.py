"""
Script de Seed do MongoDB — a partir do dados_combinados.csv
============================================================
Lê o arquivo dados_combinados.csv (schema novo) e insere/atualiza os registros
no MongoDB via upsert por (description + source + year_month).

Schema esperado do CSV:
  description, unit, price, location, source, und_val, und_med,
  preco_kg, codg_item, desc_ref, match_score, year_month

Uso:
    python dashboard/seed_mongo_csv.py
    python dashboard/seed_mongo_csv.py --file caminho/outro.csv
    python dashboard/seed_mongo_csv.py --drop        # limpa antes de inserir
    python dashboard/seed_mongo_csv.py --dry-run     # simula sem gravar
    python dashboard/seed_mongo_csv.py --batch 2000  # tamanho do lote (padrão: 1000)

Flags:
    --file <caminho>   CSV a inserir (padrão: dashboard/dados_combinados.csv)
    --drop             Limpa a coleção antes de inserir (ATENÇÃO!)
    --dry-run          Simula a inserção sem gravar no banco
    --batch <n>        Tamanho do lote de upsert (padrão: 1000)
"""
import argparse
import math
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne
from pymongo.errors import BulkWriteError

# ---------------------------------------------------------------------------
# Caminhos e configuração
# ---------------------------------------------------------------------------
_DASHBOARD_DIR = Path(__file__).resolve().parent
_ROOT = _DASHBOARD_DIR.parent
load_dotenv(_DASHBOARD_DIR / ".env")

MONGO_URI = os.getenv("LOCAL_MONGODB_URI", "mongodb://mongo:mongo@localhost:27017")
MONGO_DB = os.getenv("LOCAL_MONGODB_DB", "cnpq_precos_local_db")
MONGO_COLLECTION = os.getenv("MONGODB_PRICES_COLLECTION", "prices")
DEFAULT_CSV = _DASHBOARD_DIR / "dados_combinados.csv"

# Campos numéricos para conversão segura
_FLOAT_COLS = ["price", "und_val", "preco_kg", "codg_item", "match_score"]
_STR_COLS = ["description", "unit", "location", "source", "und_med", "desc_ref", "year_month"]


# ---------------------------------------------------------------------------
# Helpers de log
# ---------------------------------------------------------------------------
def _ok(msg: str) -> None:
    print(f"  ✅ {msg}")


def _info(msg: str) -> None:
    print(f"  ℹ️  {msg}")


def _warn(msg: str) -> None:
    print(f"  ⚠️  {msg}")


def _err(msg: str) -> None:
    print(f"  ❌ {msg}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Conexão
# ---------------------------------------------------------------------------
def connect_mongo() -> MongoClient | None:
    """Testa e retorna o cliente MongoDB."""
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5_000)
        client.admin.command("ping")
        return client
    except Exception as e:
        _err(f"Falha ao conectar ao MongoDB: {e}")
        _info(f"URI usada: {MONGO_URI}")
        _info("Verifique se o container está rodando: docker compose up -d mongo")
        return None


# ---------------------------------------------------------------------------
# Leitura e limpeza do CSV
# ---------------------------------------------------------------------------
def load_csv(filepath: Path) -> pd.DataFrame:
    """
    Lê o CSV e normaliza os tipos de dado para o schema MongoDB.

    Retorna um DataFrame limpo pronto para upsert.
    """
    _info(f"Lendo {filepath.name} …")
    df = pd.read_csv(filepath, low_memory=False, encoding="utf-8-sig")

    _info(f"  → {len(df):,} linhas brutas lidas")

    # --- Garante colunas esperadas ----------------------------------------
    expected = ["description", "unit", "price", "location", "source",
                "und_val", "und_med", "preco_kg", "codg_item", "desc_ref",
                "match_score", "year_month"]
    missing = [c for c in expected if c not in df.columns]
    if missing:
        _err(f"Colunas ausentes no CSV: {missing}")
        sys.exit(1)

    # --- Conversões numéricas ---------------------------------------------
    for col in _FLOAT_COLS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # --- Strings: strip + NaN → None --------------------------------------
    for col in _STR_COLS:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()
            df[col] = df[col].replace({"nan": None, "": None})

    # --- Remove linhas sem preço válido ------------------------------------
    before = len(df)
    df = df[df["price"].notna() & (df["price"] > 0)]
    dropped = before - len(df)
    if dropped:
        _warn(f"  → {dropped:,} linhas descartadas (preço inválido/zero)")

    # --- Remove duplicatas dentro do próprio CSV (mantendo o de maior relevância) --
    if "match_score" in df.columns:
        df = df.sort_values(by="match_score", ascending=False)
    df = df.drop_duplicates(subset=["description", "source", "year_month", "price"])

    _info(f"  → {len(df):,} registros válidos após limpeza")
    return df.reset_index(drop=True)


# ---------------------------------------------------------------------------
# Upsert em lotes
# ---------------------------------------------------------------------------
def upsert_batch(collection, batch_df: pd.DataFrame, dry_run: bool) -> tuple[int, int]:
    """
    Executa um bulk_write de upserts para um lote do DataFrame.

    Chave de upsert: (description, source, year_month)
    — suficientemente seletivo mesmo quando codg_item é nulo.

    Returns:
        (inserted, updated)
    """
    ops = []
    for row in batch_df.itertuples(index=False):
        doc = {
            "description": row.description,
            "unit":        getattr(row, "unit", None),
            "price":       row.price,
            "location":    row.location,
            "source":      row.source,
            "und_val":     None if pd.isna(row.und_val) else float(row.und_val),
            "und_med":     row.und_med,
            "preco_kg":    None if pd.isna(row.preco_kg) else float(row.preco_kg),
            "codg_item":   None if pd.isna(row.codg_item) else float(row.codg_item),
            "desc_ref":    row.desc_ref,
            "match_score": None if pd.isna(row.match_score) else float(row.match_score),
            "year_month":  row.year_month,
        }
        filter_key = {
            "description": doc["description"],
            "source":      doc["source"],
            "year_month":  doc["year_month"],
        }
        ops.append(UpdateOne(filter_key, {"$set": doc}, upsert=True))

    if dry_run or not ops:
        return 0, 0

    try:
        result = collection.bulk_write(ops, ordered=False)
        return result.upserted_count, result.matched_count
    except BulkWriteError as bwe:
        # Erros de chave duplicada em bulk são normais em re-runs
        details = bwe.details
        return details.get("nUpserted", 0), details.get("nMatched", 0)


# ---------------------------------------------------------------------------
# Criação de índices
# ---------------------------------------------------------------------------
def ensure_indexes(collection) -> None:
    """
    Cria os índices necessários para o dashboard (idempotente).

    Nota: o índice composto (description, source, year_month) NÃO é marcado
    como unique, pois a coleção pode conter dados legados com duplicatas. O
    upsert ainda funciona via o filtro passado ao UpdateOne. Para uma coleção
    totalmente limpa (após --drop), pode-se adicionar unique=True manualmente.
    """
    # Índice composto de filtro/upsert
    collection.create_index(
        [("description", 1), ("source", 1), ("year_month", 1)],
        name="idx_desc_source_date",
        background=True,
    )
    # Índices de suporte às aggregation pipelines do dashboard
    collection.create_index([("price", 1)],      name="idx_price",      background=True)
    collection.create_index([("desc_ref", 1)],   name="idx_desc_ref",   background=True)
    collection.create_index([("source", 1)],     name="idx_source",     background=True)
    collection.create_index([("location", 1)],   name="idx_location",   background=True)
    collection.create_index([("codg_item", 1)],  name="idx_codg_item",  background=True)
    collection.create_index([("year_month", 1)], name="idx_year_month", background=True)
    collection.create_index([("match_score", -1)], name="idx_match_score", background=True)
    _info("Índices criados/verificados.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Seed do MongoDB a partir do dados_combinados.csv",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--file", type=Path, default=DEFAULT_CSV,
        help=f"CSV a inserir (padrão: {DEFAULT_CSV.name})",
    )
    parser.add_argument(
        "--drop", action="store_true",
        help="Limpa a coleção antes de inserir (ATENÇÃO: destrói todos os dados!)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", dest="dry_run",
        help="Simula a inserção sem gravar no banco",
    )
    parser.add_argument(
        "--batch", type=int, default=1000,
        help="Tamanho do lote de upsert (padrão: 1000)",
    )
    args = parser.parse_args()

    print("\n" + "=" * 65)
    print("  💰 Banco de Preços ALTA/CNPq — Seed MongoDB (CSV)")
    print("=" * 65)
    _info(f"Host:       {MONGO_URI}")
    _info(f"Database:   {MONGO_DB}")
    _info(f"Collection: {MONGO_COLLECTION}")
    _info(f"Arquivo:    {args.file}")
    _info(f"Batch size: {args.batch:,}")
    if args.dry_run:
        _warn("MODO DRY-RUN — nenhum dado será gravado.")
    print()

    # Verifica se o arquivo existe
    if not args.file.exists():
        _err(f"Arquivo não encontrado: {args.file}")
        sys.exit(1)

    # Conexão
    client = connect_mongo()
    if not client:
        sys.exit(1)

    db = client[MONGO_DB]
    collection = db[MONGO_COLLECTION]

    # Drop opcional
    if args.drop:
        confirm = input("  ⚠️  Deseja realmente LIMPAR a coleção? [s/N] ").strip().lower()
        if confirm == "s":
            collection.drop()
            _warn("Coleção removida.")
        else:
            _info("Operação cancelada.")
            client.close()
            return

    # Índices (antes de inserir para garantir unique index)
    if not args.dry_run:
        ensure_indexes(collection)

    # Leitura do CSV
    df = load_csv(args.file)
    total_rows = len(df)
    n_batches = math.ceil(total_rows / args.batch)

    print()
    _info(f"Iniciando upsert de {total_rows:,} registros em {n_batches} lotes …")
    print()

    total_inserted = 0
    total_updated = 0

    for i in range(n_batches):
        start = i * args.batch
        end = min(start + args.batch, total_rows)
        batch_df = df.iloc[start:end]

        inserted, updated = upsert_batch(collection, batch_df, dry_run=args.dry_run)
        total_inserted += inserted
        total_updated += updated

        progress = end / total_rows * 100
        print(
            f"  [{progress:5.1f}%] Lote {i+1:>{len(str(n_batches))}}/{n_batches}"
            f" → +{inserted} inseridos, ~{updated} atualizados",
            end="\r",
        )

    print()  # Newline após o progress

    # Estatísticas finais
    final_count = collection.count_documents({}) if not args.dry_run else 0
    print()
    print("=" * 65)
    if args.dry_run:
        _ok(f"[DRY-RUN] {total_rows:,} registros seriam processados.")
    else:
        _ok(f"Seed concluído! {total_inserted:,} inseridos, {total_updated:,} atualizados.")
        _info(f"Total na coleção '{MONGO_COLLECTION}': {final_count:,} documentos")
    print("=" * 65 + "\n")

    client.close()


if __name__ == "__main__":
    main()
