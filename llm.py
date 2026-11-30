"""
Camada da LLM: o agente fala com UMA função, gerar(), e aqui escolhemos o provedor.

    LLM_PROVIDER=gemini  (padrão, como o kit)  -> precisa de GEMINI_API_KEY
    LLM_PROVIDER=claude  (como o PDF)          -> precisa de ANTHROPIC_API_KEY  (modelo: CLAUDE_MODEL)

A LLM só faz duas coisas no nosso agente:
  1. INTERPRETAR: devolve um JSON num formato que NÓS definimos (esquema);
  2. GERAR: escreve a resposta a partir do CONTEXTO que o nosso código montou.
Nada de "function calling" automático: quem decide as etapas é o agente.py.

Os dois SDKs são importados só quando usados, e qualquer erro de API vira LLMIndisponivel,
para o app.py tratar Gemini e Claude do mesmo jeito.
"""
import json
import os

PROVEDOR = os.environ.get("LLM_PROVIDER", "gemini").strip().lower()
MODELO_GEMINI = "gemini-3.5-flash-lite"            # modelo fixo do kit — não trocar
MODELO_CLAUDE = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
TIMEOUT_S = 20


class LLMIndisponivel(Exception):
    def __init__(self, mensagem: str, codigo: int | None = None):
        super().__init__(mensagem)
        self.codigo = codigo


def chave_configurada() -> bool:
    nome = "ANTHROPIC_API_KEY" if PROVEDOR == "claude" else "GEMINI_API_KEY"
    valor = os.environ.get(nome, "").strip()
    return bool(valor) and not valor.startswith("cole-aqui")


def nome_modelo() -> str:
    return f"claude:{MODELO_CLAUDE}" if PROVEDOR == "claude" else f"gemini:{MODELO_GEMINI}"


# ---------------------------------------------------------------- Gemini
_gemini_client = None


def _gemini(sistema: str, conversa: list[dict], esquema: dict | None) -> str:
    global _gemini_client
    from google import genai
    from google.genai import errors, types
    if _gemini_client is None:
        _gemini_client = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"],
            http_options=types.HttpOptions(
                timeout=TIMEOUT_S * 1000,
                retry_options=types.HttpRetryOptions(attempts=2, initial_delay=2, max_delay=6,
                                                     http_status_codes=[429, 500, 503])))
    conteudos = [types.Content(role="model" if m["papel"] == "model" else "user", parts=[types.Part(text=m["texto"])])
                 for m in conversa]
    config = types.GenerateContentConfig(
        system_instruction=sistema,
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
    if esquema:
        config.response_mime_type = "application/json"
        config.response_json_schema = esquema
    try:
        resposta = _gemini_client.models.generate_content(model=MODELO_GEMINI, contents=conteudos, config=config)
    except errors.APIError as e:
        raise LLMIndisponivel(f"Gemini: {e}", getattr(e, "code", None)) from e
    return resposta.text or ""


# ---------------------------------------------------------------- Claude
_claude_client = None


def _mensagens_claude(conversa: list[dict]) -> list[dict]:
    """A API do Claude exige papéis alternados (user/assistant) começando por user."""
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


def _claude(sistema: str, conversa: list[dict], esquema: dict | None) -> str:
    global _claude_client
    import anthropic
    if _claude_client is None:
        _claude_client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=TIMEOUT_S, max_retries=2)
    args = {"model": MODELO_CLAUDE, "max_tokens": 1500, "system": sistema, "messages": _mensagens_claude(conversa)}
    if esquema:
        # saída estruturada: uma "ferramenta" com o nosso esquema, de uso OBRIGATÓRIO.
        # O Claude não executa nada: só preenche os argumentos, que são o JSON que queremos.
        args["tools"] = [{"name": "registrar_interpretacao", "description": "Registra a interpretação da mensagem.",
                          "input_schema": esquema}]
        args["tool_choice"] = {"type": "tool", "name": "registrar_interpretacao"}
    try:
        resposta = _claude_client.messages.create(**args)
    except anthropic.APIStatusError as e:
        raise LLMIndisponivel(f"Claude: {e}", e.status_code) from e
    except anthropic.APIConnectionError as e:
        raise LLMIndisponivel(f"Claude: falha de rede ({e})") from e
    for bloco in resposta.content:
        if esquema and bloco.type == "tool_use":
            return json.dumps(bloco.input, ensure_ascii=False)
    return "".join(b.text for b in resposta.content if b.type == "text")


def gerar(sistema: str, conversa: list[dict], esquema: dict | None = None) -> str:
    """conversa = [{"papel": "user"|"model", "texto": "..."}]  ->  texto (ou JSON, se houver esquema)."""
    if PROVEDOR == "claude":
        return _claude(sistema, conversa, esquema)
    return _gemini(sistema, conversa, esquema)
