"""Leitura do índice Apache (autoindex) do servidor de dados abertos da ANS.

Cada pasta do servidor é uma página ``Index of ...`` com uma linha por arquivo ou
subpasta (nome, data da modificação, tamanho arredondado). Este módulo lê essa página;
o catálogo é a listagem. Uma resposta ``200`` que não é uma listagem (página de
manutenção, mudança de formato) é erro, nunca "pasta vazia": o catálogo vazio faria o
``sync`` não baixar nada em silêncio. Já a pasta que existe e ainda não tem arquivo (a
pasta do ano novo, em janeiro) é uma listagem válida e vazia.

O módulo só fala com o servidor pelo cliente que recebe (``default_client()`` do SDK em
produção, um servidor falso nos testes).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from typing import Any, Protocol

__all__ = ["DescobertaError", "ItemListagem", "listar", "parse_autoindex"]

_LINHA = re.compile(
    r'<td[^>]*><a href="(?P<href>[^"]+)">[^<]*</a>\s*</td>'
    r"\s*<td[^>]*>(?P<data>[^<]*)</td>"
    r"\s*<td[^>]*>(?P<tamanho>[^<]*)</td>",
    re.IGNORECASE,
)


class DescobertaError(RuntimeError):
    """A listagem do servidor não pôde ser lida ou não parece uma listagem."""


class _Cliente(Protocol):
    def get(self, url: str, *args: Any, **kwargs: Any) -> Any: ...


@dataclass(frozen=True)
class ItemListagem:
    """Uma linha do índice do servidor."""

    nome: str
    modificado: str
    tamanho: str

    @property
    def diretorio(self) -> bool:
        """``True`` para uma subpasta (o nome termina em ``/``)."""
        return self.nome.endswith("/")


def parse_autoindex(texto: str) -> list[ItemListagem]:
    """Linhas de arquivo e de pasta de um índice Apache (a pasta-mãe não entra)."""
    itens: list[ItemListagem] = []
    for achado in _LINHA.finditer(texto):
        href = html.unescape(achado["href"])
        if href.startswith(("?", "/")) or "://" in href:
            continue  # cabeçalho de ordenação, pasta-mãe, link externo
        itens.append(
            ItemListagem(
                nome=href,
                modificado=html.unescape(achado["data"]).strip(),
                tamanho=html.unescape(achado["tamanho"]).strip(),
            )
        )
    return itens


def _decodificar(corpo: bytes) -> str:
    try:
        return corpo.decode("utf-8")
    except UnicodeDecodeError:
        return corpo.decode("latin-1")


def listar(client: _Cliente, url: str) -> list[ItemListagem]:
    """Lê e interpreta uma pasta do servidor.

    Raises:
        DescobertaError: A pasta não pôde ser lida ou a resposta não é uma listagem.
    """
    try:
        resposta = client.get(url)
        corpo = _decodificar(resposta.content)
    except Exception as exc:
        raise DescobertaError(f"não consegui listar {url}: {exc}") from exc
    itens = parse_autoindex(corpo)
    if not itens and "Index of" not in corpo:
        raise DescobertaError(
            f"a resposta de {url} não é uma listagem de pasta "
            "(página de manutenção ou formato novo?)"
        )
    return itens  # uma pasta vazia (só o link para a pasta-mãe) é lista vazia
