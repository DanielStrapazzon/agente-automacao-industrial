"""
Recuperação (o "R" do RAG): encontra os trechos mais relacionados com a pergunta.

Fontes indexadas — cada trecho guarda FONTE, SETOR e NÍVEL DE ACESSO, como no PDF de arquitetura:
  1. conhecimento/*.md       -> procedimentos de cada setor (o cabeçalho "---" traz titulo/setor/nivel_acesso)
  2. dados/chamados.csv      -> chamados resolvidos (cada um vira um trecho citável: "Chamado CH-2026-0131")
  3. fatos_dos_chamados()    -> frases com números reais calculados do histórico
  4. respostas validadas     -> respostas do chat aprovadas por um líder de setor
  5. alimentação pela rede   -> chamados e documentos enviados pelos PCs e validados

Busca HÍBRIDA:
  - TF-IDF de palavras (1-2 gramas): entende "reembolso de estacionamento";
  - TF-IDF de caracteres (3-5): tolera erros de digitação ("reenbolso") e variações ("VPN"/"vpn");
  - bônus para códigos exatos citados na pergunta (CH-2026-0131, rejeição 539).

Controle de acesso: todo mundo vê os trechos "interno_geral"; os "restrito_setor" só aparecem
para quem está no setor dono do conteúdo.
"""
import re
import threading
from pathlib import Path

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

import ferramentas as F

BASE = Path(__file__).parent
STOPWORDS_PT = """a o as os um uma uns umas de do da dos das no na nos nas em por para com sem sobre
e ou que se qual quais quanto quanta quantos quantas como onde quando é são foi ser ter tem há mais menos
muito pouco me te lhe isso isto esse essa este esta ao aos à às pelo pela pelos pelas meu minha seu sua
devo fazer faço preciso pode posso eu quem ontem hoje amanhã agora já ainda também vai vou foi""".split()
STOPWORDS_PT = sorted({F.norm(w) for w in STOPWORDS_PT})
_CODIGO = re.compile(r"\b(?:(?:CH|AT|DOC)-\d{4}-\d{4,6}|\d{3})\b", re.I)


def _cabecalho(texto: str) -> tuple[dict, str]:
    """Lê o bloco '---' do início do .md (metadados simples chave: valor)."""
    meta = {}
    if texto.startswith("---"):
        _, bloco, texto = texto.split("---", 2)
        for linha in bloco.strip().splitlines():
            chave, _, valor = linha.partition(":")
            meta[chave.strip()] = valor.strip()
    return meta, texto


def trechos_de_texto(texto: str, nome: str, titulo: str, setor: str, nivel_acesso: str) -> list[dict]:
    """Quebra um texto em trechos: cada parágrafo ou item de lista vira um trecho, com o título da seção.
    Usado para os .md da pasta conhecimento/ e para os documentos enviados pelos PCs da rede."""
    trechos, secao = [], ""
    for bloco in re.split(r"\n\s*\n|\n(?=\s*[-*] )|\n(?=#)", texto):
        bloco = bloco.strip()
        if bloco.startswith("#"):
            cabeca, _, resto = bloco.partition("\n")
            secao = cabeca.strip("# ").strip()
            bloco = resto.strip()
        bloco = re.sub(r"[ \t]+", " ", bloco.strip(" \n-*"))
        while len(bloco) > 25:                       # parágrafos gigantes (PDF) viram pedaços de ~900 caracteres
            corte = bloco[:900].rfind(". ") + 1 if len(bloco) > 900 else len(bloco)
            corte = corte if corte > 200 else min(len(bloco), 900)
            pedaco, bloco = bloco[:corte].strip(), bloco[corte:].strip()
            trechos.append({
                "texto": f"{secao}: {pedaco}" if secao else pedaco,
                "fonte": f"{nome} ({secao})" if secao else nome,
                "titulo": titulo, "setor": setor, "nivel_acesso": nivel_acesso,
            })
    return trechos


