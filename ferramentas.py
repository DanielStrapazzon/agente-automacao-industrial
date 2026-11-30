"""
Dados e modelo: tudo o que é DETERMINÍSTICO (não usa a LLM).

O agente (agente.py) decide QUANDO usar cada função; aqui fica O QUE cada uma faz:
  - preparar(entrada)             -> valida e converte o que o usuário disse (formato legível)
  - prever(entrada)               -> roda o modelo .joblib (classificação: falha sim/não + probabilidade)
  - diagnostico_fisico(entrada)   -> compara a entrada com os LIMITES de engenharia de cada modo de falha
  - casos_semelhantes(entrada)    -> ciclos reais parecidos no dataset (validação da previsão)
  - estatisticas(coluna, grupo)   -> números exatos do dataset da FR-02 ou das ocorrências (pandas)
  - fatos_do_dataset()            -> frases com números reais, para a base do RAG

Retornem sempre tipos nativos (float, int, str, list, dict): numpy.int64 e NaN quebram o JSON.
"""
import json
import logging
import math
import re
import unicodedata
from pathlib import Path

import joblib
import pandas as pd
import sklearn

import engenharia  # noqa: F401  (o Pipeline salvo referencia engenharia.adicionar_variaveis)

log = logging.getLogger(__name__)
BASE = Path(__file__).parent
MODELO = joblib.load(BASE / "modelo" / "modelo.joblib")
METRICAS = json.loads((BASE / "modelo" / "metricas.json").read_text(encoding="utf-8"))
DF = pd.read_csv(BASE / "dados" / "dataset_legivel.csv")
OCORRENCIAS = pd.read_csv(BASE / "dados" / "ocorrencias.csv", sep=";")

TAREFA = "classificacao"
ALVO = "falha"                                           # classes "sim" / "nao"
POSITIVA = "sim"
NUMERICAS = list(engenharia.ENTRADAS_NUMERICAS)          # temp_ar_c, temp_processo_c, rotacao_rpm, torque_nm, desgaste_min
CATEGORICAS = ["tipo_produto"]
UNIDADE_ALVO = "classe (falha da máquina: sim/nao)"
MAQUINA = "fresadora CNC FR-02"

# Atributos de entrada: o agente usa isto para extrair os valores da conversa e pedir o que falta.
ATRIBUTOS = {
    "tipo_produto": {"tipo": "texto", "descricao": "tipo de produto em usinagem: L (baixa exigência), M (média) ou H (alta)"},
    "temp_ar_c": {"tipo": "numero", "unidade": "°C", "descricao": "temperatura do ar ambiente em °C"},
    "temp_processo_c": {"tipo": "numero", "unidade": "°C", "descricao": "temperatura do processo (cabeçote) em °C"},
    "rotacao_rpm": {"tipo": "inteiro", "unidade": "rpm", "descricao": "rotação do fuso em rpm"},
    "torque_nm": {"tipo": "numero", "unidade": "N·m", "descricao": "torque no fuso em N·m"},
    "desgaste_min": {"tipo": "inteiro", "unidade": "min", "descricao": "tempo de uso da ferramenta de corte em minutos"},
}

# Limites de engenharia dos modos de falha (manual da FR-02 / regras do AI4I 2020)
LIMITES = {
    "desgaste_troca_min": 200, "desgaste_quebra_max_min": 240,
    "dif_temp_min_c": 8.6, "rotacao_min_dissipacao_rpm": 1380,
    "potencia_min_w": 3500, "potencia_max_w": 9000,
    "sobrecarga_por_produto": {"L": 11000, "M": 12000, "H": 13000},
}

if METRICAS.get("sklearn_version") != sklearn.__version__:
    log.error("ATENÇÃO: modelo salvo com scikit-learn %s, mas o servidor usa %s. Ajustem o requirements.txt.",
              METRICAS.get("sklearn_version"), sklearn.__version__)


