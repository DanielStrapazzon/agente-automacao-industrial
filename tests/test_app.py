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


def _docx_modelo() -> bytes:
    import docx
    d = docx.Document()
    d.add_heading("Relatório de visita técnica Zanforlin", level=1)
    d.add_paragraph("Preencha o objetivo da visita e as atividades realizadas no cliente.")
    tabela = d.add_table(rows=2, cols=2)
    tabela.cell(0, 0).text, tabela.cell(0, 1).text = "Cliente:", ""
    tabela.cell(1, 0).text, tabela.cell(1, 1).text = "Técnico:", ""
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_modelo_word_para_download(cliente, falsa):
    original = _docx_modelo()
    r = cliente.post("/api/documentos", data={
        "arquivo": (io.BytesIO(original), "Relatorio_Visita.docx"), "setor": "Programação", "download": "1",
        "titulo": "Modelo de relatório de visita", "descricao": "Modelo Word para o relatório de visita técnica ao cliente."},
        content_type="multipart/form-data").get_json()
    assert r["download"] is True
    id_doc = r["id_registro"]
    # pendente: ninguém baixa pelo link público, mas o líder do setor baixa para revisar
    assert cliente.get(f"/api/arquivos/{id_doc}").status_code == 404
    assert cliente.post(f"/api/arquivos/{id_doc}", json={"token": LIDER_PROJ}).status_code == 403
    revisao = cliente.post(f"/api/arquivos/{id_doc}", json={"token": LIDER_PROG})
    assert revisao.status_code == 200 and revisao.data == original
    pend = cliente.post("/api/pendentes", json={"token": LIDER_PROG}).get_json()["itens"]
    assert any(p["id_registro"] == id_doc and p["download"] for p in pend)
    cliente.post("/api/validar", json={"tipo": "documento", "id_registro": id_doc, "supervisor": "lider", "token": LIDER_PROG})
    # validado: a busca encontra pelo texto do Word e pela descrição, e a resposta traz o link
    assert any(id_doc in t["fonte"] for t in agente.RECUPERADOR.buscar("relatório de visita técnica Zanforlin", "Projetos"))
    falsa.respostas = [f"Use o modelo de relatório de visita. Fontes: Relatorio_Visita.docx [{id_doc}]"]
    resp = cliente.post("/api/chat", json={"mensagem": "tem modelo de relatório de visita técnica Zanforlin?",
                                           "setor": "Projetos"}).get_json()
    assert resp["downloads"] and resp["downloads"][0]["id_registro"] == id_doc
    baixado = cliente.get(f"/api/arquivos/{id_doc}?setor=Projetos")
    assert baixado.status_code == 200 and baixado.data == original
    assert "Relatorio_Visita.docx" in baixado.headers["Content-Disposition"]


def test_modelo_restrito_nao_baixa_em_outro_setor(cliente):
    r = cliente.post("/api/documentos", data={
        "arquivo": (io.BytesIO(_docx_modelo()), "Interno.docx"), "setor": "Projetos", "download": "1",
        "nivel_acesso": "restrito_setor", "descricao": "Modelo interno de Projetos para relatórios de visita."},
        content_type="multipart/form-data").get_json()
    cliente.post("/api/validar", json={"tipo": "documento", "id_registro": r["id_registro"], "supervisor": "a", "token": TOKEN})
    assert cliente.get(f"/api/arquivos/{r['id_registro']}?setor=Programação").status_code == 403
    assert cliente.get(f"/api/arquivos/{r['id_registro']}?setor=Projetos").status_code == 200


def test_planilha_exige_descricao(cliente):
    r = cliente.post("/api/documentos", data={"arquivo": (io.BytesIO(b"PK\x03\x04..."), "horas.xlsx"), "setor": "Projetos",
                                              "download": "1"}, content_type="multipart/form-data")
    assert r.status_code == 400 and "Para que serve" in r.get_json()["erro"]
    ok = cliente.post("/api/documentos", data={
        "arquivo": (io.BytesIO(b"PK\x03\x04..."), "horas.xlsx"), "setor": "Projetos", "download": "1",
        "descricao": "Planilha modelo para controle de horas por atividade do projeto."}, content_type="multipart/form-data")
    assert ok.status_code == 200


def test_doc_antigo_recebe_dica():
    import documentos as D
    with pytest.raises(D.DocumentoInvalido, match="docx"):
        D.extrair_texto("antigo.doc", b"xx")
