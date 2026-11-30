"""Integração com a API do Claude (sem rede): formato das mensagens e do esquema."""
import agente
import llm


def test_mensagens_alternadas_comecando_por_user():
    msgs = llm.mensagens_claude([{"papel": "model", "texto": "oi"}, {"papel": "user", "texto": "a"},
                                 {"papel": "user", "texto": "b"}])
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"] and msgs[-1]["content"] == "a\n\nb"


def test_esquema_estrito_para_saida_estruturada():
    esquema = llm.esquema_estrito(agente.esquema_interpretacao())
    assert esquema["additionalProperties"] is False
    assert esquema["properties"]["consulta"]["additionalProperties"] is False


def test_erro_da_api_vira_llm_indisponivel(monkeypatch):
    import anthropic

    class Falha:
        class messages:  # noqa: N801
            @staticmethod
            def create(**_):
                erro = anthropic.RateLimitError.__new__(anthropic.RateLimitError)
                Exception.__init__(erro, "limite de requisições")
                erro.status_code = 429
                raise erro
    monkeypatch.setattr(llm, "_cliente_claude", lambda: Falha)
    try:
        llm._claude("s", [{"papel": "user", "texto": "x"}], None)
        assert False, "deveria falhar"
    except llm.LLMIndisponivel as e:
        assert e.codigo == 429
