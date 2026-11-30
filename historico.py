"""
HISTÓRICO CENTRAL (etapa 6) — a "memória compartilhada" do PDF de arquitetura.

Todas as máquinas/usuários gravam aqui cada pergunta e resposta. O registro segue a estrutura do PDF:
  id_registro, setor, nivel_acesso, data_criacao, usuario_origem, pergunta_usuario, resposta (aqui: resposta_agente),
  fontes_citadas, validado_por_supervisor

Ciclo de aprendizado SEM retreinar a LLM:
  1. o agente responde e o registro fica "pendente";
  2. usuários marcam "útil" / "não útil";
  3. um LÍDER DO SETOR valida (pode corrigir o texto) -> a resposta vira FONTE do RAG na hora
     e passa a ser reaproveitada quando alguém fizer uma pergunta parecida.

Banco: SQLite (arquivo único, zero configuração). Em produção com várias máquinas, troque por
PostgreSQL (+ pgvector), como recomenda o PDF: a interface deste módulo continua a mesma.
⚠️ No Render gratuito o disco é temporário: o arquivo some a cada deploy/reinício.
"""
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

BASE = Path(__file__).parent
CAMINHO = Path(os.environ.get("HISTORICO_DB", BASE / "dados" / "historico.db"))
_trava = threading.Lock()

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS registros (
    id_registro TEXT PRIMARY KEY,
    setor TEXT NOT NULL,
    nivel_acesso TEXT NOT NULL DEFAULT 'interno_geral',
    data_criacao TEXT NOT NULL,
    usuario_origem TEXT NOT NULL,
    pergunta_usuario TEXT NOT NULL,
    resposta_agente TEXT NOT NULL,
    intencao TEXT NOT NULL,
    fontes_citadas TEXT NOT NULL DEFAULT '[]',
    etapas TEXT NOT NULL DEFAULT '[]',
    votos_util INTEGER NOT NULL DEFAULT 0,
    votos_nao_util INTEGER NOT NULL DEFAULT 0,
    validado_por_supervisor INTEGER NOT NULL DEFAULT 0,
    validado_por TEXT,
    validado_em TEXT,
    reaproveitamentos INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_validado ON registros (validado_por_supervisor, setor);

-- um evento por pergunta feita no chat (inclusive as que não geram registro), para as MÉTRICAS do piloto
CREATE TABLE IF NOT EXISTS eventos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data_hora TEXT NOT NULL,
    setor TEXT NOT NULL,
    usuario_origem TEXT NOT NULL,
    resultado TEXT NOT NULL,          -- respondida | reaproveitada | sem_fonte | fora_escopo | erro_llm
    chamadas_llm INTEGER NOT NULL DEFAULT 0,
    pergunta TEXT NOT NULL,
    id_registro TEXT
);
CREATE INDEX IF NOT EXISTS idx_eventos_data ON eventos (data_hora);

-- issues importadas do GitHub (github_issues.py)
CREATE TABLE IF NOT EXISTS issues (
    repo TEXT NOT NULL,
    numero INTEGER NOT NULL,
    dados TEXT NOT NULL,               -- JSON com título, corpo, estado, labels, comentários, url...
    estado TEXT NOT NULL,
    setor TEXT NOT NULL,
    atualizada_em TEXT NOT NULL,
    PRIMARY KEY (repo, numero)
);
CREATE TABLE IF NOT EXISTS sincronizacao_github (
    repo TEXT PRIMARY KEY,
    ultima_sincronizacao TEXT,         -- início da última sincronização bem-sucedida (vira o "since" da próxima)
    ultima_tentativa TEXT,
    ultimo_erro TEXT,
    novas INTEGER NOT NULL DEFAULT 0,
    atualizadas INTEGER NOT NULL DEFAULT 0
);

-- chamados resolvidos registrados pelos PCs da rede (mesmas colunas de dados/chamados.csv)
CREATE TABLE IF NOT EXISTS chamados (
    id_registro TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    setor TEXT NOT NULL,
    categoria TEXT NOT NULL,
    assunto TEXT NOT NULL,
    problema TEXT NOT NULL,
    causa TEXT NOT NULL,
    solucao TEXT NOT NULL,
    tempo_resolucao_min INTEGER NOT NULL DEFAULT 0,
    usuario_origem TEXT NOT NULL,
    validado_por_supervisor INTEGER NOT NULL DEFAULT 0,
    validado_por TEXT,
    validado_em TEXT
);

