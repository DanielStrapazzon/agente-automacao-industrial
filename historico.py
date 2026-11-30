"""
HISTÓRICO CENTRAL (etapa 6) — a "memória compartilhada" do PDF de arquitetura.

Todas as máquinas/usuários gravam aqui cada pergunta e resposta. O registro segue a estrutura do PDF:
  id_registro, setor, nivel_acesso, data_criacao, usuario_origem, pergunta_usuario, resposta_claude
  (aqui: resposta_agente, porque a LLM pode ser Gemini ou Claude), fontes_citadas, validado_por_supervisor

Ciclo de aprendizado SEM retreinar a LLM:
  1. o agente responde e o registro fica "pendente";
  2. usuários marcam "útil" / "não útil";
  3. um SUPERVISOR valida (pode corrigir o texto) -> a resposta vira FONTE do RAG na hora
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
"""


def _conectar() -> sqlite3.Connection:
    CAMINHO.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(CAMINHO, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


with _conectar() as _con:
    _con.executescript(_ESQUEMA)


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
            "SELECT * FROM registros WHERE validado_por_supervisor = 1 AND intencao != 'previsao'").fetchall()]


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
