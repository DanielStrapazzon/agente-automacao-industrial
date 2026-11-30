"""
Dados e consultas DETERMINÍSTICAS (não usam a LLM).

  - SETORES                      -> setores ATIVOS da central (config/central.json)
  - CHAMADOS                     -> histórico de chamados resolvidos: CSV inicial + os validados vindos da rede
  - estatisticas(coluna, grupo)  -> números exatos do histórico de chamados (pandas)
  - fatos_dos_chamados()         -> frases com números reais, para a base do RAG

A LLM nunca calcula nada: ela só ESCOLHE qual consulta rodar (etapa 1) e redige com o resultado.
Retorne sempre tipos nativos (int, float, str, list, dict): numpy.int64 e NaN quebram o JSON.
"""
import json
import unicodedata
from pathlib import Path

import pandas as pd

BASE = Path(__file__).parent

# Setores ATIVOS vêm de config/central.json: para escalar a central, basta ativar um setor lá.
# Documentos e chamados de setores ainda não ativos ficam guardados, mas não aparecem nem são buscados.
CONFIG = json.loads((BASE / "config" / "central.json").read_text(encoding="utf-8"))
SETORES = list(CONFIG["setores_ativos"])
SETORES_TODOS = SETORES + [s for s in CONFIG.get("setores_disponiveis", []) if s not in SETORES]
SETOR_GERAL = "Geral"                                   # documentos para todos os setores
EXEMPLOS = {s: e for s, e in CONFIG.get("exemplos", {}).items() if s in SETORES}


def setor_ativo(setor) -> bool:
    """O conteúdo deste setor deve ser buscado? ('Geral' vale sempre.)"""
    return setor == SETOR_GERAL or setor in SETORES


CHAMADOS_CSV = pd.read_csv(BASE / "dados" / "chamados.csv", sep=";")
CHAMADOS_CSV = CHAMADOS_CSV[CHAMADOS_CSV["setor"].map(setor_ativo)].reset_index(drop=True)
COLUNAS_CHAMADO = list(CHAMADOS_CSV.columns)            # id_registro, data, setor, categoria, assunto, problema, causa, solucao, tempo_resolucao_min
CHAMADOS = CHAMADOS_CSV.copy()

# Consultas que a etapa 1 (LLM) pode escolher
COLUNAS_CONSULTA = ["quantidade_chamados", "tempo_resolucao_min", "quantidade_issues"]
AGRUPAMENTOS = ["setor", "categoria", "estado", "label", "repositorio"]
_GRUPOS_ISSUES = {"setor", "estado", "label", "repositorio"}
ISSUES = pd.DataFrame(columns=["repositorio", "numero", "estado", "label", "setor"])   # 1 linha por issue x label


def norm(texto) -> str:
    """'  Programação ' e 'programacao' viram a mesma chave."""
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c)).casefold().strip()


def setor_valido(setor) -> str | None:
    """Nome oficial de um setor ATIVO (aceita sem acento, minúsculas e 'TI' / 'Compras' abreviados)."""
    alvo = norm(setor or "")
    if not alvo:
        return None
    for s in SETORES:
        n = norm(s)
        if alvo == n or alvo in [p.strip() for p in n.split("/")]:
            return s
    return None


def usar_chamados(novos: list[dict]):
    """Junta ao CSV os chamados registrados pelos PCs da rede e já validados (estatísticas + RAG)."""
    global CHAMADOS
    extras = pd.DataFrame([{c: n[c] for c in COLUNAS_CHAMADO} for n in novos], columns=COLUNAS_CHAMADO)
    CHAMADOS = pd.concat([CHAMADOS_CSV, extras], ignore_index=True) if len(extras) else CHAMADOS_CSV.copy()


def usar_issues(lista: list[dict]):
    """Issues importadas do GitHub (github_issues.py) para as estatísticas. Uma linha por label."""
    global ISSUES
    linhas = []
    for i in lista:
        if not setor_ativo(i["setor"]):
            continue
        estado = "aberta" if i["estado"] == "open" else "fechada"
        for label in (i["labels"] or ["(sem label)"]):
            linhas.append({"repositorio": i["repo"], "numero": i["numero"], "estado": estado, "label": label,
                           "setor": i["setor"]})
    ISSUES = pd.DataFrame(linhas, columns=["repositorio", "numero", "estado", "label", "setor"])