-- documentos (manuais, procedimentos) enviados pelos PCs da rede
CREATE TABLE IF NOT EXISTS documentos (
    id_registro TEXT PRIMARY KEY,
    data_criacao TEXT NOT NULL,
    titulo TEXT NOT NULL,
    nome_arquivo TEXT NOT NULL,
    setor TEXT NOT NULL,
    nivel_acesso TEXT NOT NULL DEFAULT 'interno_geral',
    texto TEXT NOT NULL,
    usuario_origem TEXT NOT NULL,
    validado_por_supervisor INTEGER NOT NULL DEFAULT 0,
    validado_por TEXT,
    validado_em TEXT,
    descricao TEXT NOT NULL DEFAULT '',
    arquivo_salvo TEXT,                 -- nome do arquivo original guardado em ARQUIVOS (modelo para download)
    download INTEGER NOT NULL DEFAULT 0 -- 1 = o original fica disponível para baixar
);
"""


def _conectar() -> sqlite3.Connection:
    CAMINHO.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(CAMINHO, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


ARQUIVOS = Path(os.environ.get("ARQUIVOS_DIR", CAMINHO.parent / "arquivos"))   # originais dos documentos enviados

with _conectar() as _con:
    _con.executescript(_ESQUEMA)
    # migração: bancos criados antes da função de modelos para download não têm estas colunas
    _colunas = {linha[1] for linha in _con.execute("PRAGMA table_info(documentos)")}
    for _nome, _tipo in (("descricao", "TEXT NOT NULL DEFAULT ''"), ("arquivo_salvo", "TEXT"),
                         ("download", "INTEGER NOT NULL DEFAULT 0")):
        if _nome not in _colunas:
            _con.execute(f"ALTER TABLE documentos ADD COLUMN {_nome} {_tipo}")


def _agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _como_dict(linha: sqlite3.Row) -> dict:
    d = dict(linha)
    d["fontes_citadas"] = json.loads(d["fontes_citadas"])
    d["etapas"] = json.loads(d["etapas"])
    d["validado_por_supervisor"] = bool(d["validado_por_supervisor"])
    return d


def salvar(setor: str, usuario_origem: str, pergunta: str, resposta: str, intencao: str,
           fontes: list[str], etapas: list[str], nivel_acesso: str = "interno_geral") -> str:
    ano = datetime.now(timezone.utc).year
    with _trava, _conectar() as con:
        n = con.execute("SELECT COUNT(*) FROM registros WHERE id_registro LIKE ?", (f"AT-{ano}-%",)).fetchone()[0]
        id_registro = f"AT-{ano}-{n + 1:06d}"
        con.execute(
            "INSERT INTO registros (id_registro, setor, nivel_acesso, data_criacao, usuario_origem, pergunta_usuario,"
            " resposta_agente, intencao, fontes_citadas, etapas) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (id_registro, setor, nivel_acesso, _agora(), usuario_origem[:80], pergunta[:2000], resposta[:8000],
             intencao, json.dumps(fontes, ensure_ascii=False), json.dumps(etapas, ensure_ascii=False)))
    return id_registro


def obter(id_registro: str) -> dict | None:
    with _conectar() as con:
        linha = con.execute("SELECT * FROM registros WHERE id_registro = ?", (id_registro,)).fetchone()
    return _como_dict(linha) if linha else None


def votar(id_registro: str, util: bool) -> bool:
    coluna = "votos_util" if util else "votos_nao_util"
    with _trava, _conectar() as con:
        return con.execute(f"UPDATE registros SET {coluna} = {coluna} + 1 WHERE id_registro = ?",
                           (id_registro,)).rowcount == 1


def validar(id_registro: str, supervisor: str, resposta_corrigida: str | None = None) -> dict | None:
    """Supervisor aprova (e opcionalmente corrige) a resposta. Ela vira fonte do RAG."""
    with _trava, _conectar() as con:
        if resposta_corrigida and resposta_corrigida.strip():
            con.execute("UPDATE registros SET resposta_agente = ? WHERE id_registro = ?",
                        (resposta_corrigida.strip()[:8000], id_registro))
        ok = con.execute("UPDATE registros SET validado_por_supervisor = 1, validado_por = ?, validado_em = ?"
                         " WHERE id_registro = ?", (supervisor[:80], _agora(), id_registro)).rowcount == 1
    if ok:
        _indice.invalidar()
    return obter(id_registro) if ok else None


def revogar(id_registro: str) -> bool:
    """Desfaz uma validação (resposta errada descoberta depois)."""
    with _trava, _conectar() as con:
        ok = con.execute("UPDATE registros SET validado_por_supervisor = 0, validado_por = NULL, validado_em = NULL"
                         " WHERE id_registro = ?", (id_registro,)).rowcount == 1
    if ok:
        _indice.invalidar()
    return ok


def listar(setor: str | None = None, apenas_validadas: bool = False, limite: int = 50) -> list[dict]:
    sql, params = "SELECT * FROM registros WHERE 1=1", []
    if setor:
        sql += " AND setor = ?"
        params.append(setor)
    if apenas_validadas:
        sql += " AND validado_por_supervisor = 1"
    sql += " ORDER BY data_criacao DESC, id_registro DESC LIMIT ?"
    params.append(int(limite))
    with _conectar() as con:
        return [_como_dict(l) for l in con.execute(sql, params).fetchall()]


def validadas() -> list[dict]:
    with _conectar() as con:
        return [_como_dict(l) for l in con.execute(
            "SELECT * FROM registros WHERE validado_por_supervisor = 1 AND intencao != 'fora_escopo'").fetchall()]


def como_trechos_rag() -> list[dict]:
    """Respostas validadas no formato de trecho do RAG (com fonte citável)."""
    return [{
        "texto": f"Pergunta já respondida e validada: {r['pergunta_usuario']} Resposta validada: {r['resposta_agente']}",
        "fonte": f"Atendimento {r['id_registro']} - Setor {r['setor']} (validado por {r['validado_por']})",
        "titulo": "Histórico validado por supervisores",
        "setor": r["setor"],
        "nivel_acesso": r["nivel_acesso"],
    } for r in validadas()]


class _IndicePerguntas:
    """Índice TF-IDF das perguntas VALIDADAS, para reaproveitar respostas (etapa 3 do PDF)."""

    def __init__(self):
        self._sujo, self._registros, self._vet, self._mat = True, [], None, None

    def invalidar(self):
        self._sujo = True

    def _montar(self):
        self._registros = validadas()
        if self._registros:
            self._vet = TfidfVectorizer(strip_accents="unicode", lowercase=True, analyzer="char_wb", ngram_range=(3, 5))
            self._mat = self._vet.fit_transform([r["pergunta_usuario"] for r in self._registros])
        self._sujo = False

    def procurar(self, pergunta: str, setor: str | None, limiar: float) -> dict | None:
        if self._sujo:
            self._montar()
        if not self._registros:
            return None
        notas = cosine_similarity(self._vet.transform([pergunta]), self._mat)[0]
        for i in notas.argsort()[::-1]:
            if notas[i] < limiar:
                return None
            r = self._registros[i]
            if r["nivel_acesso"] != "restrito_setor" or r["setor"] == setor:
                return {**r, "similaridade": round(float(notas[i]), 3)}
        return None


_indice = _IndicePerguntas()


def buscar_resposta_validada(pergunta: str, setor: str | None, limiar: float = 0.82) -> dict | None:
    """Se a dúvida já ocorreu e foi validada, devolve o registro (sem gastar chamada da LLM)."""
    achado = _indice.procurar(pergunta, setor, limiar)
    if achado:
        with _trava, _conectar() as con:
            con.execute("UPDATE registros SET reaproveitamentos = reaproveitamentos + 1 WHERE id_registro = ?",
                        (achado["id_registro"],))
    return achado


# ================================================================ ALIMENTAÇÃO PELOS PCs DA REDE
# Tudo entra PENDENTE; só vira fonte do agente depois que um supervisor valida.
TABELAS = {"atendimento": "registros", "chamado": "chamados", "documento": "documentos"}


def _proximo_id(con, tabela: str, prefixo: str, inicio: int = 1, casas: int = 6) -> str:
    ano = datetime.now(timezone.utc).year
    ids = [r[0] for r in con.execute(f"SELECT id_registro FROM {tabela} WHERE id_registro LIKE ?", (f"{prefixo}-{ano}-%",))]
    n = max([int(i.rsplit("-", 1)[1]) for i in ids] + [inicio - 1]) + 1
    return f"{prefixo}-{ano}-{n:0{casas}d}"


def registrar_chamado(setor: str, categoria: str, assunto: str, problema: str, causa: str, solucao: str,
                      tempo_resolucao_min: int, usuario_origem: str) -> str:
    with _trava, _conectar() as con:
        # numeração a partir de 9001 para não colidir com os chamados importados do CSV
        id_registro = _proximo_id(con, "chamados", "CH", inicio=9001, casas=4)
        con.execute("INSERT INTO chamados (id_registro, data, setor, categoria, assunto, problema, causa, solucao,"
                    " tempo_resolucao_min, usuario_origem) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (id_registro, _agora()[:10], setor, categoria[:60], assunto[:160], problema[:1000], causa[:1000],
                     solucao[:1500], int(tempo_resolucao_min), usuario_origem[:80]))
    return id_registro


def registrar_documento(titulo: str, nome_arquivo: str, setor: str, nivel_acesso: str, texto: str,
                        usuario_origem: str, descricao: str = "", original: bytes | None = None) -> str:
    """Grava o documento (pendente). Se 'original' vier, o arquivo fica guardado para download (modelos)."""
    with _trava, _conectar() as con:
        id_registro = _proximo_id(con, "documentos", "DOC", casas=4)
        salvo = None
        if original is not None:
            ARQUIVOS.mkdir(parents=True, exist_ok=True)
            salvo = f"{id_registro}{Path(nome_arquivo).suffix.lower()}"      # nome seguro: só o ID + extensão
            (ARQUIVOS / salvo).write_bytes(original)
        con.execute("INSERT INTO documentos (id_registro, data_criacao, titulo, nome_arquivo, setor, nivel_acesso, texto,"
                    " usuario_origem, descricao, arquivo_salvo, download) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (id_registro, _agora(), titulo[:200], nome_arquivo[:200], setor, nivel_acesso, texto[:300_000],
                     usuario_origem[:80], descricao[:1000], salvo, 1 if salvo else 0))
    return id_registro


def documento(id_registro: str) -> dict | None:
    with _conectar() as con:
        linha = con.execute("SELECT * FROM documentos WHERE id_registro = ?", (id_registro,)).fetchone()
    return dict(linha) if linha else None


def caminho_original(doc: dict) -> Path | None:
    """Arquivo original guardado (ou None se o documento não tem download)."""
    if not doc or not doc.get("download") or not doc.get("arquivo_salvo"):
        return None
    caminho = ARQUIVOS / Path(doc["arquivo_salvo"]).name
    return caminho if caminho.is_file() else None


def validar_item(tipo: str, id_registro: str, supervisor: str, resposta_corrigida: str | None = None) -> bool:
    """Valida um atendimento, um chamado ou um documento."""
    if tipo == "atendimento":
        return validar(id_registro, supervisor, resposta_corrigida) is not None
    tabela = TABELAS.get(tipo)
    if not tabela:
        return False
    with _trava, _conectar() as con:
        return con.execute(f"UPDATE {tabela} SET validado_por_supervisor = 1, validado_por = ?, validado_em = ?"
                           " WHERE id_registro = ?", (supervisor[:80], _agora(), id_registro)).rowcount == 1


def revogar_item(tipo: str, id_registro: str) -> bool:
    if tipo == "atendimento":
        return revogar(id_registro)
    tabela = TABELAS.get(tipo)
    if not tabela:
        return False
    with _trava, _conectar() as con:
        return con.execute(f"UPDATE {tabela} SET validado_por_supervisor = 0, validado_por = NULL, validado_em = NULL"
                           " WHERE id_registro = ?", (id_registro,)).rowcount == 1


def chamados(apenas_validadas: bool = True) -> list[dict]:
    sql = "SELECT * FROM chamados" + (" WHERE validado_por_supervisor = 1" if apenas_validadas else "")
    with _conectar() as con:
        return [dict(l) for l in con.execute(sql + " ORDER BY id_registro").fetchall()]


def documentos(apenas_validados: bool = True) -> list[dict]:
    sql = "SELECT * FROM documentos" + (" WHERE validado_por_supervisor = 1" if apenas_validados else "")
    with _conectar() as con:
        return [dict(l) for l in con.execute(sql + " ORDER BY id_registro").fetchall()]


def pendentes(limite: int = 50, setor: str | None = None) -> list[dict]:
    """Fila de curadoria: tudo que ainda não foi validado (de um setor, ou de todos para o administrador)."""
    itens = [{"tipo": "atendimento", "id_registro": r["id_registro"], "setor": r["setor"], "data": r["data_criacao"],
              "usuario_origem": r["usuario_origem"], "titulo": r["pergunta_usuario"], "conteudo": r["resposta_agente"],
              "votos_util": r["votos_util"], "votos_nao_util": r["votos_nao_util"]}
             for r in listar(limite=limite) if not r["validado_por_supervisor"] and r["intencao"] != "fora_escopo"]
    itens += [{"tipo": "chamado", "id_registro": c["id_registro"], "setor": c["setor"], "data": c["data"],
               "usuario_origem": c["usuario_origem"], "titulo": f"{c['categoria']} · {c['assunto']}",
               "conteudo": (f"Problema: {c['problema']}\nCausa: {c['causa']}\nSolução: {c['solucao']}\n"
                            f"Tempo até resolver: {c['tempo_resolucao_min']} min")}
              for c in chamados(apenas_validadas=False) if not c["validado_por_supervisor"]]
    itens += [{"tipo": "documento", "id_registro": d["id_registro"], "setor": d["setor"], "data": d["data_criacao"],
               "usuario_origem": d["usuario_origem"], "download": bool(d["download"]),
               "titulo": f"{d['titulo']} ({d['nome_arquivo']}, {d['nivel_acesso']})",
               "conteudo": d["texto"][:1200] + ("…" if len(d["texto"]) > 1200 else "")}
              for d in documentos(apenas_validados=False) if not d["validado_por_supervisor"]]
    if setor:
        itens = [i for i in itens if i["setor"] == setor]
    return sorted(itens, key=lambda i: i["data"], reverse=True)[:limite]


def setor_do_item(tipo: str, id_registro: str) -> str | None:
    """Setor dono de um atendimento, chamado ou documento (para o líder só validar o que é do seu setor)."""
    tabela = TABELAS.get(tipo)
    if not tabela:
        return None
    with _conectar() as con:
        linha = con.execute(f"SELECT setor FROM {tabela} WHERE id_registro = ?", (id_registro,)).fetchone()
    return linha[0] if linha else None


# ================================================================ MÉTRICAS DO PILOTO
FUSO = os.environ.get("FUSO_HORARIO", "America/Sao_Paulo")


def registrar_evento(setor: str, usuario_origem: str, resultado: str, chamadas_llm: int, pergunta: str,
                     id_registro: str | None = None):
    with _trava, _conectar() as con:
        con.execute("INSERT INTO eventos (data_hora, setor, usuario_origem, resultado, chamadas_llm, pergunta, id_registro)"
                    " VALUES (?,?,?,?,?,?,?)", (_agora(), setor, usuario_origem[:80], resultado, int(chamadas_llm),
                                                pergunta[:500], id_registro))


def metricas(dias: int = 30, setor: str | None = None) -> dict:
    """Números do piloto: volume, horário de pico, consumo da API, utilidade e o que falta documentar."""
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    fuso = ZoneInfo(FUSO)
    desde = (datetime.now(timezone.utc) - timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sql, params = "SELECT * FROM eventos WHERE data_hora >= ?", [desde]
    if setor:
        sql += " AND setor = ?"
        params.append(setor)
    with _conectar() as con:
        eventos = [dict(l) for l in con.execute(sql, params).fetchall()]
        filtro = " AND setor = ?" if setor else ""
        votos = con.execute("SELECT COALESCE(SUM(votos_util),0), COALESCE(SUM(votos_nao_util),0) FROM registros"
                            f" WHERE data_criacao >= ?{filtro}", params).fetchone()
        validadas = con.execute(f"SELECT COUNT(*) FROM registros WHERE validado_por_supervisor = 1{filtro}",
                                params[1:]).fetchone()[0]
    por_resultado, por_dia, por_hora, por_setor, chamadas_dia, usuarios = {}, {}, {}, {}, {}, set()
    for e in eventos:
        local = datetime.strptime(e["data_hora"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(fuso)
        dia, hora = local.strftime("%Y-%m-%d"), f"{local.hour:02d}h"
        por_resultado[e["resultado"]] = por_resultado.get(e["resultado"], 0) + 1
        por_dia[dia] = por_dia.get(dia, 0) + 1
        por_hora[hora] = por_hora.get(hora, 0) + 1
        por_setor[e["setor"]] = por_setor.get(e["setor"], 0) + 1
        chamadas_dia[dia] = chamadas_dia.get(dia, 0) + e["chamadas_llm"]
        usuarios.add(e["usuario_origem"])
    total = len(eventos)
    sem_fonte = [e for e in eventos if e["resultado"] == "sem_fonte"]
    return {
        "periodo_dias": dias, "setor": setor or "todos",
        "perguntas": total,
        "usuarios_distintos": len(usuarios),
        "por_resultado": por_resultado,
        "taxa_reaproveitamento": round(por_resultado.get("reaproveitada", 0) / total, 3) if total else 0,
        "taxa_sem_fonte": round(len(sem_fonte) / total, 3) if total else 0,
        "votos_util": int(votos[0]), "votos_nao_util": int(votos[1]),
        "respostas_validadas": int(validadas),
        "por_dia": dict(sorted(por_dia.items())),
        "por_hora": dict(sorted(por_hora.items())),
        "por_setor": por_setor,
        "chamadas_llm_total": sum(chamadas_dia.values()),
        "chamadas_llm_pico_dia": max(chamadas_dia.values(), default=0),
        "erros_de_cota_ou_api": por_resultado.get("erro_llm", 0),
        "perguntas_sem_fonte": [{"data": e["data_hora"], "setor": e["setor"], "pergunta": e["pergunta"]}
                                for e in sorted(sem_fonte, key=lambda e: e["data_hora"], reverse=True)[:30]],
    }



# ================================================================ ISSUES DO GITHUB
def salvar_issue(issue: dict) -> bool:
    """Grava ou atualiza uma issue. Devolve True se ela é nova."""
    with _trava, _conectar() as con:
        existe = con.execute("SELECT 1 FROM issues WHERE repo = ? AND numero = ?",
                             (issue["repo"], issue["numero"])).fetchone()
        con.execute("INSERT OR REPLACE INTO issues (repo, numero, dados, estado, setor, atualizada_em) VALUES (?,?,?,?,?,?)",
                    (issue["repo"], issue["numero"], json.dumps(issue, ensure_ascii=False), issue["estado"],
                     issue["setor"], issue["atualizada_em"]))
    return not existe


def remover_issue(repo: str, numero: int):
    with _trava, _conectar() as con:
        con.execute("DELETE FROM issues WHERE repo = ? AND numero = ?", (repo, numero))


def issues(repos: list[str] | None = None) -> list[dict]:
    with _conectar() as con:
        linhas = con.execute("SELECT dados FROM issues ORDER BY repo, numero").fetchall()
    todas = [json.loads(l[0]) for l in linhas]
    return [i for i in todas if repos is None or i["repo"] in repos]


def github_ultima_sincronizacao(repo: str) -> str | None:
    with _conectar() as con:
        linha = con.execute("SELECT ultima_sincronizacao FROM sincronizacao_github WHERE repo = ?", (repo,)).fetchone()
    return linha[0] if linha else None


def github_registrar_sincronizacao(repo: str, inicio: str, novas: int, atualizadas: int):
    with _trava, _conectar() as con:
        con.execute("INSERT INTO sincronizacao_github (repo, ultima_sincronizacao, ultima_tentativa, ultimo_erro, novas,"
                    " atualizadas) VALUES (?,?,?,NULL,?,?) ON CONFLICT(repo) DO UPDATE SET ultima_sincronizacao ="
                    " excluded.ultima_sincronizacao, ultima_tentativa = excluded.ultima_tentativa, ultimo_erro = NULL,"
                    " novas = excluded.novas, atualizadas = excluded.atualizadas",
                    (repo, inicio, _agora(), novas, atualizadas))


def github_registrar_erro(repo: str, erro: str):
    with _trava, _conectar() as con:
        con.execute("INSERT INTO sincronizacao_github (repo, ultima_tentativa, ultimo_erro) VALUES (?,?,?)"
                    " ON CONFLICT(repo) DO UPDATE SET ultima_tentativa = excluded.ultima_tentativa,"
                    " ultimo_erro = excluded.ultimo_erro", (repo, _agora(), erro[:300]))


def github_status() -> list[dict]:
    with _conectar() as con:
        sinc = {l["repo"]: dict(l) for l in con.execute("SELECT * FROM sincronizacao_github").fetchall()}
        contagem = {(l[0], l[1]): l[2] for l in con.execute(
            "SELECT repo, estado, COUNT(*) FROM issues GROUP BY repo, estado").fetchall()}
    repos = set(sinc) | {r for r, _ in contagem}
    return [{"repo": r, "abertas": contagem.get((r, "open"), 0), "fechadas": contagem.get((r, "closed"), 0),
             **{k: v for k, v in sinc.get(r, {}).items() if k != "repo"}} for r in sorted(repos)]
