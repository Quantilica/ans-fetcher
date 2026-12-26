"""Dado pessoal: as colunas de pessoa estão marcadas e as fixtures são sintéticas.

O lake espelha o que a fonte publica (a Cadop traz o representante legal e os contatos
da operadora; o NIP, a idade, o sexo e o domicílio do beneficiário). Estes testes
garantem que as colunas de pessoa estão marcadas no contrato e na página do dataset, e
que nenhum arquivo versionado (fixtures, páginas, README) traz nome, telefone, e-mail
ou documento reais.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from ans_fetcher.lake import SPECS, contrato

RAIZ = Path(__file__).resolve().parent.parent
DOCS = RAIZ / "docs" / "datasets"


def _cabecalho(dataset: str) -> dict:
    texto = (DOCS / f"{dataset}.md").read_text(encoding="utf-8")
    return yaml.safe_load(texto.split("---", 2)[1])["dataset"]


@pytest.mark.parametrize("dataset", list(SPECS))
def test_colunas_de_pessoa_do_contrato_sao_as_da_pagina(dataset: str) -> None:
    marcadas = {
        f.name
        for f in contrato(dataset).fields
        if (f.description or "").startswith("Dado pessoal")
    }
    declarado = _cabecalho(dataset)["dados_pessoais"]
    nas_paginas = (
        set() if declarado == "nenhum" else {item["coluna"] for item in declarado}
    )
    assert marcadas == nas_paginas, dataset


def test_so_a_cadop_e_o_nip_tem_dado_pessoal() -> None:
    com_pessoa = {d for d in SPECS if _cabecalho(d)["dados_pessoais"] != "nenhum"}
    assert com_pessoa == {"operadoras-ativas", "operadoras-canceladas", "nip"}


# --- varredura dos arquivos versionados ------------------------------------------

_CPF_FORMATADO = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
_ONZE = re.compile(r"(?<![\d.])\d{11}(?![\d.])")
_CNPJ_COM_ZEROS = re.compile(r"(?<!\d)0{5}\d{9}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[A-Za-z][\w-]*(?:\.[A-Za-z][\w-]*)+")
_TELEFONE = re.compile(r"(?<!\d)(?:\(\d{2}\)\s?)?9?\d{4}-\d{4}(?!\d)")


def _cpf_valido(digitos: str) -> bool:
    if len(set(digitos)) == 1:
        return False
    for tamanho in (9, 10):
        soma = sum(
            int(d) * p
            for d, p in zip(digitos[:tamanho], range(tamanho + 1, 1, -1), strict=True)
        )
        if int(digitos[tamanho]) != (soma * 10 % 11) % 10:
            return False
    return True


def _arquivos() -> list[Path]:
    achados = []
    for pasta in ("tests", "docs", "src"):
        for caminho in (RAIZ / pasta).rglob("*"):
            if caminho.is_file() and caminho.suffix in {
                ".csv",
                ".md",
                ".json",
                ".toml",
                ".py",
                ".html",
            }:
                achados.append(caminho)
    achados += [RAIZ / "README.md", RAIZ / "CHANGELOG.md"]
    return [c for c in achados if "__pycache__" not in c.parts and c != Path(__file__)]


def _texto(caminho: Path) -> str:
    dados = caminho.read_bytes()
    try:
        return dados.decode("utf-8")
    except UnicodeDecodeError:
        return dados.decode("latin-1")


def _com_digitos_verificadores(base: str) -> str:
    """O CPF de 11 dígitos que começa em ``base`` (9 dígitos), com os verificadores."""
    digitos = base
    for tamanho in (9, 10):
        soma = sum(
            int(d) * p for d, p in zip(digitos, range(tamanho + 1, 1, -1), strict=True)
        )
        digitos += str((soma * 10 % 11) % 10)
    return digitos


def test_o_detector_pega_o_que_deve_pegar() -> None:
    """Os exemplos são montados na hora: o fonte do teste não guarda documento."""
    cpf = _com_digitos_verificadores("".join(map(str, (3, 1, 4, 1, 5, 9, 2, 6, 5))))
    assert len(cpf) == 11 and _cpf_valido(cpf)
    assert not _cpf_valido(cpf[:-1] + str((int(cpf[-1]) + 1) % 10))
    assert _CPF_FORMATADO.search(
        f"cargo {cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]} aqui"
    )
    assert _CNPJ_COM_ZEROS.search("0" * 5 + "123456789")
    assert _EMAIL.search("fulano" + "@" + "exemplo.org")
    assert _TELEFONE.search("(11) 9" + "8765" + "-" + "4321")


def test_nenhum_arquivo_versionado_tem_documento_nem_contato_real() -> None:
    problemas: list[str] = []
    for caminho in _arquivos():
        texto = _texto(caminho)
        rel = caminho.relative_to(RAIZ)
        if _CPF_FORMATADO.search(texto):
            problemas.append(f"{rel}: CPF formatado")
        for achado in _ONZE.findall(texto):
            if _cpf_valido(achado):
                problemas.append(f"{rel}: 11 dígitos com dígitos verificadores de CPF")
        if _CNPJ_COM_ZEROS.search(texto):
            problemas.append(f"{rel}: documento com cinco zeros à esquerda")
        for email in _EMAIL.findall(texto):
            if (
                not email.endswith(("@example.com", "@example.org"))
                and "git" not in email
            ):
                problemas.append(f"{rel}: e-mail {email}")
        if _TELEFONE.search(texto) and caminho.suffix == ".csv":
            problemas.append(f"{rel}: telefone")
    assert problemas == []