def _estatisticas_issues(agrupar_por: str, filtro_setor: str) -> dict:
    df = ISSUES
    saida = {"fonte": "issues do GitHub importadas", "consulta": "quantidade_issues"}
    setor = setor_valido(filtro_setor)
    if setor:
        df = df[df["setor"] == setor]
        saida["filtro_setor"] = setor
    unicas = df.drop_duplicates(["repositorio", "numero"])
    if not agrupar_por:
        cont = unicas["estado"].value_counts()
        return {**saida, "total_de_issues": int(len(unicas)), "por_estado": {str(k): int(v) for k, v in cont.items()}}
    if agrupar_por not in _GRUPOS_ISSUES:
        return {"erro": "issues podem ser agrupadas por estado, label, repositorio ou setor"}
    base = df if agrupar_por == "label" else unicas
    tabela = pd.crosstab(base[agrupar_por], base["estado"])
    return {**saida, "por_grupo": [{agrupar_por: str(g), **{str(c): int(tabela.loc[g, c]) for c in tabela.columns},
                                    "total": int(tabela.loc[g].sum())}
                                   for g in tabela.sum(axis=1).sort_values(ascending=False).index]}


def estatisticas(coluna: str, agrupar_por: str = "", filtro_setor: str = "") -> dict:
    """Números REAIS do histórico de chamados. Ex.: quantos chamados por categoria no Financeiro."""
    if coluna not in COLUNAS_CONSULTA:
        return {"erro": f"consulta inválida; opções: {COLUNAS_CONSULTA}"}
    if agrupar_por and agrupar_por not in AGRUPAMENTOS:
        return {"erro": f"agrupamento inválido; opções: {AGRUPAMENTOS}"}
    if coluna == "quantidade_issues":
        return _estatisticas_issues(agrupar_por, filtro_setor)
    if agrupar_por and agrupar_por not in ("setor", "categoria"):
        return {"erro": "chamados podem ser agrupados por setor ou categoria"}
    df = CHAMADOS
    saida = {"fonte": "histórico de chamados resolvidos", "consulta": coluna}
    setor = setor_valido(filtro_setor)
    if setor:
        df = df[df["setor"] == setor]
        saida["filtro_setor"] = setor
    if df.empty:
        return {**saida, "total_de_chamados": 0}
    if coluna == "quantidade_chamados":
        if not agrupar_por:
            return {**saida, "total_de_chamados": int(len(df))}
        cont = df[agrupar_por].value_counts()
        return {**saida, "por_grupo": [{agrupar_por: str(g), "chamados": int(n)} for g, n in cont.items()]}
    resumo = ["count", "mean", "median", "min", "max", "sum"]
    saida["unidade"] = "minutos até a solução"
    if agrupar_por:
        tabela = df.groupby(agrupar_por)["tempo_resolucao_min"].agg(resumo).round(1)
        tabela = tabela.sort_values("sum", ascending=False).reset_index()
        return {**saida, "por_grupo": json.loads(tabela.to_json(orient="records", force_ascii=False))}
    serie = df["tempo_resolucao_min"].agg(resumo).round(1)
    return {**saida, "resumo": {k: float(v) for k, v in serie.items()}}


def fatos_dos_chamados() -> list[dict]:
    """Frases com números reais do histórico, para o RAG responder perguntas gerais sobre os chamados."""
    df = CHAMADOS
    meta = {"fonte": "Histórico de chamados (calculado)", "titulo": "Fatos calculados dos chamados",
            "setor": SETOR_GERAL, "nivel_acesso": "interno_geral"}
    por_setor = df["setor"].value_counts()
    por_categoria = df["categoria"].value_counts().head(8)
    tempo = df.groupby("setor")["tempo_resolucao_min"].mean().sort_values(ascending=False)
    fatos = [
        f"O histórico tem {len(df)} chamados resolvidos. Chamados por setor: "
        + "; ".join(f"{s}: {int(n)}" for s, n in por_setor.items()) + ".",
        "Categorias com mais chamados: " + "; ".join(f"{c}: {int(n)}" for c, n in por_categoria.items()) + ".",
        "Tempo médio até a solução por setor, em minutos: "
        + "; ".join(f"{s}: {v:.1f}" for s, v in tempo.items()) + ".",
    ]
    return [{"texto": f, **meta} for f in fatos]