def _norm(texto) -> str:
    """'  Manutenção ' e 'manutencao' viram a mesma chave."""
    texto = unicodedata.normalize("NFKD", str(texto))
    return "".join(c for c in texto if not unicodedata.combining(c)).casefold().strip()


def _nativo(v):
    """numpy.int64 -> int, numpy.float64 -> float (para virar JSON)."""
    return v.item() if hasattr(v, "item") else v


# sinônimos aceitos para o tipo de produto ("baixa", "alto", "tipo h"...)
_SINONIMOS_PRODUTO = {"l": "L", "baixa": "L", "baixo": "L", "low": "L",
                      "m": "M", "media": "M", "medio": "M", "medium": "M",
                      "h": "H", "alta": "H", "alto": "H", "high": "H"}
CATEGORIAS = {"tipo_produto": {**{_norm(v): v for v in DF["tipo_produto"].unique()}, **_SINONIMOS_PRODUTO}}
ATRIBUTOS["tipo_produto"]["valores"] = sorted(DF["tipo_produto"].unique().tolist())
FAIXAS = {col: (float(DF[col].min()), float(DF[col].max())) for col in NUMERICAS}
DESVIOS = {col: float(DF[col].std()) or 1.0 for col in NUMERICAS}

# Consultas que a etapa 1 (LLM) pode escolher. A LLM só ESCOLHE; quem calcula é o pandas.
COLUNAS_CONSULTA = NUMERICAS + [ALVO, "modo_falha", "tempo_parada_min", "quantidade_ocorrencias"]
AGRUPAMENTOS = ["tipo_produto", ALVO, "modo_falha", "setor", "maquina", "equipamento"]
_COLUNAS_OCORRENCIAS = {"tempo_parada_min", "quantidade_ocorrencias"}
_GRUPOS_OCORRENCIAS = {"setor", "maquina", "equipamento"}


# ---------------------------------------------------------------- PONTE: legível -> modelo
def para_o_modelo(entrada: dict) -> pd.DataFrame:
    """Entrada legível -> DataFrame que o modelo espera.
    Caso 1 (o nosso): engenharia de variáveis, escala e one-hot estão DENTRO do Pipeline salvo,
    então basta montar o DataFrame com as colunas na ordem do treino."""
    return pd.DataFrame([entrada])[NUMERICAS + CATEGORICAS]


def conferir_transformacao() -> dict:
    """Refaz as previsões da amostra salva no treino passando pela ponte. Se não bater, a ponte está errada."""
    arquivo = BASE / "modelo" / "amostra_conferencia.json"
    if not arquivo.exists():
        return {"ok": False, "detalhes": ["modelo/amostra_conferencia.json não existe: rode python treinar.py"]}
    problemas = []
    for item in json.loads(arquivo.read_text(encoding="utf-8")):
        try:
            obtido = str(_nativo(MODELO.predict(para_o_modelo(item["entrada"]))[0]))
        except Exception as e:
            problemas.append(f"o modelo recusou a entrada ({type(e).__name__}: {str(e)[:200]})")
            continue
        if obtido != str(item["previsao_no_treino"]):
            problemas.append(f"entrada {item['entrada']}: esperado {item['previsao_no_treino']}, obtido {obtido}")
    return {"ok": not problemas, "detalhes": problemas}


def faltando(entrada: dict) -> list[str]:
    return [a for a in ATRIBUTOS if entrada.get(a) in (None, "")]


# ---------------------------------------------------------------- validação da entrada
_MILHAR = r"-?[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?"
_POR_EXTENSO = {"zero": 0, "um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5,
                "seis": 6, "sete": 7, "oito": 8, "nove": 9, "dez": 10, "vinte": 20, "trinta": 30,
                "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70, "oitenta": 80,
                "noventa": 90, "cem": 100, "duzentos": 200, "trezentos": 300}


