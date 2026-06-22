"""
Script de Seed do MongoDB — Banco de Preços
Insere os dados de atacadao_api_2026-05-11.json no MongoDB Docker.

Uso:
    python dashboard/seed_mongo.py
    python dashboard/seed_mongo.py --file data/final/atacadao_api_2026-05-11.json
    python dashboard/seed_mongo.py --all   # insere todos os JSONs de data/final/

Flags:
    --file <caminho>   Insere um arquivo específico
    --all              Insere todos os arquivos de data/final/
    --drop             Limpa a coleção antes de inserir (cuidado!)
    --dry-run          Simula a inserção sem gravar no banco
"""
import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import BulkWriteError

# Carrega .env da raiz do projeto
_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_ROOT / ".env")

import os  # noqa: E402

# Configurações (lidas do .env)
MONGO_URI = os.getenv("LOCAL_MONGODB_URI", "mongodb://mongo:mongo@localhost:27017")
MONGO_DB = os.getenv("LOCAL_MONGODB_DB", "cnpq_precos_local_db")
MONGO_COLLECTION = os.getenv("MONGODB_PRICES_COLLECTION", "prices")
DATA_DIR = _ROOT / "data" / "final"


def _print_ok(msg: str) -> None:
    print(f"  ✅ {msg}")


def _print_info(msg: str) -> None:
    print(f"  ℹ️  {msg}")


def _print_warn(msg: str) -> None:
    print(f"  ⚠️  {msg}")


def _print_err(msg: str) -> None:
    print(f"  ❌ {msg}", file=sys.stderr)


def connect_mongo() -> MongoClient | None:
    """Testa e retorna o cliente MongoDB."""
    try:
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
        client.admin.command("ping")
        return client
    except Exception as e:
        _print_err(f"Falha ao conectar ao MongoDB: {e}")
        _print_info(f"URI usada: {MONGO_URI}")
        _print_info("Verifique se o container está rodando: docker compose up -d mongo")
        return None


def load_json_file(filepath: Path) -> list[dict]:
    """Lê um arquivo JSON e retorna lista de dicionários."""
    with open(filepath, encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        _print_warn(f"{filepath.name}: formato inesperado (não é uma lista). Ignorando.")
        return []
    return data


def seed_file(
    collection,
    filepath: Path,
    dry_run: bool = False,
) -> int:
    """
    Insere os documentos de um arquivo JSON na coleção.
    Usa upsert por (codg_item + source + year_month) para evitar duplicatas.

    Returns:
        Número de documentos inseridos/atualizados.
    """
    records = load_json_file(filepath)
    if not records:
        return 0

    _print_info(f"Processando {filepath.name} → {len(records)} registros")

    if dry_run:
        _print_info("[DRY-RUN] Nenhum dado foi gravado.")
        return len(records)

    # Upsert por codg_item + source + year_month (evita duplicatas entre execuções)
    inserted = 0
    updated = 0

    for record in records:
        filter_key = {
            "codg_item": record.get("codg_item"),
            "source": record.get("source"),
            "year_month": record.get("year_month"),
        }
        result = collection.update_one(
            filter_key,
            {"$set": record},
            upsert=True,
        )
        if result.upserted_id:
            inserted += 1
        else:
            updated += 1

    _print_ok(f"{filepath.name}: {inserted} inseridos, {updated} atualizados")
    return inserted + updated


def main():
    parser = argparse.ArgumentParser(
        description="Seed do MongoDB para o Banco de Preços",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=DATA_DIR / "atacadao_api_2026-05-11.json",
        help="Arquivo JSON a inserir (padrão: atacadao_api_2026-05-11.json)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        dest="all_files",
        help="Insere todos os arquivos JSON de data/final/",
    )
    parser.add_argument(
        "--drop",
        action="store_true",
        help="Limpa a coleção antes de inserir (ATENÇÃO: destrói todos os dados!)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        dest="dry_run",
        help="Simula a inserção sem gravar no banco",
    )
    args = parser.parse_args()

    print("\n" + "=" * 60)
    print("  💰 Banco de Preços — Seed MongoDB")
    print("=" * 60)
    _print_info(f"Host:       {MONGO_URI}")
    _print_info(f"Database:   {MONGO_DB}")
    _print_info(f"Collection: {MONGO_COLLECTION}")
    print()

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
            _print_warn("Coleção removida.")
        else:
            _print_info("Operação cancelada.")
            client.close()
            return

    # Cria índices para upsert eficiente e para as queries de filtro do dashboard
    if not args.dry_run:
        # Índice único de upsert (codg_item + source + year_month)
        collection.create_index(
            [("codg_item", 1), ("source", 1), ("year_month", 1)],
            unique=True,
            name="idx_product_source_date",
        )
        # Índices de suporte às aggregation pipelines do dashboard
        collection.create_index([("price", 1)],    name="idx_price",    background=True)
        collection.create_index([("desc_ref", 1)], name="idx_desc_ref", background=True)
        collection.create_index([("source", 1)],   name="idx_source",   background=True)
        collection.create_index([("location", 1)], name="idx_location", background=True)
        _print_info("Índices criados/verificados.")


    # Determina arquivos a processar
    if args.all_files:
        files = sorted(DATA_DIR.glob("*.json"))
        if not files:
            _print_err(f"Nenhum arquivo JSON encontrado em {DATA_DIR}")
            client.close()
            sys.exit(1)
        _print_info(f"Modo --all: {len(files)} arquivo(s) encontrado(s)")
    else:
        if not args.file.exists():
            _print_err(f"Arquivo não encontrado: {args.file}")
            _print_info(f"Arquivos disponíveis em {DATA_DIR}:")
            for f in DATA_DIR.glob("*.json"):
                print(f"    - {f.name}")
            client.close()
            sys.exit(1)
        files = [args.file]

    # Executa seed
    total = 0
    print()
    for filepath in files:
        total += seed_file(collection, filepath, dry_run=args.dry_run)

    # Estatísticas finais
    final_count = collection.count_documents({})
    print()
    print("=" * 60)
    _print_ok(f"Seed concluído! {total} documentos processados.")
    _print_info(f"Total na coleção '{MONGO_COLLECTION}': {final_count} documentos")
    print("=" * 60 + "\n")

    client.close()


if __name__ == "__main__":
    main()
