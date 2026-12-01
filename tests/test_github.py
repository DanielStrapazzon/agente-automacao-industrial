"""Importação das issues do GitHub (com um GitHub SIMULADO: nenhum acesso à internet)."""
import pytest

import agente
import app as servidor
import ferramentas as F
import github_issues as G
import historico as H

REPO = "empresa/repo-de-tarefas-teste"                        # repositório SIMULADO do tipo "tarefas"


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


CFG = {"repo": REPO, "setor": "Programação", "tipo": "tarefas", "nivel_acesso": "interno_geral", "estado": "all",
       "labels": [], "labels_ignoradas": ["confidencial"]}


@pytest.fixture(autouse=True)
def so_o_repo_de_teste(monkeypatch):
    monkeypatch.setattr(G, "repositorios", lambda: [dict(CFG)])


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
    da_101 = [t for t in achados if "#101" in t["fonte"]]
    assert da_101 and all(t["url"].endswith("/issues/101") and "fechada" in t["texto"] for t in da_101)
    assert any("3 s" in t["texto"] for t in agente.RECUPERADOR.buscar("como resolveram o timeout da receita Kalimbra", "Projetos"))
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
    repo = next(r for r in st["repositorios"] if r["repo"] == REPO)
    assert repo["abertas"] >= 1


def test_limpeza_do_markdown_e_html_colado():
    assert G._limpar("<!-- modelo -->Texto ![a](b.png)\n\n\n\nfim", 100) == "Texto [imagem]\n\nfim"
    limpo = G._limpar("<html><body><h2>Problema</h2><p>Fone &amp; PC</p><ul><li>passo 1</li></ul></body></html>", 500)
    assert "<" not in limpo and "## Problema" in limpo and "Fone & PC" in limpo and "- passo 1" in limpo
    assert "dica" not in G._limpar("<p>&lt;!-- dica do modelo --&gt;Texto real</p>", 200)


def test_repositorio_de_conhecimento_nao_trata_aberta_como_em_andamento():
    issue = {"repo": "a/b", "numero": 7, "titulo": "Pentest", "estado": "open", "tipo": "conhecimento",
             "corpo": "## O que é\n\nTeste de intrusão para validar a segurança.\n\n## Etapas\n\nReconhecimento, varredura e relatório final.",
             "labels": [], "autor": "dani", "responsaveis": [], "criada_em": "2026-11-01", "fechada_em": "",
             "comentarios": [], "setor": "Programação", "nivel_acesso": "interno_geral", "url": "https://github.com/a/b/issues/7"}
    trechos = G.trechos_da_issue(issue)
    assert len(trechos) == 2 and all("Artigo da base de conhecimento" in t["texto"] and "ABERTA" not in t["texto"] for t in trechos)
    assert all("Pentest" in t["texto"] for t in trechos) and trechos[1]["texto"].endswith("relatório final.")



def test_config_real_aponta_para_repositorio_de_conhecimento():
    reais = G.CONFIG["repositorios"]
    assert any(r["repo"] == "DanielStrapazzon/AutomacaoIndustrial" and r["tipo"] == "conhecimento" for r in reais)



def test_banco_vazio_faz_importacao_completa_mesmo_com_sincronizacao_anterior(github):
    H.github_registrar_sincronizacao(REPO, "2026-11-30T00:00:00Z", 0, 0)     # tentativa anterior "vazia"
    for i in H.issues([REPO]):
        H.remover_issue(REPO, i["numero"])
    github.urls.clear()
    r = G.sincronizar()[0]
    assert r["completa"] and r["novas"] == 2 and r["total_no_banco"] == 2
    assert not any("since=" in u for u in github.urls)
    github.urls.clear()
    assert G.sincronizar(completo=True)[0]["completa"] and not any("since=" in u for u in github.urls)