def _numero(valor) -> float:
    """'40', '40 Nm', '1.500 rpm', '2,5', '1,5 mil', 'uns 40', 'quarenta' -> float (formato brasileiro)."""
    s = str(valor)
    m = re.search(_MILHAR + r"(?![\d.])|-?\d+(?:[.,]\d+)?", s)
    if not m:
        palavras = [_POR_EXTENSO[p] for p in _norm(s).split() if p in _POR_EXTENSO]
        if not palavras:
            raise ValueError(valor)
        return float(sum(palavras))
    t = m.group()
    t = t.replace(".", "").replace(",", ".") if re.fullmatch(_MILHAR, t) else t.replace(",", ".")
    x = float(t)
    if not math.isfinite(x):
        raise ValueError(valor)
    return x * 1000 if re.search(r"\bmil\b", s, re.I) else x


def _temperatura(valor) -> float:
    """Aceita °C, K ('300 K') e °F ('80 °F'). O modelo trabalha em °C."""
    x = _numero(valor)
    s = str(valor).strip()
    if re.search(r"\d\s*k(elvin)?\b", s, re.I) or (x > 200 and "c" not in s.lower()):
        return round(x - 273.15, 2)
    if re.search(r"°?\s*f\b|fahrenheit", s, re.I):
        return round((x - 32) * 5 / 9, 2)
    return x


def _regras_do_dominio(e: dict) -> list[str]:
    """Valores IMPOSSÍVEIS no mundo real -> erro (não prevê)."""
    erros = []
    if e["rotacao_rpm"] <= 0 or e["torque_nm"] <= 0:
        erros.append("a rotação e o torque precisam ser maiores que zero para um ciclo de usinagem")
    if e["desgaste_min"] < 0:
        erros.append("o tempo de uso da ferramenta não pode ser negativo")
    if not -30 <= e["temp_ar_c"] <= 60:
        erros.append("a temperatura do ar precisa estar entre -30 °C e 60 °C (ambiente industrial)")
    if e["temp_processo_c"] < e["temp_ar_c"] - 2:
        erros.append("a temperatura do processo não pode ser menor que a do ar ambiente: o cabeçote aquece com o trabalho")
    if e["rotacao_rpm"] > 20000:
        erros.append("a rotação informada passa do limite físico do fuso da FR-02")
    return erros


def preparar(entrada: dict) -> tuple[dict, list[str], list[str]]:
    """Converte tipos/unidades e separa ERROS (impossível) de ALERTAS (fora da faixa do treino)."""
    pronto, erros, alertas = {}, [], []
    for nome, info in ATRIBUTOS.items():
        valor = entrada.get(nome)
        if info["tipo"] == "texto":
            achado = CATEGORIAS[nome].get(_norm(valor).replace("tipo ", "").replace("produto ", "").strip())
            if achado is None:
                erros.append(f"{nome} '{str(valor)[:40]}' não existe. Opções: {info['valores']}")
            pronto[nome] = achado
            continue
        try:
            x = _temperatura(valor) if nome.startswith("temp_") else _numero(valor)
        except (TypeError, ValueError):
            erros.append(f"{nome} precisa ser um número (recebido: {str(valor)[:40]!r})")
            continue
        if info["tipo"] == "inteiro":
            x = int(round(x))
        pronto[nome] = x
    if erros:
        return pronto, erros, alertas
    erros += _regras_do_dominio(pronto)
    for col in NUMERICAS:
        mn, mx = FAIXAS[col]
        if not erros and not (mn <= pronto[col] <= mx):
            alertas.append(f"{col}={pronto[col]:g} está fora da faixa do dataset ({mn:g} a {mx:g}); "
                           "a previsão é uma extrapolação")
    return pronto, erros, alertas


# ---------------------------------------------------------------- modelo e diagnóstico
def prever(entrada: dict) -> dict:
    X = para_o_modelo(entrada)
    classe = str(_nativo(MODELO.predict(X)[0]))
    probs = {str(c): round(float(p), 3) for c, p in zip(MODELO.classes_, MODELO.predict_proba(X)[0])}
    return {
        "previsao": classe,
        "probabilidade_falha": probs.get(POSITIVA, 0.0),
        "probabilidades": probs,
        "acuracia_teste": float(METRICAS["acuracia_teste"]),
        "f1_teste": float(METRICAS["f1_teste"]),
        "recall_teste": float(METRICAS.get("recall_teste", 0)),
        "precisao_teste": float(METRICAS.get("precisao_teste", 0)),
    }


