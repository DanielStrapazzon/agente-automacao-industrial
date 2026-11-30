"""
Dados e consultas DETERMINÍSTICAS (não usam a LLM).

  - SETORES                      -> setores da empresa (permissões e filtros)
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
SETORES = ["Programação", "Projetos", "Financeiro", "RH", "Comercial",
           "Administrativo / Compras", "TI / Suporte", "Marketing"]
SETOR_GERAL = "Geral"                                   # documentos para todos os setores

CHAMADOS_CSV = pd.read_csv(BASE / "dados" / "chamados.csv", sep=";")
COLUNAS_CHAMADO = list(CHAMADOS_CSV.columns)            # id_registro, data, setor, categoria, assunto, problema, causa, solucao, tempo_resolucao_min
CHAMADOS = CHAMADOS_CSV.copy()

# Consultas que a etapa 1 (LLM) pode escolher
COLUNAS_CONSULTA = ["quantidade_chamados", "tempo_resolucao_min"]
AGRUPAMENTOS = ["setor", "categoria"]


def norm(texto) -> str:
    """'  Programação ' e 'programacao' viram a mesma chave."""
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c)).casefold().strip()


def setor_valido(setor) -> str | None:
    """Nome oficial do setor (aceita sem acento, minúsculas e 'TI' / 'Compras' abreviados)."""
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


def estatisticas(coluna: str, agrupar_por: str = "", filtro_setor: str = "") -> dict:
    """Números REAIS do histórico de chamados. Ex.: quantos chamados por categoria no Financeiro."""
    if coluna not in COLUNAS_CONSULTA:
        return {"erro": f"consulta inválida; opções: {COLUNAS_CONSULTA}"}
    if agrupar_por and agrupar_por not in AGRUPAMENTOS:
        return {"erro": f"agrupamento inválido; opções: {AGRUPAMENTOS}"}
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
