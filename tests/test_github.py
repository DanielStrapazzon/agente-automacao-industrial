"""Importação das issues do GitHub (com um GitHub SIMULADO: nenhum acesso à internet)."""
import pytest

import agente
import app as servidor
import ferramentas as F
import github_issues as G
import historico as H

REPO = "DanielStrapazzon/agente-automacao-industrial"          # o repositório de config/central.json


def _issue(numero, titulo, estado="open", labels=(), comentarios=0, corpo="", pr=False):
    item = {"number": numero, "title": titulo, "body": corpo, "state": estado, "comments": comentarios,
            "labels": [{"name": l} for l in labels], "user": {"login": "dani"}, "assignees": [{"login": "leo"}],
            "created_at": "2026-11-20T10:00:00Z", "updated_at": "2026-11-29T10:00:00Z",
            "closed_at": "2026-11-28T10:00:00Z" if estado == "closed" else None,
            "html_url": f"https://github.com/{REPO}/issues/{numero}"}
    if pr:
        item["pull_request"] = {"url": "..."}
    return item


class GitHubFalso:
    def __init__(self):
        self.urls = []
        self.issues = [
            _issue(101, "Erro Kalimbra ao gravar receita na IHM", "closed", ["bug"], comentarios=2,
                   corpo="Ao gravar a receita Kalimbra a IHM mostra erro de timeout. ![print](x.png)"),
            _issue(102, "Tela de alarmes Kalimbra travando", "open", ["bug", "ihm"]),
            _issue(103, "Ajuste no bloco de motor", pr=True),
            _issue(104, "Senhas do cliente Kalimbra", labels=["confidencial"]),
        ]

    def __call__(self, url):
        self.urls.append(url)
        if "/comments" in url:
            return [{"user": {"login": "leo"}, "created_at": "2026-11-27T10:00:00Z", "body": "Investigando o timeout."},
                    {"user": {"login": "leo"}, "created_at": "2026-11-28T10:00:00Z",
                     "body": "Resolvido: aumentei o timeout da comunicação com o CLP para 3 s."}], {}
        return (self.issues if "page=1" in url else []), {}


@pytest.fixture
def github(monkeypatch):
    falso = GitHubFalso()
    monkeypatch.setattr(G, "_get", falso)
    return falso


def test_sincroniza_issues_ignora_pr_e_confidencial(github):
    r = G.sincronizar(agente.atualizar_base_validada)[0]
    assert r["repo"] == REPO and r["novas"] == 2 and r["ignoradas"] == 1
    numeros = {i["numero"] for i in H.issues([REPO])}
    assert {101, 102} <= numeros and 103 not in numeros and 104 not in numeros
    fechada = next(i for i in H.issues([REPO]) if i["numero"] == 101)
    assert "[imagem]" in fechada["corpo"] and "3 s" in fechada["comentarios"][-1]["texto"]


def test_issue_entra_na_busca_com_link(github):
    G.sincronizar(agente.atualizar_base_validada)
    achados = agente.RECUPERADOR.buscar("erro timeout receita Kalimbra IHM", "Projetos")
    issue = next(t for t in achados if "#101" in t["fonte"])
    assert issue["url"].endswith("/issues/101") and "fechada" in issue["texto"] and "3 s" in issue["texto"]
    aberta = next(t for t in agente.RECUPERADOR.buscar("tela de alarmes Kalimbra travando", "Projetos") if "#102" in t["fonte"])
    assert "ABERTA" in aberta["texto"] and "leo" in aberta["texto"]


def test_resposta_traz_link_da_issue(github, falsa):
    G.sincronizar(agente.atualizar_base_validada)
    falsa.respostas = ["Isso foi resolvido na issue #101: aumentaram o timeout para 3 s."]
    r = agente.responder("como resolveram o erro de timeout da receita Kalimbra na IHM?", [], "Programação")
    fonte = next(f for f in r["fontes"] if "#101" in f)
    assert r["links"][fonte] == f"https://github.com/{REPO}/issues/101"


def test_segunda_sincronizacao_e_incremental(github):
    G.sincronizar()
    github.urls.clear()
    G.sincronizar()
    assert any("since=" in u for u in github.urls if "/comments" not in u)


def test_estatisticas_de_issues(github):
    G.sincronizar(agente.atualizar_base_validada)
    total = F.estatisticas("quantidade_issues")
    assert total["total_de_issues"] >= 2 and total["por_estado"]["aberta"] >= 1
    por_label = F.estatisticas("quantidade_issues", "label")["por_grupo"]
    assert any(g["label"] == "bug" and g["total"] >= 2 for g in por_label)
    assert "erro" in F.estatisticas("quantidade_chamados", "label")       # label não vale para chamados


def test_erro_do_github_fica_registrado(monkeypatch):
    def falha(url):
        raise G.ErroGitHub("repositório não encontrado (ou privado sem GITHUB_TOKEN com acesso a ele)")
    monkeypatch.setattr(G, "_get", falha)
    r = G.sincronizar()[0]
    assert "erro" in r
    assert "não encontrado" in next(s for s in H.github_status() if s["repo"] == REPO)["ultimo_erro"]


def test_rotas_github(github, falsa):
    servidor._acessos.clear()
    c = servidor.app.test_client()
    assert c.post("/api/github/sincronizar", json={"token": "lider-prog"}).status_code == 403     # só administrador
    r = c.post("/api/github/sincronizar", json={"token": "token-teste"}).get_json()
    assert r["resultados"][0]["repo"] == REPO
    st = c.post("/api/github/status", json={"token": "lider-proj"}).get_json()                  # líder pode ver
    assert st["repositorios"][0]["repo"] == REPO and st["repositorios"][0]["abertas"] >= 1


def test_limpeza_do_markdown():
    assert G._limpar("<!-- modelo -->Texto ![a](b.png)\n\n\n\nfim", 100) == "Texto [imagem]\n\nfim"