def diagnostico_fisico(entrada: dict) -> dict:
    """Compara a entrada com os limites de engenharia de cada modo de falha (sem ML).
    Serve para EXPLICAR a previsão: qual condição está perto ou além do limite."""
    potencia = entrada["torque_nm"] * entrada["rotacao_rpm"] * 2 * math.pi / 60
    dif = entrada["temp_processo_c"] - entrada["temp_ar_c"]
    sobrecarga = entrada["desgaste_min"] * entrada["torque_nm"]
    limite_sob = LIMITES["sobrecarga_por_produto"][entrada["tipo_produto"]]
    modos = {
        "desgaste_ferramenta": {
            "valor": entrada["desgaste_min"], "limite": f"troca preventiva em {LIMITES['desgaste_troca_min']} min "
                                                     f"(quebra entre {LIMITES['desgaste_troca_min']} e {LIMITES['desgaste_quebra_max_min']} min)",
            "situacao": "acima do limite" if entrada["desgaste_min"] >= LIMITES["desgaste_troca_min"]
                        else "atenção" if entrada["desgaste_min"] >= 180 else "normal"},
        "dissipacao_calor": {
            "valor": round(dif, 1), "rotacao_rpm": entrada["rotacao_rpm"],
            "limite": f"diferença de temperatura < {LIMITES['dif_temp_min_c']} °C com rotação < {LIMITES['rotacao_min_dissipacao_rpm']} rpm",
            "situacao": "acima do limite" if dif < LIMITES["dif_temp_min_c"] and entrada["rotacao_rpm"] < LIMITES["rotacao_min_dissipacao_rpm"]
                        else "atenção" if dif < 9.5 and entrada["rotacao_rpm"] < 1500 else "normal"},
        "potencia": {
            "valor": round(potencia), "limite": f"faixa normal de {LIMITES['potencia_min_w']} W a {LIMITES['potencia_max_w']} W",
            "situacao": "acima do limite" if not LIMITES["potencia_min_w"] <= potencia <= LIMITES["potencia_max_w"]
                        else "atenção" if not 4000 <= potencia <= 8500 else "normal"},
        "sobrecarga": {
            "valor": round(sobrecarga), "limite": f"desgaste × torque até {limite_sob} min·N·m para produto {entrada['tipo_produto']}",
            "situacao": "acima do limite" if sobrecarga > limite_sob else "atenção" if sobrecarga > 0.85 * limite_sob else "normal"},
    }
    criticos = [m for m, d in modos.items() if d["situacao"] == "acima do limite"]
    return {"modos": modos, "modos_acima_do_limite": criticos,
            "observacao": "limites do manual da FR-02; falhas aleatórias (cerca de 0,1% dos ciclos) não aparecem aqui"}


def casos_semelhantes(entrada: dict, previsao: str | None = None, quantidade: int = 7) -> dict:
    """Ciclos reais mais parecidos (mesmo tipo de produto, distância padronizada nas numéricas)."""
    base = DF[DF["tipo_produto"] == entrada["tipo_produto"]]
    dist = sum(((base[c] - entrada[c]) / DESVIOS[c]) ** 2 for c in NUMERICAS) ** 0.5
    proximos = base.assign(_d=dist).nsmallest(quantidade, "_d").drop(columns="_d")
    contagem = {str(c): int(n) for c, n in proximos[ALVO].value_counts().items()}
    resultado = {
        "casos": json.loads(proximos.to_json(orient="records", force_ascii=False)),
        "classes_dos_casos": contagem,
        "classe_mais_comum_nos_casos": max(contagem, key=contagem.get),
        "observacao": "os casos vêm do mesmo dataset usado no treino: a comparação é indicativa, não uma prova",
    }
    if previsao is not None:
        resultado["previsao_concorda_com_a_maioria"] = str(previsao) == resultado["classe_mais_comum_nos_casos"]
    return resultado


