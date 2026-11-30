"""
Camada da LLM: o agente fala com UMA função, gerar(), e aqui fica a integração com a API do Gemini.

Configuração (variáveis de ambiente):
    GEMINI_API_KEY   chave gratuita do Google AI Studio (https://aistudio.google.com -> Get API key)  [obrigatória]
    GEMINI_MODEL     modelo usado nas duas etapas        padrão: gemini-3.5-flash-lite (o mesmo do kit)

A LLM só faz duas coisas no nosso agente:
  1. INTERPRETAR: devolve um JSON no formato que NÓS definimos (response_json_schema: a API
     garante que a resposta segue o esquema);
  2. GERAR: escreve a resposta a partir do CONTEXTO que o nosso código montou.
O "function calling" automático do SDK fica DESLIGADO: quem decide as etapas é o agente.py.

Plano gratuito: há limite de requisições por minuto e por dia (veja "Rate limits" no AI Studio).
Erros 429 (cota) e 503 (serviço ocupado) são tentados de novo automaticamente, e qualquer erro da
API vira LLMIndisponivel, para o app.py mostrar uma mensagem amigável.
"""
import os

MODELO = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
TIMEOUT_S = 30


class LLMIndisponivel(Exception):
    def __init__(self, mensagem: str, codigo: int | None = None):
        super().__init__(mensagem)
        self.codigo = codigo


def chave_configurada() -> bool:
    valor = os.environ.get("GEMINI_API_KEY", "").strip()
    return bool(valor) and not valor.startswith("cole-aqui")


def nome_modelo() -> str:
    return f"gemini: {MODELO}"


_cliente = None


def _cliente_gemini():
    global _cliente
    if _cliente is None:
        from google import genai
        from google.genai import types
        _cliente = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(
                timeout=TIMEOUT_S * 1000,                                   # milissegundos
                retry_options=types.HttpRetryOptions(attempts=3, initial_delay=2, max_delay=8,
                                                     http_status_codes=[429, 500, 503])))
    return _cliente


def conteudos_gemini(conversa: list[dict]):
    """[{"papel": "user"|"model", "texto"}] -> lista de types.Content do SDK do Gemini."""
    from google.genai import types
    return [types.Content(role="model" if m["papel"] == "model" else "user", parts=[types.Part(text=m["texto"])])
            for m in conversa]


def gerar(sistema: str, conversa: list[dict], esquema: dict | None = None) -> str:
    """conversa = [{"papel": "user"|"model", "texto": "..."}]  ->  texto (ou JSON, se houver esquema)."""
    from google.genai import errors, types
    config = types.GenerateContentConfig(
        system_instruction=sistema,
        temperature=0.2,                                  # respostas mais estáveis e fiéis ao contexto
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    if esquema:
        config.response_mime_type = "application/json"
        config.response_json_schema = esquema
    try:
        resposta = _cliente_gemini().models.generate_content(model=MODELO, contents=conteudos_gemini(conversa),
                                                             config=config)
    except errors.APIError as e:
        raise LLMIndisponivel(f"Gemini: {e}", getattr(e, "code", None)) from e
    except Exception as e:                                 # timeout / rede
        if any(k in type(e).__name__ for k in ("Timeout", "Connect", "Network", "Proxy")):
            raise LLMIndisponivel(f"Gemini: falha de rede ({type(e).__name__})") from e
        raise
    return resposta.text or ""
