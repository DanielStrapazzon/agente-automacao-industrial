"""
Camada da LLM: o agente fala com UMA função, gerar(), e aqui fica a integração com a API do Claude.

Configuração (variáveis de ambiente):
    ANTHROPIC_API_KEY           chave da API (https://platform.claude.com -> API Keys)   [obrigatória]
    CLAUDE_MODEL_INTERPRETAR    modelo da etapa 1 (JSON)      padrão: claude-haiku-5-5  (rápido e barato)
    CLAUDE_MODEL_RESPONDER      modelo da etapa 4 (resposta)  padrão: claude-sonnet-5-5 (melhor redação)
    LLM_PROVIDER                "claude" (padrão) ou "gemini" (alternativa do kit; precisa de GEMINI_API_KEY)

A LLM só faz duas coisas no nosso agente:
  1. INTERPRETAR: devolve um JSON no formato que NÓS definimos. Usamos a saída estruturada nativa
     (output_config.format = json_schema): a API garante que a resposta segue o esquema.
  2. GERAR: escreve a resposta a partir do CONTEXTO que o nosso código montou.
Nada de "function calling" automático: quem decide as etapas é o agente.py.

Qualquer erro de API vira LLMIndisponivel, para o app.py tratar tudo do mesmo jeito.
"""
import copy
import json
import os

PROVEDOR = os.environ.get("LLM_PROVIDER", "claude").strip().lower()
MODELO_INTERPRETAR = os.environ.get("CLAUDE_MODEL_INTERPRETAR", "claude-haiku-5-5")
MODELO_RESPONDER = os.environ.get("CLAUDE_MODEL_RESPONDER", "claude-sonnet-5-5")
MODELO_GEMINI = "gemini-3.5-flash-lite"
TIMEOUT_S = 30
MAX_TOKENS_RESPOSTA = 1500


class LLMIndisponivel(Exception):
    def __init__(self, mensagem: str, codigo: int | None = None):
        super().__init__(mensagem)
        self.codigo = codigo


def _nome_chave() -> str:
    return "GEMINI_API_KEY" if PROVEDOR == "gemini" else "ANTHROPIC_API_KEY"


def chave_configurada() -> bool:
    valor = os.environ.get(_nome_chave(), "").strip()
    return bool(valor) and not valor.startswith("cole-aqui")


def nome_modelo() -> str:
    if PROVEDOR == "gemini":
        return f"gemini:{MODELO_GEMINI}"
    return f"claude: {MODELO_INTERPRETAR} (interpretar) + {MODELO_RESPONDER} (responder)"


# ---------------------------------------------------------------- Claude (padrão)
_cliente = None


def _cliente_claude():
    global _cliente
    if _cliente is None:
        import anthropic
        _cliente = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=TIMEOUT_S, max_retries=2)
    return _cliente


def mensagens_claude(conversa: list[dict]) -> list[dict]:
    """A API do Claude exige papéis alternados (user/assistant), começando por user."""
    msgs = []
    for m in conversa:
        papel = "assistant" if m["papel"] == "model" else "user"
        if msgs and msgs[-1]["role"] == papel:
            msgs[-1]["content"] += "\n\n" + m["texto"]
        else:
            msgs.append({"role": papel, "content": m["texto"]})
    if msgs and msgs[0]["role"] == "assistant":
        msgs.insert(0, {"role": "user", "content": "(início da conversa)"})
    return msgs


def esquema_estrito(esquema: dict) -> dict:
    """A saída estruturada do Claude exige additionalProperties=false em TODO objeto do esquema."""
    esquema = copy.deepcopy(esquema)

    def _ajustar(no):
        if isinstance(no, dict):
            if no.get("type") == "object":
                no["additionalProperties"] = False
            for v in no.values():
                _ajustar(v)
        elif isinstance(no, list):
            for v in no:
                _ajustar(v)
    _ajustar(esquema)
    return esquema


def _claude(sistema: str, conversa: list[dict], esquema: dict | None) -> str:
    import anthropic
    args = {
        "model": MODELO_INTERPRETAR if esquema else MODELO_RESPONDER,
        "max_tokens": 800 if esquema else MAX_TOKENS_RESPOSTA,
        "system": sistema,
        "messages": mensagens_claude(conversa),
    }
    if esquema:
        args["output_config"] = {"format": {"type": "json_schema", "schema": esquema_estrito(esquema)}}
    try:
        resposta = _cliente_claude().messages.create(**args)
    except anthropic.APIStatusError as e:
        raise LLMIndisponivel(f"Claude: {e}", e.status_code) from e
    except anthropic.APIConnectionError as e:          # inclui timeout
        raise LLMIndisponivel(f"Claude: falha de rede ({e})") from e
    return "".join(b.text for b in resposta.content if b.type == "text")


# ---------------------------------------------------------------- Gemini (alternativa do kit)
_cliente_g = None


def _gemini(sistema: str, conversa: list[dict], esquema: dict | None) -> str:
    global _cliente_g
    from google import genai
    from google.genai import errors, types
    if _cliente_g is None:
        _cliente_g = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                                  http_options=types.HttpOptions(timeout=TIMEOUT_S * 1000))
    conteudos = [types.Content(role="model" if m["papel"] == "model" else "user", parts=[types.Part(text=m["texto"])])
                 for m in conversa]
    config = types.GenerateContentConfig(
        system_instruction=sistema,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    if esquema:
        config.response_mime_type = "application/json"
        config.response_json_schema = esquema
    try:
        return _cliente_g.models.generate_content(model=MODELO_GEMINI, contents=conteudos, config=config).text or ""
    except errors.APIError as e:
        raise LLMIndisponivel(f"Gemini: {e}", getattr(e, "code", None)) from e


def gerar(sistema: str, conversa: list[dict], esquema: dict | None = None) -> str:
    """conversa = [{"papel": "user"|"model", "texto": "..."}]  ->  texto (ou JSON, se houver esquema)."""
    if PROVEDOR == "gemini":
        return _gemini(sistema, conversa, esquema)
    return _claude(sistema, conversa, esquema)