# ---------------------------------------------------------------- consultas aos dados
def _estatisticas_ocorrencias(coluna: str, agrupar_por: str) -> dict:
    oc = OCORRENCIAS
    if coluna == "quantidade_ocorrencias":
        if not agrupar_por:
            return {"coluna": coluna, "total_de_chamados": int(len(oc))}
        cont = oc[agrupar_por].value_counts()
        return {"coluna": coluna, "por_grupo": [{agrupar_por: str(g), "chamados": int(n)} for g, n in cont.items()]}
    resumo = ["count", "sum", "mean", "median", "min", "max"]
    if agrupar_por:
        tabela = oc.groupby(agrupar_por)["tempo_parada_min"].agg(resumo).round(1)
        tabela = tabela.sort_values("sum", ascending=False).reset_index()
        return {"coluna": coluna, "unidade": "minutos de máquina parada",
                "por_grupo": json.loads(tabela.to_json(orient="records", force_ascii=False))}
    serie = oc["tempo_parada_min"].agg(resumo).round(1)
    return {"coluna": coluna, "unidade": "minutos de máquina parada", "resumo": {k: float(v) for k, v in serie.items()}}


def estatisticas(coluna: str, agrupar_por: str = "") -> dict:
    """Estatísticas REAIS de uma coluna, opcionalmente por grupo."""
    if coluna not in COLUNAS_CONSULTA:
        return {"erro": f"coluna inválida; opções: {COLUNAS_CONSULTA}"}
    if agrupar_por and agrupar_por not in AGRUPAMENTOS:
        return {"erro": f"agrupamento inválido; opções: {AGRUPAMENTOS}"}
    if coluna in _COLUNAS_OCORRENCIAS or agrupar_por in _GRUPOS_OCORRENCIAS:
        if coluna not in _COLUNAS_OCORRENCIAS:
            coluna = "quantidade_ocorrencias"
        if agrupar_por and agrupar_por not in _GRUPOS_OCORRENCIAS:
            return {"erro": "as ocorrências só podem ser agrupadas por setor, maquina ou equipamento"}
        return {"fonte": "histórico de chamados (dados/ocorrencias.csv)", **_estatisticas_ocorrencias(coluna, agrupar_por)}

    fonte = {"fonte": f"dataset de ciclos da {MAQUINA} (dados/dataset_legivel.csv)"}
    if coluna in (ALVO, "modo_falha"):                 # categóricas: conta em vez de tirar média
        classes = DF[coluna].astype(str)
        if agrupar_por and agrupar_por != coluna:
            cont = pd.crosstab(DF[agrupar_por], classes)
            prop = pd.crosstab(DF[agrupar_por], classes, normalize="index")
            return {**fonte, "coluna": coluna, "por_grupo": [
                {agrupar_por: str(g), "total": int(cont.loc[g].sum()),
                 "contagem": {str(c): int(cont.loc[g, c]) for c in cont.columns},
                 "proporcao": {str(c): round(float(prop.loc[g, c]), 4) for c in prop.columns}}
                for g in cont.index]}
        cont = classes.value_counts()
        return {**fonte, "coluna": coluna, "total": int(cont.sum()),
                "contagem_por_classe": {str(c): int(n) for c, n in cont.items()},
                "proporcao_por_classe": {str(c): round(float(n) / int(cont.sum()), 4) for c, n in cont.items()}}
    resumo = ["count", "mean", "median", "min", "max"]
    if agrupar_por:
        tabela = DF.groupby(agrupar_por)[coluna].agg(resumo).round(2).reset_index()
        return {**fonte, "coluna": coluna, "unidade": ATRIBUTOS[coluna].get("unidade", ""),
                "por_grupo": json.loads(tabela.to_json(orient="records", force_ascii=False))}
    serie = DF[coluna].agg(resumo).round(2)
    return {**fonte, "coluna": coluna, "unidade": ATRIBUTOS[coluna].get("unidade", ""),
            "resumo": {k: float(v) for k, v in serie.items()}}


