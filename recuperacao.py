"""
Recuperação (o "R" do RAG): encontra os trechos mais relacionados com a pergunta.

Fontes indexadas (cada trecho guarda FONTE, SETOR e NÍVEL DE ACESSO, como no PDF de arquitetura):
  1. conhecimento/*.md     -> manuais e guias (o cabeçalho "---" de cada arquivo traz titulo/setor/nivel_acesso)
  2. dados/ocorrencias.csv -> chamados resolvidos (cada chamado vira um trecho citável: "Chamado OC-2026-0301")
  3. fatos_do_dataset()    -> frases com números reais calculados dos CSVs
  4. histórico validado    -> respostas aprovadas por supervisores (entram SEM reiniciar o app)

Busca HÍBRIDA (além do kit):
  - TF-IDF de palavras (1-2 gramas): entende "falha de comunicação no inversor";
  - TF-IDF de caracteres (3-5): tolera erros de digitação e pega códigos como "F01", "4-20mA", "PT100";
  - bônus para códigos exatos citados na pergunta (F01, OC-2026-0301, FR-02).

Controle de acesso: um usuário do setor X vê os trechos "interno_geral" de todos os setores e os
"restrito_setor" apenas do próprio setor.
"""
import re
import threading
import unicodedata
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ferramentas import OCORRENCIAS, fatos_do_dataset

BASE = Path(__file__).parent
SETORES = ["Manutenção", "Produção", "Automação", "Segurança", "Qualidade"]
STOPWORDS_PT = """a o as os um uma uns umas de do da dos das no na nos nas em por para com sem sobre
e ou que se qual quais quanto quanta quantos quantas como onde quando é são foi ser ter tem há mais menos
muito pouco me te lhe isso isto esse essa este esta ao aos à às pelo pela pelos pelas meu minha seu sua
devo fazer faço preciso pode posso""".split()
STOPWORDS_PT = sorted({"".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))
                       for w in STOPWORDS_PT})
_CODIGO = re.compile(r"\b(?:F\d{2}|OC-\d{4}-\d{4}|AT-\d{4}-\d{6}|[A-Z]{2}-\d{2})\b", re.I)


def _norm(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(texto)) if not unicodedata.combining(c)).casefold()


def _cabecalho(texto: str) -> tuple[dict, str]:
    """Lê o bloco '---' do início do .md (metadados simples chave: valor)."""
    meta = {}
    if texto.startswith("---"):
        _, bloco, texto = texto.split("---", 2)
        for linha in bloco.strip().splitlines():
            chave, _, valor = linha.partition(":")
            meta[chave.strip()] = valor.strip()
    return meta, texto


def trechos_dos_arquivos() -> list[dict]:
    """Cada parágrafo ou item de lista vira um trecho, com o título da sua seção."""
    trechos = []
    for arquivo in sorted((BASE / "conhecimento").glob("*.md")):
        meta, corpo = _cabecalho(arquivo.read_text(encoding="utf-8"))
        titulo_doc = meta.get("titulo", arquivo.stem)
        secao = ""
        for bloco in re.split(r"\n\s*\n|\n(?=\s*[-*] )|\n(?=#)", corpo):
            bloco = bloco.strip()
            if bloco.startswith("#"):
                cabeca, _, resto = bloco.partition("\n")
                secao = cabeca.strip("# ").strip()
                bloco = resto.strip()
            bloco = bloco.strip(" \n-*")
            if len(bloco) > 25:
                trechos.append({
                    "texto": f"{secao}: {bloco}" if secao else bloco,
                    "fonte": f"{arquivo.name} ({secao})" if secao else arquivo.name,
                    "titulo": titulo_doc,
                    "setor": meta.get("setor", "Geral"),
                    "nivel_acesso": meta.get("nivel_acesso", "interno_geral"),
                })
    return trechos


def trechos_das_ocorrencias(oc: pd.DataFrame = OCORRENCIAS) -> list[dict]:
    return [{
        "texto": (f"Chamado {r.id_registro} ({r.data}, máquina {r.maquina}, {r.equipamento}). "
                  f"Sintoma: {r.sintoma}. Causa: {r.causa}. Solução: {r.solucao}. "
                  f"Tempo de máquina parada: {r.tempo_parada_min} min."),
        "fonte": f"Chamado {r.id_registro} - Setor {r.setor}",
        "titulo": "Histórico de ocorrências resolvidas",
        "setor": r.setor,
        "nivel_acesso": "interno_geral",
    } for r in oc.itertuples()]


def pode_ver(trecho: dict, setor_usuario: str | None) -> bool:
    if trecho.get("nivel_acesso", "interno_geral") != "restrito_setor":
        return True
    return bool(setor_usuario) and _norm(trecho.get("setor")) == _norm(setor_usuario)


class Recuperador:
    def __init__(self, extras: list[dict] | None = None):
        self._trava = threading.Lock()
        self.base_fixa = trechos_dos_arquivos() + trechos_das_ocorrencias() + fatos_do_dataset()
        self.reconstruir(extras or [])

    def reconstruir(self, extras: list[dict]):
        """Refaz o índice (rápido: poucos milhares de trechos). Chamado quando um supervisor valida uma resposta."""
        trechos = self.base_fixa + extras
        textos = [t["texto"] for t in trechos]
        palavras = TfidfVectorizer(strip_accents="unicode", lowercase=True,
                                   stop_words=STOPWORDS_PT, ngram_range=(1, 2), sublinear_tf=True)
        caracteres = TfidfVectorizer(strip_accents="unicode", lowercase=True,
                                     analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        m1, m2 = palavras.fit_transform(textos), caracteres.fit_transform(textos)
        with self._trava:
            self.trechos, self.palavras, self.caracteres, self.m1, self.m2 = trechos, palavras, caracteres, m1, m2

    def buscar(self, pergunta: str, setor: str | None = None, k: int = 5, limiar: float = 0.08) -> list[dict]:
        """Até k trechos permitidos para o setor, do mais para o menos parecido."""
        if not pergunta.strip():
            return []
        with self._trava:
            trechos, palavras, caracteres, m1, m2 = self.trechos, self.palavras, self.caracteres, self.m1, self.m2
        notas = (0.65 * cosine_similarity(palavras.transform([pergunta]), m1)[0]
                 + 0.35 * cosine_similarity(caracteres.transform([pergunta]), m2)[0])
        codigos = {_norm(c) for c in _CODIGO.findall(pergunta)}
        if codigos:
            for i, t in enumerate(trechos):
                if any(re.search(rf"\b{re.escape(c)}\b", _norm(t["texto"] + " " + t["fonte"])) for c in codigos):
                    notas[i] += 0.25
        saida = []
        for i in notas.argsort()[::-1]:
            if notas[i] < limiar or len(saida) >= k:
                break
            if pode_ver(trechos[i], setor):
                saida.append({**trechos[i], "similaridade": round(float(notas[i]), 3)})
        return saida


RECUPERADOR = Recuperador()
