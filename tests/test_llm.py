"""Integração com a API do Gemini (sem rede): formato das mensagens, configuração e erros."""
from google.genai import errors

import agente
import llm


def test_conteudos_com_papeis_do_gemini():
    c = llm.conteudos_gemini([{"papel": "user", "texto": "oi"}, {"papel": "model", "texto": "olá"}])
    assert [x.role for x in c] == ["user", "model"] and c[1].parts[0].text == "olá"


class _ClienteFalso:
    def __init__(self, erro=None):
        self.erro, self.config = erro, None
        self.models = self

    def generate_content(self, model, contents, config):
        if self.erro:
            raise self.erro
        self.config = config

        class R:
            text = '{"intencao": "duvida"}'
        return R()


def test_esquema_vai_como_saida_json(monkeypatch):
    falso = _ClienteFalso()
    monkeypatch.setattr(llm, "_cliente_gemini", lambda: falso)
    texto = llm.gerar("sistema", [{"papel": "user", "texto": "x"}], agente.esquema_interpretacao())
    assert texto.startswith("{")
    assert falso.config.response_mime_type == "application/json"
    assert falso.config.response_json_schema["properties"]["intencao"]["enum"] == agente.INTENCOES
    assert falso.config.automatic_function_calling.disable is True


def test_erro_de_cota_vira_llm_indisponivel(monkeypatch):
    erro = errors.ClientError(429, {"error": {"message": "quota", "status": "RESOURCE_EXHAUSTED"}})
    monkeypatch.setattr(llm, "_cliente_gemini", lambda: _ClienteFalso(erro))
    try:
        llm.gerar("s", [{"papel": "user", "texto": "x"}])
        assert False, "deveria falhar"
    except llm.LLMIndisponivel as e:
        assert e.codigo == 429
