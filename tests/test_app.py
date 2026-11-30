"""Rotas do servidor: chat, alimentação pela rede (chamados e documentos) e curadoria."""
import io

import pytest

import agente
import app as servidor

TOKEN = "token-teste"


@pytest.fixture
def cliente(falsa):
    servidor._acessos.clear()
    return servidor.app.test_client()


def test_saude(cliente):
    r = cliente.get("/saude").get_json()
    assert r["ok"] and "gemini" in r["llm"] and len(r["setores"]) == 8


def test_chat(cliente, falsa):
    falsa.respostas = ["Abra o portal. Fontes: ti_suporte.md (VPN)"]
    r = cliente.post("/api/chat", json={"mensagem": "a vpn não abre as pastas", "setor": "Projetos", "usuario": "ana"})
    assert r.status_code == 200 and r.get_json()["id_registro"]


def test_chat_vazio_e_invalido(cliente):
    assert cliente.post("/api/chat", json={"mensagem": "  "}).status_code == 400
    assert cliente.post("/api/chat", data="xx").status_code == 400


def test_chamado_registrado_fica_pendente_e_vira_fonte_ao_validar(cliente):
    novo = {"setor": "ti", "categoria": "Teams", "assunto": "Microfone mudo no Zorblax",
            "problema": "Ninguém me ouvia nas reuniões do Zorblax", "causa": "Microfone errado selecionado",
            "solucao": "Selecionar o headset nas configurações de áudio do Zorblax", "tempo_resolucao_min": "15",
            "usuario": "dani"}
    r = cliente.post("/api/chamados", json=novo).get_json()
    assert r["id_registro"].startswith("CH-")
    assert not agente.RECUPERADOR.buscar("microfone Zorblax", "RH")          # pendente: ainda não é fonte
    pend = cliente.post("/api/pendentes", json={"token": TOKEN}).get_json()["itens"]
    assert any(p["id_registro"] == r["id_registro"] for p in pend)
    v = cliente.post("/api/validar", json={"tipo": "chamado", "id_registro": r["id_registro"],
                                           "supervisor": "lider_ti", "token": TOKEN})
    assert v.status_code == 200
    assert any(r["id_registro"] in t["fonte"] for t in agente.RECUPERADOR.buscar("microfone Zorblax", "RH"))


def test_chamado_com_setor_invalido(cliente):
    r = cliente.post("/api/chamados", json={"setor": "Nasa", "categoria": "a", "assunto": "b", "problema": "c",
                                            "causa": "d", "solucao": "e"})
    assert r.status_code == 400


def test_documento_txt_restrito(cliente):
    texto = ("# Procedimento de fechamento contábil Quimbaya\n\nO fechamento contábil Quimbaya acontece no "
             "terceiro dia útil e é conferido por duas pessoas do Financeiro.").encode()
    r = cliente.post("/api/documentos", data={"arquivo": (io.BytesIO(texto), "fechamento.txt"), "setor": "Financeiro",
                                              "nivel_acesso": "restrito_setor", "titulo": "Fechamento"},
                     content_type="multipart/form-data").get_json()
    cliente.post("/api/validar", json={"tipo": "documento", "id_registro": r["id_registro"], "supervisor": "lider_fin",
                                       "token": TOKEN})
    assert any("fechamento.txt" in t["fonte"] for t in agente.RECUPERADOR.buscar("fechamento contábil Quimbaya", "Financeiro"))
    assert not any("fechamento.txt" in t["fonte"] for t in agente.RECUPERADOR.buscar("fechamento contábil Quimbaya", "Marketing"))


def test_documento_formato_invalido(cliente):
    r = cliente.post("/api/documentos", data={"arquivo": (io.BytesIO(b"MZ..."), "virus.exe"), "setor": "RH"},
                     content_type="multipart/form-data")
    assert r.status_code == 400


def test_validacao_exige_token(cliente):
    assert cliente.post("/api/pendentes", json={"token": "errado"}).status_code == 403
    assert cliente.post("/api/validar", json={"id_registro": "AT-2026-000001", "supervisor": "x",
                                              "token": "errado"}).status_code == 403


def test_feedback(cliente, falsa):
    falsa.respostas = ["Veja o guia. Fontes: ti_suporte.md (E-mail)"]
    id_ = cliente.post("/api/chat", json={"mensagem": "minha caixa de email está cheia", "setor": "RH"}).get_json()["id_registro"]
    assert cliente.post("/api/feedback", json={"id_registro": id_, "util": True}).status_code == 200
    assert cliente.post("/api/feedback", json={"id_registro": "nao-existe", "util": True}).status_code == 404