def trechos_dos_arquivos() -> list[dict]:
    trechos = []
    for arquivo in sorted((BASE / "conhecimento").glob("*.md")):
        meta, corpo = _cabecalho(arquivo.read_text(encoding="utf-8"))
        if not F.setor_ativo(meta.get("setor", F.SETOR_GERAL)):        # setor ainda não ativado na central
            continue
        trechos += trechos_de_texto(corpo, arquivo.name, meta.get("titulo", arquivo.stem),
                                    meta.get("setor", F.SETOR_GERAL), meta.get("nivel_acesso", "interno_geral"))
    return trechos


def trechos_dos_chamados(chamados: pd.DataFrame) -> list[dict]:
    return [{
        "texto": (f"Chamado {r.id_registro} ({r.data}, setor {r.setor}, categoria {r.categoria}): {r.assunto}. "
                  f"Problema: {r.problema}. Causa: {r.causa}. Solução: {r.solucao}. "
                  f"Tempo até a solução: {r.tempo_resolucao_min} min."),
        "fonte": f"Chamado {r.id_registro} - Setor {r.setor}",
        "titulo": "Histórico de chamados resolvidos",
        "setor": r.setor,
        "nivel_acesso": "interno_geral",
    } for r in chamados.itertuples()]


def pode_ver(trecho: dict, setor_usuario: str | None) -> bool:
    if trecho.get("nivel_acesso", "interno_geral") != "restrito_setor":
        return True
    return bool(setor_usuario) and F.norm(trecho.get("setor")) == F.norm(setor_usuario)


class Recuperador:
    def __init__(self, extras: list[dict] | None = None):
        self._trava = threading.Lock()
        self.arquivos = trechos_dos_arquivos()
        self.reconstruir(extras or [])

    def reconstruir(self, extras: list[dict]):
        """Refaz o índice (rápido: poucos milhares de trechos). Chamado ao iniciar e quando um líder
        valida algo. Os chamados (CSV + validados da rede) e os fatos calculados são relidos aqui."""
        trechos = self.arquivos + trechos_dos_chamados(F.CHAMADOS) + F.fatos_dos_chamados() + extras
        textos = [t["texto"] for t in trechos]
        palavras = TfidfVectorizer(strip_accents="unicode", lowercase=True,
                                   stop_words=STOPWORDS_PT, ngram_range=(1, 2), sublinear_tf=True)
        caracteres = TfidfVectorizer(strip_accents="unicode", lowercase=True,
                                     analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        m1, m2 = palavras.fit_transform(textos), caracteres.fit_transform(textos)
        with self._trava:
            self.trechos, self.palavras, self.caracteres, self.m1, self.m2 = trechos, palavras, caracteres, m1, m2

    def buscar(self, pergunta: str, setor: str | None = None, k: int = 5, limiar: float = 0.10) -> list[dict]:
        """Até k trechos permitidos para o setor, do mais para o menos parecido."""
        if not pergunta.strip():
            return []
        with self._trava:
            trechos, palavras, caracteres, m1, m2 = self.trechos, self.palavras, self.caracteres, self.m1, self.m2
        nota_palavras = cosine_similarity(palavras.transform([pergunta]), m1)[0]
        notas = 0.65 * nota_palavras + 0.35 * cosine_similarity(caracteres.transform([pergunta]), m2)[0]
        # a semelhança de caracteres sozinha gera falsos positivos ("jogo" ~ "projeto"):
        # exige pelo menos uma PALAVRA em comum (ou um código exato, abaixo)
        notas[nota_palavras < 0.02] = 0.0
        codigos = {F.norm(c) for c in _CODIGO.findall(pergunta)}
        if codigos:
            for i, t in enumerate(trechos):
                alvo = F.norm(t["texto"] + " " + t["fonte"])
                if any(re.search(rf"\b{re.escape(c)}\b", alvo) for c in codigos):
                    notas[i] += 0.25
        saida = []
        for i in notas.argsort()[::-1]:
            if notas[i] < limiar or len(saida) >= k:
                break
            if pode_ver(trechos[i], setor):
                saida.append({**trechos[i], "similaridade": round(float(notas[i]), 3)})
        return saida


RECUPERADOR = Recuperador()
