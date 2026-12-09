"""Detecção de palavras suspeitas."""
import re
import unicodedata


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos: 'Munição' e 'municao' passam a ser iguais."""
    decomposto = unicodedata.normalize("NFD", texto.casefold())
    return "".join(c for c in decomposto if unicodedata.category(c) != "Mn")


def encontrar(texto: str, palavras: list[str]) -> list[str]:
    """Retorna as palavras suspeitas presentes no texto (palavra inteira)."""
    alvo = normalizar(texto)
    return [
        p for p in palavras
        # (?<!\w) e (?!\w): "arma" não dispara em "armário"
        if re.search(rf"(?<!\w){re.escape(normalizar(p))}(?!\w)", alvo)
    ]
