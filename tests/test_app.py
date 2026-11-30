"""Rotas do servidor: chat, alimentação pela rede (chamados e documentos) e curadoria."""
import io

import pytest

import agente
import app as servidor

TOKEN = "token-teste"            # administrador
LIDER_PROG, LIDER_PROJ = "lider-prog", "lider-proj"


@pytest.fixture
def cliente(falsa):
    servidor._acessos.clear()
    return servidor.app.test_client()


def test_saude(cliente):
    r = cliente.get("/saude").get_json()
    assert r["ok"] and "gemini" in r["llm"] and r["setores"] == ["Programação", "Projetos"]
    assert set(r["exemplos"]) == {"Programação", "Projetos"} and r["curadoria"]


def test_chat(cliente, falsa):
    falsa.respostas = ["Abra o portal. Fontes: ti_suporte.md (VPN)"]
    r = cliente.post("/api/chat", json={"mensagem": "como apontar horas de viagem", "setor": "Projetos", "usuario": "ana"})
    assert r.status_code == 200 and r.get_json()["id_registro"]


def test_chat_vazio_e_invalido(cliente):
    assert cliente.post("/api/chat", json={"mensagem": "  "}).status_code == 400
    assert cliente.post("/api/chat", data="xx").status_code == 400


def test_chamado_registrado_fica_pendente_e_vira_fonte_ao_validar(cliente):
    novo = {"setor": "programacao", "categoria": "Ferramentas", "assunto": "Microfone mudo no Zorblax",
            "problema": "Ninguém me ouvia nas reuniões do Zorblax", "causa": "Microfone errado selecionado",
            "solucao": "Selecionar o headset nas configurações de áudio do Zorblax", "tempo_resolucao_min": "15",
            "usuario": "dani"}
    r = cliente.post("/api/chamados", json=novo).get_json()
    assert r["id_registro"].startswith("CH-")
    assert not agente.RECUPERADOR.buscar("microfone Zorblax", "Projetos")      # pendente: ainda não é fonte
    pend = cliente.post("/api/pendentes", json={"token": LIDER_PROG}).get_json()
    assert pend["perfil"] == "lider" and any(p["id_registro"] == r["id_registro"] for p in pend["itens"])
    assert not any(p["id_registro"] == r["id_registro"]                         # o líder de Projetos não vê
                   for p in cliente.post("/api/pendentes", json={"token": LIDER_PROJ}).get_json()["itens"])
    negado = cliente.post("/api/validar", json={"tipo": "chamado", "id_registro": r["id_registro"],
                                                "supervisor": "lider_proj", "token": LIDER_PROJ})
    assert negado.status_code == 403                                             # item de outro setor
    v = cliente.post("/api/validar", json={"tipo": "chamado", "id_registro": r["id_registro"],
                                           "supervisor": "lider_prog", "token": LIDER_PROG})
    assert v.status_code == 200
    assert any(r["id_registro"] in t["fonte"] for t in agente.RECUPERADOR.buscar("microfone Zorblax", "Projetos"))


def test_chamado_de_setor_inativo_e_recusado(cliente):
    r = cliente.post("/api/chamados", json={"setor": "Financeiro", "categoria": "a", "assunto": "b", "problema": "c",
                                            "causa": "d", "solucao": "e"})
    assert r.status_code == 400


def test_documento_txt_restrito(cliente):
    texto = ("# Margem de horas Quimbaya\n\nA margem de horas Quimbaya dos orçamentos é revisada pela coordenação "
             "de projetos antes de cada proposta grande.").encode()
    r = cliente.post("/api/documentos", data={"arquivo": (io.BytesIO(texto), "margem.txt"), "setor": "Projetos",
                                              "nivel_acesso": "restrito_setor", "titulo": "Margem"},
                     content_type="multipart/form-data").get_json()
    v = cliente.post("/api/validar", json={"tipo": "documento", "id_registro": r["id_registro"], "supervisor": "admin",
                                           "token": TOKEN})                        # administrador valida qualquer setor
    assert v.status_code == 200
    assert any("margem.txt" in t["fonte"] for t in agente.RECUPERADOR.buscar("margem de horas Quimbaya", "Projetos"))
    assert not any("margem.txt" in t["fonte"] for t in agente.RECUPERADOR.buscar("margem de horas Quimbaya", "Programação"))


def test_documento_formato_invalido(cliente):
    r = cliente.post("/api/documentos", data={"arquivo": (io.BytesIO(b"MZ..."), "virus.exe"), "setor": "Projetos"},
                     content_type="multipart/form-data")
    assert r.status_code == 400


def test_validacao_exige_token(cliente):
    assert cliente.post("/api/pendentes", json={"token": "errado"}).status_code == 403
    assert cliente.post("/api/validar", json={"id_registro": "AT-2026-000001", "supervisor": "x",
                                              "token": "errado"}).status_code == 403


def test_feedback(cliente, falsa):
    falsa.respostas = ["Veja o guia. Fontes: ti_suporte.md (E-mail)"]
    id_ = cliente.post("/api/chat", json={"mensagem": "como resolver conflito de merge", "setor": "Programação"}).get_json()["id_registro"]
    assert cliente.post("/api/feedback", json={"id_registro": id_, "util": True}).status_code == 200
    assert cliente.post("/api/feedback", json={"id_registro": "nao-existe", "util": True}).status_code == 404


def test_metricas_lider_ve_so_o_proprio_setor(cliente, falsa):
    falsa.respostas = ["Veja o checklist. Fontes: programacao_comissionamento.md (Antes de viajar)"]
    cliente.post("/api/chat", json={"mensagem": "o que levar para o comissionamento", "setor": "Programação", "usuario": "leo"})
    m = cliente.post("/api/metricas", json={"token": LIDER_PROJ}).get_json()
    assert m["setor"] == "Projetos" and set(m["por_setor"]) <= {"Projetos"}
    m_admin = cliente.post("/api/metricas", json={"token": TOKEN}).get_json()
    assert m_admin["setor"] == "todos" and m_admin["perguntas"] >= 1 and "por_hora" in m_admin
    assert cliente.post("/api/metricas", json={"token": "errado"}).status_code == 403


def test_tokens_tolerantes_a_espacos_aspas_e_avisam_setor_errado(caplog):
    tokens = servidor._ler_tokens_lideres(' "programacao= senha1 ; Projetos=senha2;Financeiro=x;Projetos="')
    assert tokens == {"senha1": "Programação", "senha2": "Projetos"}
    assert "Financeiro" in caplog.text and "sem senha" in caplog.text
    assert servidor._perfil("  token-teste  ") == ("admin", None)
    assert "Líderes reconhecidos: Programação, Projetos" in servidor.resumo_curadoria()
