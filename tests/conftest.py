"""Configuração dos testes: banco temporário e LLM FALSA (nenhuma chamada à API do Gemini)."""
import json
import os
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ["HISTORICO_DB"] = str(Path(tempfile.mkdtemp()) / "teste.db")
os.environ.setdefault("GEMINI_API_KEY", "chave-de-teste")
os.environ["SUPERVISOR_TOKEN"] = "token-teste"
os.environ["TOKENS_LIDERES"] = "Programação=lider-prog;Projetos=lider-proj"

import pytest  # noqa: E402

import llm  # noqa: E402


class LLMFalsa:
    """Imita o Gemini: na etapa 1 devolve o JSON configurado; na etapa 4 devolve um texto configurado."""

    def __init__(self):
        self.interpretacao = {"intencao": "duvida", "consulta": {"coluna": "", "agrupar_por": "", "filtro_setor": ""},
                              "busca": ""}
        self.respostas = ["Resposta de teste. Fontes: teste"]
        self.chamadas = []

    def __call__(self, sistema, conversa, esquema=None):
        self.chamadas.append({"esquema": esquema is not None, "ultima": conversa[-1]["texto"]})
        if esquema:
            dados = dict(self.interpretacao)
            dados["busca"] = dados["busca"] or conversa[-1]["texto"]
            return json.dumps(dados)
        return self.respostas.pop(0) if len(self.respostas) > 1 else self.respostas[0]


@pytest.fixture
def falsa(monkeypatch):
    f = LLMFalsa()
    monkeypatch.setattr(llm, "gerar", f)
    return f
