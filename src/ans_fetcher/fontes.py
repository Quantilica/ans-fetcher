"""Onde cada conjunto mora no servidor da ANS e como os nomes se escrevem.

A fonte é um índice Apache (autoindex) em ``/FTP/PDA/``, sem CKAN nem catálogo à
parte: cada conjunto é uma pasta, e a listagem da pasta é o catálogo. Este módulo só
guarda os fatos fixos (endereços, padrões de nome e as pastas que o servidor tinha na
sondagem de 26/12/2026); nada aqui limita o período: o ano ou o mês do último arquivo
vem da listagem (``discover.py``).
"""

from __future__ import annotations

import datetime as dt
import re

from ._catalog_base import DatasetEntry, make_entry
from .continuidade import Lacuna, Serie, SerieAnual, SerieMensal, SerieTrimestral
from .listagem import DescobertaError

__all__ = [
    "BASE_PDA",
    "GRUPOS_ICB",
    "LACUNAS_DECLARADAS",
    "PASTAS",
    "PASTAS_DO_PDA",
    "SERIES",
    "UFS_DO_ICB",
    "ListagemSemDataError",
    "data_da_listagem",
    "entrada_benef_regiao",
    "entrada_cadop",
]

#: Raiz dos dados abertos da ANS (autoindex Apache).
BASE_PDA = "https://dadosabertos.ans.gov.br/FTP/PDA/"

GRUPO_ICB = "icb-beneficiarios"
GRUPO_ATIVAS = "operadoras-ativas"
GRUPO_CANCELADAS = "operadoras-canceladas"
GRUPO_CONTABEIS = "demonstracoes-contabeis"
GRUPO_RESSARCIMENTO = "hc-ressarcimento"
GRUPO_NIP = "nip"
GRUPO_REGIAO = "benef-regiao"

#: Os sete grupos, em ordem de catálogo.
GRUPOS_ICB = (
    GRUPO_ICB,
    GRUPO_ATIVAS,
    GRUPO_CANCELADAS,
    GRUPO_CONTABEIS,
    GRUPO_RESSARCIMENTO,
    GRUPO_NIP,
    GRUPO_REGIAO,
)

#: As 28 UFs de cada competência do ICB: as 26 UFs, o DF e ``XX`` (UF não identificada).
#: Uma competência com menos ZIPs que isto é grupo incompleto (ver ``lake.py``).
UFS_DO_ICB = frozenset(
    "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO "
    "XX".split()
)

#: A série de períodos de cada grupo que tem um arquivo (ou membro) por período; a
#: Cadop, um retrato único, não tem série. O ``benef-regiao`` traz um CSV por trimestre
#: dentro do ZIP (``tb_br_AAMM.csv``).
SERIES: dict[str, Serie] = {
    GRUPO_ICB: SerieMensal,
    GRUPO_CONTABEIS: SerieTrimestral,
    GRUPO_RESSARCIMENTO: SerieAnual,
    GRUPO_NIP: SerieAnual,
    GRUPO_REGIAO: SerieTrimestral,
}

#: Períodos que a ANS **nunca publicou** e que, por isso, não contam como buraco na
#: checagem de continuidade (``continuidade.py``, ``lake.py`` e ``discover``). Uma
#: entrada por intervalo, no rótulo da série (``2024-03``, ``2013-T2``, ``2015``), com o
#: motivo e a data em que se confirmou no servidor. Vale só para o grupo que a declara e
#: é a única forma de aceitar uma lacuna (não há chave que desligue a checagem). Em
#: 27/12/2026 nenhuma série tem lacuna: o ICB vai de 2021-05 a 2026-10, as demonstrações
#: de 2001-T1 a 2026-T3, o NIP de 2011 a 2026 e o ressarcimento de 2018 a 2026, sem
#: período faltando.
LACUNAS_DECLARADAS: dict[str, tuple[Lacuna, ...]] = {}

