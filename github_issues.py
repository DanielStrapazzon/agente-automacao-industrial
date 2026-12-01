"""
Importação das ISSUES do GitHub para a base de conhecimento (tarefas, bugs, erros, melhorias...).

Como funciona:
  1. Os repositórios ficam em config/central.json -> "github" -> "repositorios" (com o setor de cada um).
  2. sincronizar() lê na API do GitHub as issues NOVAS ou ALTERADAS desde a última sincronização
     (parâmetro "since"), com os comentários, e grava no banco central (tabela issues).
     Pull requests são ignorados (a API do GitHub lista PRs junto com as issues).
  3. agente.atualizar_base_validada() transforma cada issue num trecho do RAG, com link para o GitHub:
       - fechada  -> problema resolvido (a solução costuma estar nos últimos comentários);
       - aberta   -> assunto em andamento ("já existe uma issue aberta sobre isso").
  4. O agendador (servir.py) sincroniza ao iniciar e depois a cada N horas (padrão: 24).

Variáveis de ambiente:
  GITHUB_TOKEN  token de acesso com permissão SÓ DE LEITURA de issues (obrigatório para repositórios privados;
                sem token, a API pública permite só 60 requisições por hora). Ver README.

Issues vêm de repositórios da própria equipe: entram direto na base, SEM curadoria (são registros do time).
Use labels em "labels_ignoradas" (ex.: "confidencial") para deixar alguma issue de fora.
"""
import html
import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import ferramentas as F
import historico as H

log = logging.getLogger("github")
API = "https://api.github.com"
CONFIG = F.CONFIG.get("github", {}) or {}
INTERVALO_HORAS = float(CONFIG.get("sincronizar_a_cada_horas", 24))
MAX_ISSUES_PRIMEIRA = int(CONFIG.get("max_issues_primeira_sincronizacao", 500))
MAX_COMENTARIOS = 10                  # últimos comentários de cada issue (é onde costuma estar a solução)
_trava = threading.Lock()


class ErroGitHub(Exception):
    pass


def repositorios() -> list[dict]:
    """Repositórios configurados cujo setor está ATIVO na central."""
    saida = []
    for r in CONFIG.get("repositorios", []) or []:
        setor = F.setor_valido(r.get("setor"))
        if r.get("repo") and setor and re.fullmatch(r"[\w.-]+/[\w.-]+", r["repo"]):
            saida.append({"repo": r["repo"], "setor": setor, "nivel_acesso": r.get("nivel_acesso", "interno_geral"),
                          "tipo": "conhecimento" if r.get("tipo") == "conhecimento" else "tarefas",
                          "estado": r.get("estado", "all"), "labels": r.get("labels", []) or [],
                          "labels_ignoradas": [x.casefold() for x in r.get("labels_ignoradas", []) or []]})
        elif r.get("repo"):
            log.warning("GitHub: repositório %r ignorado (setor %r não está ativo ou nome inválido)", r.get("repo"), r.get("setor"))
    return saida


