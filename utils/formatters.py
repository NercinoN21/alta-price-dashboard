"""
Utilitários de formatação para exibição no dashboard.
"""
from datetime import datetime


def fmt_brl(value: float) -> str:
    """Formata um número como moeda brasileira. Ex: 12.50 → 'R$ 12,50'"""
    try:
        return f"R$ {value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (TypeError, ValueError):
        return "—"


def fmt_ms_to_date(ms: float | int) -> str:
    """Converte timestamp em milissegundos para data formatada. Ex: 1778504333148 → '11/05/2026'"""
    try:
        dt = datetime.fromtimestamp(ms / 1000)
        return dt.strftime("%d/%m/%Y")
    except (TypeError, ValueError, OSError):
        return "—"


def ms_to_datetime(ms: float | int) -> datetime | None:
    """Converte timestamp em ms para objeto datetime."""
    try:
        return datetime.fromtimestamp(ms / 1000)
    except (TypeError, ValueError, OSError):
        return None


def source_display_name(source: str) -> str:
    """Converte nome técnico da fonte para nome amigável."""
    mapping = {
        "atacadao_api": "Atacadão",
        "extra_api": "Extra Mercado",
        "guedes_api": "Guedes Supermercado",
        "mateus_api": "Mateus Mais",
        "ajuba_api": "Mercado Ajubá",
        "diniz_api": "Diniz Supermercados",
        "pinheiro_api": "Pinheiro Supermercado",
        "chegou_a_feira_api": "Chegou a Feira",
    }
    return mapping.get(source, source.replace("_api", "").replace("_", " ").title())


def truncate(text: str, max_len: int = 55) -> str:
    """Trunca texto longo para exibição em tabelas."""
    if not text:
        return "—"
    return text if len(text) <= max_len else text[:max_len] + "…"