#: Pasta do PDA de cada grupo.
PASTAS: dict[str, str] = {
    GRUPO_ICB: "informacoes_consolidadas_de_beneficiarios-024",
    GRUPO_ATIVAS: "operadoras_de_plano_de_saude_ativas",
    GRUPO_CANCELADAS: "operadoras_de_plano_de_saude_canceladas",
    GRUPO_CONTABEIS: "demonstracoes_contabeis",
    GRUPO_RESSARCIMENTO: "hc_ressarcimento_sus",
    GRUPO_NIP: "demandas_dos_consumidores_nip",
    GRUPO_REGIAO: "dados_de_beneficiarios_por_regiao_geografica",
}

#: Nome do arquivo único de cada pasta de arquivo fixo (o conteúdo é regerado no lugar).
ARQUIVO_FIXO: dict[str, str] = {
    GRUPO_ATIVAS: "Relatorio_cadop.csv",
    GRUPO_CANCELADAS: "Relatorio_cadop_canceladas.csv",
    GRUPO_REGIAO: "benef_regiao_geog.zip",
}

#: Arquivos de documentação que a fonte põe ao lado dos dados (dicionários); não são
#: dados e esta versão não os baixa. Um nome fora desta lista e dos padrões vira alarme.
DOCUMENTACAO = re.compile(r"^dicionario.*\.(?:ods|odt|pdf|xlsx?)$", re.IGNORECASE)

#: Padrões de nome (ICB, NIP e ressarcimento). Os das demonstrações contábeis, que
#: mudaram de padrão várias vezes, estão em ``discover.py``.
PADRAO_ICB = re.compile(
    r"^pda-024-icb-(?P<uf>[A-Z]{2})-(?P<ano>\d{4})_(?P<mes>\d{2})\.zip$"
)
PADRAO_NIP = re.compile(r"^pda-013-demandas_dos_consumidores_nip-(?P<ano>\d{4})\.csv$")
PADRAO_RESSARCIMENTO = re.compile(r"^HC_(?P<ano>\d{4})\.csv$")

#: As pastas que o PDA tinha na raiz em 26/12/2026. É a linha de base do alarme de
#: "pasta nova" (``discover``): uma pasta fora desta lista é conjunto que a ANS passou a
#: publicar. Só as sete desta versão são coletadas; TISS, os arquivos do SIB e as demais
#: ficam fora desta versão.
PASTAS_DO_PDA = frozenset(
    {
        "IAP",
        "IGR",
        "PFA",
        "RPC",
        "SIP",
        "TISS",
        "agenda_de_autoridades",
        "area_comercializacao_planos_ntrp",
        "beneficiarios_identificados_sus_abi",
        "beneficiarios_vinculos_tipo_contratacao_vda",
        "caderno_de_informacao",
        "caracteristicas_produtos_saude_suplementar-008",
        "classificacao_prudencial-056",
        "dados_consolidados_da_saude_suplementar",
        "dados_de_beneficiarios_por_operadora",
        "dados_ressarcimento_SUS_operadora_planos_saude",
        "dataset_teste",
        "demandas_dos_consumidores_reclamacao_beneficiarios",
        "faixa_de_preco",
        "glossario_saude_suplementar",
        "historico_idss-020",
        "historico_planos_saude",
        "monitoramento_garantia_atendimento",
        "nota_tecnica_ntrp_vcm_faixa_etaria",
        "operadoras_acreditadas",
        "operadoras_e_prestadores_nao_hospitalares",
        "painel_de_glosas-057",
        "painel_materno_neonatal-058",
        "painel_precificacao-031",
        "penalidades_aplicadas_a_operadoras",
        "peona_sus",
        "percentuais_de_reajuste_de_agrupamento-055",
        "pesquisa_de_satisfacao_de_beneficiarios-059",
        "plano_anual_de_atividades_da_auditoria_interna_PAINT",
        "prestadores_acreditados",
        "produtos_e_prestadores_hospitalares",
        "programa_de_qualificacao_institucional",
        "promoprev-052",
        "quadros_auxiliares_de_corresponsabilidade",
        "regimes_especiais_direcao_tecnica",
        "ressarcimento_ao_SUS_cobranca_arrecadacao",
        "ressarcimento_ao_SUS_indice_efetivo_pagamento",
        "servicos_opcionais_planos_saude",
        "solicitacoes_alteracao_rede_hospitalar-046",
        "taxa_de_cobertura_de_planos_de_saude-047",
        "taxa_de_resolutividade",
        "terminologia_unificada_saude_suplementar_TUSS-049",
        "valor_comercial_medio_por_municipio_NTRP-054",
    }
    | set(PASTAS.values())
)