def fatos_do_dataset() -> list[dict]:
    """Frases com números reais, geradas dos CSVs, para a base de conhecimento do RAG."""
    fonte = {"fonte": "Dataset da FR-02 (calculado)", "setor": "Geral", "nivel_acesso": "interno_geral"}
    classes = DF[ALVO]
    prop = classes.value_counts(normalize=True)
    fatos = [
        f"O dataset da {MAQUINA} tem {len(DF)} ciclos de usinagem. A coluna-alvo é '{ALVO}' ({UNIDADE_ALVO}).",
        "Proporção de ciclos com falha: " + "; ".join(f"{c}: {p:.4f}" for c, p in prop.items()) + ".",
        "Quantidade de falhas por modo de falha: " + "; ".join(
            f"{m}: {n}" for m, n in DF.loc[DF[ALVO] == POSITIVA, "modo_falha"].value_counts().items()) + ".",
        f"Desempenho do modelo no teste ({METRICAS.get('modelo', '')}): acurácia = {METRICAS['acuracia_teste']}; "
        f"F1 da classe falha = {METRICAS['f1_teste']}; recall = {METRICAS.get('recall_teste')}; "
        f"precisão = {METRICAS.get('precisao_teste')}.",
    ]
    mc = METRICAS.get("matriz_confusao_teste")
    if mc:
        fatos.append(f"Matriz de confusão do modelo no teste: {mc['verdadeiro_positivo']} falhas previstas corretamente, "
                     f"{mc['falso_negativo']} falhas não detectadas (falsos negativos), {mc['falso_positivo']} alarmes falsos "
                     f"e {mc['verdadeiro_negativo']} ciclos normais previstos corretamente.")
    if METRICAS.get("importancia_variaveis"):
        fatos.append("Qual variável mais influencia a falha? Importância das variáveis no modelo: "
                     + "; ".join(f"{k} = {v}" for k, v in list(METRICAS["importancia_variaveis"].items())[:6]) + ".")
    for col in NUMERICAS:
        s = DF[col]
        medias = DF.groupby(classes)[col].mean()
        fatos.append(f"A coluna '{col}' ({ATRIBUTOS[col]['descricao']}) varia de {s.min():g} a {s.max():g}, "
                     f"com média {s.mean():.2f}; média por classe de falha: "
                     + "; ".join(f"{c}: {m:.2f}" for c, m in medias.items()) + ".")
    taxa = (classes == POSITIVA).groupby(DF["tipo_produto"]).mean().sort_values(ascending=False)
    fatos.append("Taxa de falha por tipo de produto, da maior para a menor: "
                 + "; ".join(f"{k}: {v:.4f}" for k, v in taxa.items()) + ".")
    parada = OCORRENCIAS.groupby("equipamento")["tempo_parada_min"].sum().sort_values(ascending=False).head(5)
    fatos.append("Equipamentos com mais tempo de máquina parada no histórico de chamados (minutos somados): "
                 + "; ".join(f"{k}: {int(v)}" for k, v in parada.items()) + ".")
    por_maquina = OCORRENCIAS["maquina"].value_counts()
    fatos.append(f"O histórico tem {len(OCORRENCIAS)} chamados resolvidos. Chamados por máquina: "
                 + "; ".join(f"{k}: {int(v)}" for k, v in por_maquina.items()) + ".")
    return [{"texto": f, "titulo": "Fatos calculados dos dados", **fonte} for f in fatos]


_conferencia = conferir_transformacao()
if not _conferencia["ok"]:
    log.error("ATENÇÃO: a ponte para_o_modelo() NÃO reproduz o treino: %s", _conferencia["detalhes"][:3])