def _get(url: str) -> tuple[object, dict]:
    """GET na API do GitHub -> (json, cabeçalhos). Isolado aqui para os testes simularem o GitHub."""
    cabecalhos = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                  "User-Agent": "central-de-conhecimento"}
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        cabecalhos["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=cabecalhos), timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise ErroGitHub("GITHUB_TOKEN inválido ou expirado") from e
        if e.code in (403, 429):
            raise ErroGitHub("limite de requisições do GitHub atingido ou token sem permissão de leitura de issues") from e
        if e.code == 404:
            raise ErroGitHub("repositório não encontrado (ou privado sem GITHUB_TOKEN com acesso a ele)") from e
        raise ErroGitHub(f"GitHub respondeu {e.code}") from e
    except urllib.error.URLError as e:
        raise ErroGitHub(f"sem conexão com o GitHub ({e.reason})") from e


def _limpar(texto: str | None, limite: int) -> str:
    """Tira imagens, HTML colado, comentários HTML e excesso de espaços do Markdown das issues."""
    texto = texto or ""
    texto = re.sub(r"<!--.*?-->", " ", texto, flags=re.S)
    texto = re.sub(r"!\[[^\]]*\]\([^)]*\)", "[imagem]", texto)
    texto = re.sub(r"<img[^>]*>", "[imagem]", texto, flags=re.I)
    texto = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", texto, flags=re.S | re.I)
    texto = re.sub(r"<h[1-6][^>]*>", "\n\n## ", texto, flags=re.I)                    # títulos HTML viram seções
    texto = re.sub(r"<(br|/p|/div|/li|/h[1-6]|/tr|hr)[^>]*>", "\n", texto, flags=re.I)
    texto = re.sub(r"<li[^>]*>", "\n- ", texto, flags=re.I)
    texto = re.sub(r"</?[a-zA-Z][^>]*>", " ", texto)                                   # demais tags
    texto = html.unescape(texto)
    texto = re.sub(r"<!--.*?-->", " ", texto, flags=re.S)                             # comentários que vinham "escapados"
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r" *\n *", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    return texto[:limite] + ("…" if len(texto) > limite else "")


def _comentarios(repo: str, numero: int) -> list[dict]:
    dados, _ = _get(f"{API}/repos/{repo}/issues/{numero}/comments?per_page=100")
    return [{"autor": (c.get("user") or {}).get("login", "?"), "data": (c.get("created_at") or "")[:10],
             "texto": _limpar(c.get("body"), 800)} for c in (dados or [])][-MAX_COMENTARIOS:]


def sincronizar_repo(cfg: dict, completo: bool = False) -> dict:
    """Busca as issues novas/alteradas de UM repositório e grava no banco.
    Importação COMPLETA (sem 'since') quando pedida ou quando o banco ainda não tem nenhuma issue do repositório
    (ex.: uma tentativa anterior conectou com um token sem acesso às issues e não trouxe nada)."""
    repo = cfg["repo"]
    desde = None if completo or not H.issues([repo]) else H.github_ultima_sincronizacao(repo)
    inicio = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {"state": cfg["estado"], "sort": "updated", "direction": "asc", "per_page": 100}
    if desde:
        params["since"] = desde
    if cfg["labels"]:
        params["labels"] = ",".join(cfg["labels"])
    novas = atualizadas = ignoradas = 0
    pagina, limite = 1, (10**9 if desde else MAX_ISSUES_PRIMEIRA)
    while novas + atualizadas < limite:
        dados, _ = _get(f"{API}/repos/{repo}/issues?{urllib.parse.urlencode({**params, 'page': pagina})}")
        if not isinstance(dados, list) or not dados:
            break
        for item in dados:
            if "pull_request" in item:                       # PRs vêm na mesma lista: não são issues
                continue
            labels = [l.get("name", "") if isinstance(l, dict) else str(l) for l in item.get("labels", [])]
            if any(l.casefold() in cfg["labels_ignoradas"] for l in labels):
                H.remover_issue(repo, int(item["number"]))   # recebeu label de exclusão: sai da base
                ignoradas += 1
                continue
            issue = {
                "repo": repo, "numero": int(item["number"]), "titulo": _limpar(item.get("title"), 300),
                "corpo": _limpar(item.get("body"), 12000 if cfg["tipo"] == "conhecimento" else 4000),
                "estado": item.get("state", "open"), "tipo": cfg["tipo"],
                "labels": labels, "autor": (item.get("user") or {}).get("login", "?"),
                "responsaveis": [a.get("login", "") for a in item.get("assignees") or []],
                "criada_em": (item.get("created_at") or "")[:10], "atualizada_em": item.get("updated_at") or "",
                "fechada_em": (item.get("closed_at") or "")[:10],
                "url": item.get("html_url") or f"https://github.com/{repo}/issues/{item['number']}",
                "comentarios": _comentarios(repo, int(item["number"])) if item.get("comments") else [],
                "setor": cfg["setor"], "nivel_acesso": cfg["nivel_acesso"],
            }
            if H.salvar_issue(issue):
                novas += 1
            else:
                atualizadas += 1
        if len(dados) < params["per_page"]:
            break
        pagina += 1
    H.github_registrar_sincronizacao(repo, inicio, novas, atualizadas)
    return {"repo": repo, "setor": cfg["setor"], "novas": novas, "atualizadas": atualizadas, "ignoradas": ignoradas,
            "total_no_banco": len(H.issues([repo])), "completa": desde is None}


def sincronizar(ao_terminar=None, completo: bool = False) -> list[dict]:
    """Sincroniza todos os repositórios configurados. 'ao_terminar' reindexa o RAG (agente.atualizar_base_validada)."""
    if not _trava.acquire(blocking=False):
        return [{"erro": "já existe uma sincronização em andamento"}]
    try:
        resultados = []
        for cfg in repositorios():
            try:
                r = sincronizar_repo(cfg, completo)
                log.info("GitHub %s: %d nova(s), %d atualizada(s)", r["repo"], r["novas"], r["atualizadas"])
            except ErroGitHub as e:
                r = {"repo": cfg["repo"], "setor": cfg["setor"], "erro": str(e)}
                H.github_registrar_erro(cfg["repo"], str(e))
                log.warning("GitHub %s: %s", cfg["repo"], e)
            resultados.append(r)
        if ao_terminar and any(r.get("novas") or r.get("atualizadas") for r in resultados):
            ao_terminar()
        return resultados
    finally:
        _trava.release()


def iniciar_agendador(ao_terminar=None, atraso_inicial_s: float = 15):
    """Thread em segundo plano: sincroniza logo após iniciar e depois a cada INTERVALO_HORAS."""
    if not repositorios():
        log.info("GitHub: nenhum repositório configurado em config/central.json (sincronização desligada)")
        return None

    def laco():
        time.sleep(atraso_inicial_s)
        while True:
            try:
                sincronizar(ao_terminar)
            except Exception:                                 # nunca derruba o servidor
                log.exception("GitHub: falha inesperada na sincronização")
            time.sleep(max(0.5, INTERVALO_HORAS) * 3600)

    t = threading.Thread(target=laco, name="sincronizacao-github", daemon=True)
    t.start()
    return t


def trechos_da_issue(i: dict) -> list[dict]:
    """Issue -> trechos do RAG (citáveis, com link para o GitHub).
    Issues longas (artigos com várias seções '##') viram vários trechos, cada um com o título da issue:
    a busca encontra a parte certa em vez de um texto enorme."""
    from recuperacao import trechos_de_texto
    conhecimento = i.get("tipo") == "conhecimento"
    if conhecimento:
        cabeca = f"Artigo da base de conhecimento {i['repo']}#{i['numero']} (por {i['autor']}, {i['criada_em']}): {i['titulo']}."
    else:
        situacao = f"fechada em {i['fechada_em']}" if i["estado"] == "closed" else "ABERTA (em andamento)"
        cabeca = (f"Issue {i['repo']}#{i['numero']} ({situacao}; aberta em {i['criada_em']} por {i['autor']}"
                  + (f"; responsáveis: {', '.join(i['responsaveis'])}" if i["responsaveis"] else "")
                  + (f"; labels: {', '.join(i['labels'])}" if i["labels"] else "") + f"): {i['titulo']}.")
    fonte = f"Issue {i['repo']}#{i['numero']} - Setor {i['setor']}"
    base = {"titulo": "Issues do GitHub", "setor": i["setor"], "nivel_acesso": i["nivel_acesso"], "url": i["url"]}
    pedacos = trechos_de_texto(i["corpo"], fonte, base["titulo"], i["setor"], i["nivel_acesso"]) if i["corpo"] else []
    trechos = [{**base, "texto": f"{cabeca}\n{p['texto']}", "fonte": fonte} for p in pedacos]
    if i["comentarios"]:
        trechos.append({**base, "fonte": fonte, "texto": f"{cabeca}\nComentários (do mais antigo ao mais recente): "
                        + " | ".join(f"{c['autor']} em {c['data']}: {c['texto']}" for c in i["comentarios"])})
    return trechos or [{**base, "texto": cabeca, "fonte": fonte}]