def entrada_cadop(grupo: str, base: str = BASE_PDA) -> DatasetEntry:
    """A entrada do CSV único da Cadop (``operadoras-ativas`` ou ``-canceladas``)."""
    nome = {
        GRUPO_ATIVAS: "Operadoras de planos de saúde ativas (Cadop)",
        GRUPO_CANCELADAS: "Operadoras de planos de saúde canceladas (Cadop)",
    }[grupo]
    return make_entry(
        grupo,
        name=nome,
        url=f"{base}{PASTAS[grupo]}/{ARQUIVO_FIXO[grupo]}",
        ext="csv",
    )


class ListagemSemDataError(DescobertaError):
    """A listagem não traz dia e hora legíveis para o ZIP regional."""


_DATA_DA_LISTAGEM = re.compile(
    r"^(?P<ano>\d{4})-(?P<mes>\d{2})-(?P<dia>\d{2})\s+(?P<hora>\d{2}):(?P<min>\d{2})$"
)


def data_da_listagem(modificado: str) -> dt.datetime:
    """O dia e a hora que a listagem do servidor mostra para o arquivo.

    O formato é o do índice Apache, ``AAAA-MM-DD HH:MM``, na hora local do servidor.
    É a **única** fonte do nome do ZIP regional: o ``Last-Modified`` do ``HEAD`` (UTC)
    não entra, para que o mesmo ZIP no servidor dê sempre o mesmo nome. O resultado não
    tem fuso (é a hora local do servidor, tomada como está).

    Raises:
        ListagemSemDataError: A listagem não traz dia e hora legíveis (campo vazio, só a
            data, outro formato ou dia ou hora que não existem). O nome nunca é
            chutado.
    """
    achado = _DATA_DA_LISTAGEM.match(modificado.strip())
    try:
        if achado is None:
            raise ValueError(modificado)
        return dt.datetime(
            int(achado["ano"]),
            int(achado["mes"]),
            int(achado["dia"]),
            int(achado["hora"]),
            int(achado["min"]),
        )
    except ValueError:
        raise ListagemSemDataError(
            f"a listagem de {PASTAS[GRUPO_REGIAO]}/ não traz dia e hora legíveis para "
            f"{ARQUIVO_FIXO[GRUPO_REGIAO]} (veio {modificado!r}, esperado "
            "AAAA-MM-DD HH:MM): sem eles o ZIP não tem nome estável"
        ) from None


def entrada_benef_regiao(modificado: str, base: str = BASE_PDA) -> DatasetEntry:
    """A entrada do ZIP de beneficiários por região geográfica.

    O nome lógico traz o dia e a hora do ZIP na listagem
    (``benef-regiao_2026-12-07_0922``): cada ZIP regravado pela ANS é um arquivo bruto
    novo, e o anterior fica guardado (o ZIP só traz os quatro trimestres mais recentes).
    ``modificado`` é o campo de data da listagem; sem dia e hora legíveis,
    :func:`data_da_listagem` levanta ``ListagemSemDataError``.

    O dia é o token de partição (``2026-12-07``, o mesmo de ``format_partition_token``
    para ano, mês e dia) e a hora e o minuto (``0922``) são o ``slug``, o campo que a
    norma de identificadores reserva para o que distingue arquivos do mesmo período
    (``^[a-z0-9]+(-[a-z0-9]+)*$``). Com a largura fixa, a ordem dos nomes é a ordem
    cronológica. O ``year``, o ``month`` e o ``day`` da entrada são o dia do ZIP, não o
    período dos dados.
    """
    momento = data_da_listagem(modificado)
    return make_entry(
        GRUPO_REGIAO,
        name="Beneficiários por região geográfica",
        url=f"{base}{PASTAS[GRUPO_REGIAO]}/{ARQUIVO_FIXO[GRUPO_REGIAO]}",
        ext="zip",
        slug=f"{momento:%H%M}",
        periodo={"year": momento.year, "month": momento.month, "day": momento.day},
    )
