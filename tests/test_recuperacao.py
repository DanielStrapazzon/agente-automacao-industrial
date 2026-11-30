"""A busca (RAG) traz o trecho certo? E respeita o controle de acesso por setor?"""
import pytest

from recuperacao import RECUPERADOR, pode_ver

# pergunta -> parte da fonte que TEM que aparecer entre os 3 primeiros trechos
CASOS = [
    ("como peço reembolso do estacionamento da viagem", "Reembolso de despesas"),
    ("a nfe voltou com rejeição 539", "CH-2026-0131"),
    ("software de programação diz que não tem licença", "CH-2026-0115"),
    ("como dividir férias em três períodos", "Férias"),
    ("vpn conecta mas não abre as pastas", "VPN"),
    ("requisição de compra precisa de quantas cotações", "Cotações"),
    ("cliente pediu uma tela nova fora do escopo", "Mudança de escopo"),
    ("e-mail suspeito pedindo pagamento de boleto", "CH-2026-0237"),
    ("conflito de merge no git", "CH-2026-0386"),
    ("posso usar o logotipo antigo na apresentação", "Uso da marca"),
]


@pytest.mark.parametrize("pergunta,esperado", CASOS)
def test_busca_traz_trecho_certo(pergunta, esperado):
    fontes = [t["fonte"] for t in RECUPERADOR.buscar(pergunta, "Programação", k=3)]
    assert any(esperado in f for f in fontes), fontes


def test_assunto_fora_da_empresa_nao_traz_nada():
    assert RECUPERADOR.buscar("receita de bolo de cenoura", "RH") == []


def test_documento_restrito_so_aparece_para_o_setor_dono():
    restrito = "rh_folha_restrito.md"
    assert not any(restrito in t["fonte"] for t in RECUPERADOR.buscar("fechamento da folha de pagamento", "Programação"))
    assert any(restrito in t["fonte"] for t in RECUPERADOR.buscar("fechamento da folha de pagamento", "RH"))


def test_pode_ver():
    assert pode_ver({"nivel_acesso": "interno_geral", "setor": "RH"}, "Marketing")
    assert not pode_ver({"nivel_acesso": "restrito_setor", "setor": "RH"}, "Marketing")
    assert pode_ver({"nivel_acesso": "restrito_setor", "setor": "RH"}, "rh")
