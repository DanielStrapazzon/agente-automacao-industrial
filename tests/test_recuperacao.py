"""A busca (RAG) traz o trecho certo? Respeita setores ativos e o controle de acesso?"""
import pytest

import ferramentas as F
from recuperacao import RECUPERADOR, pode_ver

# pergunta -> parte da fonte que TEM que aparecer entre os 3 primeiros trechos (piloto: Programação e Projetos)
CASOS = [
    ("software de programação diz que não tem licença", "CH-2026-0115"),
    ("como devo nomear as branches no git", "Nomes de branches"),
    ("deu conflito de merge no projeto da IHM", "Resolvendo conflito de merge"),
    ("o que conferir antes de viajar para o comissionamento", "Antes de viajar"),
    ("cliente pediu uma tela nova fora do escopo", "Mudança de escopo"),
    ("quais são as etapas de um projeto", "Etapas de um projeto"),
    ("como apontar horas de viagem no projeto", "Apontamento de horas"),
    ("git recusou o push na main", "CH-2026-0451"),
    ("marco de faturamento não foi faturado", "CH-2026-0506"),
    ("senha foi parar no repositório", "CH-2026-0466"),
]


@pytest.mark.parametrize("pergunta,esperado", CASOS)
def test_busca_traz_trecho_certo(pergunta, esperado):
    fontes = [t["fonte"] for t in RECUPERADOR.buscar(pergunta, "Programação", k=3)]
    assert any(esperado in f for f in fontes), fontes


@pytest.mark.parametrize("pergunta", ["quem ganhou o jogo de futebol ontem", "qual a previsão do tempo amanhã",
                                      "me indica um filme de comédia"])
def test_assunto_fora_da_empresa_nao_traz_nada(pergunta):
    achados = RECUPERADOR.buscar(pergunta, "Projetos")
    assert achados == [], [(t["similaridade"], t["fonte"], t["texto"][:80]) for t in achados]


def test_setor_inativo_nao_entra_na_busca():
    assert F.SETORES == ["Programação", "Projetos"]
    setores_indexados = {t["setor"] for t in RECUPERADOR.trechos}
    assert setores_indexados <= {"Programação", "Projetos", "Geral"}
    assert not any("financeiro_procedimentos.md" in t["fonte"] for t in RECUPERADOR.buscar("rejeição 539 da NF-e", "Projetos"))


def test_pode_ver():
    assert pode_ver({"nivel_acesso": "interno_geral", "setor": "Projetos"}, "Programação")
    assert not pode_ver({"nivel_acesso": "restrito_setor", "setor": "Projetos"}, "Programação")
    assert pode_ver({"nivel_acesso": "restrito_setor", "setor": "Projetos"}, "projetos")
