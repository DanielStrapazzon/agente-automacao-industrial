"""
Servidor: página de chat + API do agente + histórico central e curadoria.

Rotas:
  GET  /                      página de chat (static/index.html)
  GET  /saude                 rota leve para "acordar" o app no Render
  POST /api/chat              {mensagem, historico, setor, usuario} -> resposta, etapas, fontes, id_registro
  POST /api/feedback          {id_registro, util: true|false}       -> voto "útil" / "não útil"
  POST /api/chamados          {setor, categoria, assunto, problema, causa, solucao, tempo_resolucao_min, usuario}
                              -> registra um problema resolvido (PENDENTE até um líder validar)
  POST /api/documentos        multipart: arquivo (.pdf/.docx/.txt/.md/.xlsx/.pptx), titulo, descricao, setor,
                              nivel_acesso, download (1 = guardar o original para baixar), usuario
                              -> envia um procedimento ou MODELO de arquivo (PENDENTE até validar)
  GET  /api/arquivos/<id>     ?setor=...  -> baixa o original de um modelo VALIDADO
  POST /api/arquivos/<id>     {token}     -> líder/administrador baixa um modelo PENDENTE para revisar
  POST /api/pendentes         {token}                               -> fila de curadoria do supervisor
  POST /api/validar           {tipo, id_registro, supervisor, token, resposta_corrigida?} -> vira fonte do RAG
                              (tipo: atendimento | chamado | documento)
  POST /api/revogar           {tipo, id_registro, token}            -> desfaz uma validação
  GET  /api/historico         ?setor=...&validadas=1                -> últimos atendimentos
  POST /api/github/status     {token}  -> situação da importação de issues (líder ou administrador)
  POST /api/github/sincronizar {token} -> importa as issues novas agora (só administrador)

Vários PCs na rede: rode UM servidor e abra http://IP-DO-SERVIDOR:5000 nos outros PCs (veja o README).

As chaves ficam SÓ no servidor (variáveis de ambiente):
  GEMINI_API_KEY     = chave gratuita do Google AI Studio
  TOKENS_LIDERES     = senha de cada líder, só para o próprio setor:  Programação=senha1;Projetos=senha2
  SUPERVISOR_TOKEN   = senha de ADMINISTRADOR da central (valida e vê métricas de todos os setores)

Local:     python app.py  -> http://localhost:5000
Render:    gunicorn app:app --workers 1 --threads 4 --timeout 120
"""
import hmac
import logging
import os
import time
from collections import defaultdict, deque

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file, send_from_directory

load_dotenv()
import llm  # noqa: E402

if not llm.chave_configurada():
    raise RuntimeError("Defina a variável de ambiente GEMINI_API_KEY com a sua chave do Google AI Studio "
                       "(arquivo .env ou painel da hospedagem).")

import agente  # noqa: E402
import documentos as D  # noqa: E402
import github_issues as G  # noqa: E402
import ferramentas as F  # noqa: E402
import historico as H  # noqa: E402

logging.basicConfig(level=logging.INFO)
MAX_CARACTERES = 1000
LIMITE_POR_IP = (40, 600)                        # 40 mensagens a cada 10 min por IP
LIMITE_GLOBAL = (150, 86400)                     # 150 mensagens/dia no app todo (protege a cota da API)
LIMITE_VALIDACAO = (10, 600)                     # tentativas de validação por IP (protege o token)
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "").strip().strip('"').strip("'").strip()


def _ler_tokens_lideres(texto: str) -> dict[str, str]:
    """'Programação=senha1;Projetos=senha2' -> {"senha1": "Programação", "senha2": "Projetos"}."""
    tokens = {}
    for par in texto.strip().strip('"').strip("'").split(";"):
        if not par.strip():
            continue
        nome, _, senha = par.partition("=")
        setor, senha = F.setor_valido(nome), senha.strip()
        if not senha:
            logging.warning("TOKENS_LIDERES: o setor %r está sem senha (formato: Setor=senha;Setor=senha)", nome.strip())
        elif not setor:
            logging.warning("TOKENS_LIDERES: setor %r não reconhecido. Use exatamente um destes: %s. "
                            "Se o nome tem acento, salve o .env com a codificação UTF-8.", nome.strip(), F.SETORES)
        else:
            tokens[senha] = setor
    return tokens


def resumo_curadoria() -> str:
    """Mostra ao iniciar quais senhas foram reconhecidas (sem revelar as senhas)."""
    admin = "configurada" if SUPERVISOR_TOKEN else "NÃO configurada"
    lideres = ", ".join(sorted(set(TOKENS_LIDERES.values()))) or "nenhum"
    return f"Senha de administrador: {admin} | Líderes reconhecidos: {lideres}"


TOKENS_LIDERES = _ler_tokens_lideres(os.environ.get("TOKENS_LIDERES", ""))

app = Flask(__name__, static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = D.TAMANHO_MAXIMO + 512 * 1024     # uploads de manuais até 10 MB
_acessos: dict[str, deque] = defaultdict(deque)


def _excedeu(chave: str, limite: tuple[int, int]) -> bool:
    maximo, janela = limite
    agora, fila = time.time(), _acessos[chave]
    while fila and agora - fila[0] > janela:
        fila.popleft()
    if len(fila) >= maximo:
        return True
    fila.append(agora)
    return False


def _ip() -> str:
    xff = request.headers.get("X-Forwarded-For", "")
    return xff.split(",")[-1].strip() if xff else (request.remote_addr or "?")


def _json() -> dict:
    dados = request.get_json(silent=True)
    return dados if isinstance(dados, dict) else {}


def _perfil(token) -> tuple[str, str | None] | None:
    """Quem é o dono do token: ("admin", None), ("lider", setor) ou None (token inválido)."""
    token = str(token or "").strip()
    if not token:
        return None
    if SUPERVISOR_TOKEN and hmac.compare_digest(token, SUPERVISOR_TOKEN):
        return ("admin", None)
    for senha, setor in TOKENS_LIDERES.items():
        if hmac.compare_digest(token, senha):
            return ("lider", setor)
    return None


def _curadoria_ativa() -> bool:
    return bool(SUPERVISOR_TOKEN or TOKENS_LIDERES)


def _pode_mexer(perfil, tipo: str, id_registro: str) -> bool:
    if perfil[0] == "admin":
        return True
    return H.setor_do_item(tipo, id_registro) == perfil[1]


@app.get("/")
def pagina():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/saude")
def saude():
    return jsonify(ok=True, llm=llm.nome_modelo(), nome=F.CONFIG.get("nome_da_central", "Central de Conhecimento"),
                   setores=F.SETORES, exemplos=F.EXEMPLOS, curadoria=bool(SUPERVISOR_TOKEN or TOKENS_LIDERES))


@app.post("/api/chat")
def chat():
    if _excedeu("__global__", LIMITE_GLOBAL):
        return jsonify(erro="O app atingiu o limite diário de mensagens. Tente amanhã."), 429
    if _excedeu(_ip(), LIMITE_POR_IP):
        return jsonify(erro="Muitas mensagens em pouco tempo. Aguarde alguns minutos."), 429
    dados = _json()
    mensagem = str(dados.get("mensagem", "")).strip()[:MAX_CARACTERES]
    if not mensagem:
        return jsonify(erro="Mensagem vazia."), 400
    setor = str(dados.get("setor", ""))[:40]
    usuario = str(dados.get("usuario", "")).strip()[:80] or "web"

    try:
        r = agente.responder(mensagem, dados.get("historico"), setor=setor, usuario_origem=usuario)
    except llm.LLMIndisponivel as e:
        app.logger.warning("Erro da LLM: %s", e)
        if e.codigo == 429:
            return jsonify(erro="Limite gratuito do Gemini atingido. Tente de novo em instantes."), 503
        return jsonify(erro=f"O assistente está indisponível no momento (Gemini {e.codigo or 'sem resposta'})."), 503
    except Exception as e:
        app.logger.exception("Falha inesperada no agente")
        if any(k in type(e).__name__ for k in ("Timeout", "Connect", "Proxy", "Network")):
            return jsonify(erro="Falha de rede ao falar com o Gemini. Tente de novo em instantes."), 503
        return jsonify(erro="Erro interno no agente. Veja o log do servidor."), 500

    app.logger.info("setor=%s usuario=%s pergunta=%r etapas=%s", setor, usuario, mensagem[:80], r["etapas"])
    return jsonify(r)


@app.post("/api/feedback")
def feedback():
    dados = _json()
    if _excedeu(f"fb:{_ip()}", LIMITE_POR_IP):
        return jsonify(erro="Muitas avaliações em pouco tempo."), 429
    ok = H.votar(str(dados.get("id_registro", "")), bool(dados.get("util")))
    return (jsonify(ok=True), 200) if ok else (jsonify(erro="Registro não encontrado."), 404)


def _campo(dados: dict, nome: str, maximo: int, obrigatorio: bool = True) -> str:
    valor = str(dados.get(nome, "") or "").strip()[:maximo]
    if obrigatorio and not valor:
        raise ValueError(f"Preencha o campo '{nome}'.")
    return valor


def _setor(valor) -> str:
    setor = F.setor_valido(valor)
    if not setor:
        raise ValueError(f"Setor inválido. Opções: {', '.join(F.SETORES)}.")
    return setor


@app.post("/api/chamados")
def novo_chamado():
    if _excedeu(f"oc:{_ip()}", LIMITE_POR_IP):
        return jsonify(erro="Muitos envios em pouco tempo."), 429
    dados = _json()
    try:
        setor = _setor(_campo(dados, "setor", 40))
        try:
            minutos = max(0, int(float(str(dados.get("tempo_resolucao_min") or 0).replace(",", "."))))
        except ValueError:
            raise ValueError("O tempo até resolver precisa ser um número de minutos.")
        id_registro = H.registrar_chamado(
            setor, _campo(dados, "categoria", 60), _campo(dados, "assunto", 160), _campo(dados, "problema", 1000),
            _campo(dados, "causa", 1000), _campo(dados, "solucao", 1500), minutos,
            _campo(dados, "usuario", 80, obrigatorio=False) or "web")
    except ValueError as e:
        return jsonify(erro=str(e)), 400
    app.logger.info("chamado registrado %s (setor %s)", id_registro, setor)
    return jsonify(ok=True, id_registro=id_registro, status="pendente de validação do líder do setor")


@app.post("/api/documentos")
def novo_documento():
    if _excedeu(f"doc:{_ip()}", (10, 600)):
        return jsonify(erro="Muitos envios em pouco tempo."), 429
    arquivo = request.files.get("arquivo")
    if not arquivo or not arquivo.filename:
        return jsonify(erro="Escolha um arquivo PDF, TXT ou MD."), 400
    try:
        conteudo = arquivo.read()
        descricao = _campo(request.form, "descricao", 1000, obrigatorio=False)
        texto = D.extrair_texto(arquivo.filename, conteudo, descricao)
        setor = _setor(_campo(request.form, "setor", 40))
        guardar = str(request.form.get("download", "")).lower() in ("1", "true", "on", "sim")
        nivel = request.form.get("nivel_acesso", "interno_geral")
        nivel = nivel if nivel in ("interno_geral", "restrito_setor") else "interno_geral"
        nome = arquivo.filename.replace("\\", "/").rsplit("/", 1)[-1][:120]
        titulo = _campo(request.form, "titulo", 200, obrigatorio=False) or nome
        id_registro = H.registrar_documento(titulo, nome, setor, nivel, texto,
                                            _campo(request.form, "usuario", 80, obrigatorio=False) or "web",
                                            descricao=descricao, original=conteudo if guardar else None)
    except (D.DocumentoInvalido, ValueError) as e:
        return jsonify(erro=str(e)), 400
    app.logger.info("documento recebido %s (%s, %d caracteres)", id_registro, nome, len(texto))
    return jsonify(ok=True, id_registro=id_registro, caracteres=len(texto), download=guardar,
                   status="pendente de validação do líder do setor")


def _enviar_original(doc: dict):
    caminho = H.caminho_original(doc)
    if not caminho:
        return jsonify(erro="Este documento não tem arquivo original para baixar."), 404
    ext = caminho.suffix.lower()
    return send_file(caminho, as_attachment=True, download_name=doc["nome_arquivo"],
                     mimetype=D.TIPOS_MIME.get(ext, "application/octet-stream"))


@app.get("/api/arquivos/<id_registro>")
def baixar_modelo(id_registro):
    """Download de um modelo já VALIDADO. Restrito ao setor? Só para quem está naquele setor."""
    doc = H.documento(id_registro)
    if not doc or not doc["validado_por_supervisor"]:
        return jsonify(erro="Modelo não encontrado ou ainda não validado."), 404
    if doc["nivel_acesso"] == "restrito_setor" and doc["setor"] != F.setor_valido(request.args.get("setor")):
        return jsonify(erro="Este modelo é restrito a outro setor."), 403
    return _enviar_original(doc)


@app.post("/api/arquivos/<id_registro>")
def revisar_modelo(id_registro):
    """Líder (do setor do documento) ou administrador baixa um modelo PENDENTE para revisar antes de validar."""
    if _excedeu(f"val:{_ip()}", LIMITE_VALIDACAO):
        return jsonify(erro="Muitas tentativas. Aguarde alguns minutos."), 429
    perfil = _perfil(_json().get("token"))
    if not perfil:
        return jsonify(erro="Token de validação inválido."), 403
    doc = H.documento(id_registro)
    if not doc:
        return jsonify(erro="Documento não encontrado."), 404
    if not _pode_mexer(perfil, "documento", id_registro):
        return jsonify(erro="Este documento é de outro setor."), 403
    return _enviar_original(doc)


@app.post("/api/pendentes")
def pendentes():
    if not _curadoria_ativa():
        return jsonify(erro="Curadoria desativada: defina TOKENS_LIDERES ou SUPERVISOR_TOKEN no servidor."), 403
    if _excedeu(f"val:{_ip()}", LIMITE_VALIDACAO):
        return jsonify(erro="Muitas tentativas. Aguarde alguns minutos."), 429
    perfil = _perfil(_json().get("token"))
    if not perfil:
        return jsonify(erro="Token de validação inválido."), 403
    return jsonify(itens=H.pendentes(setor=perfil[1]), perfil=perfil[0], setor=perfil[1] or "todos")


@app.post("/api/validar")
def validar():
    if not _curadoria_ativa():
        return jsonify(erro="Curadoria desativada: defina TOKENS_LIDERES ou SUPERVISOR_TOKEN no servidor."), 403
    if _excedeu(f"val:{_ip()}", LIMITE_VALIDACAO):
        return jsonify(erro="Muitas tentativas. Aguarde alguns minutos."), 429
    dados = _json()
    perfil = _perfil(dados.get("token"))
    if not perfil:
        return jsonify(erro="Token de validação inválido."), 403
    supervisor = str(dados.get("supervisor", "")).strip()[:80]
    if not supervisor:
        return jsonify(erro="Informe o nome de quem está validando."), 400
    tipo = str(dados.get("tipo") or "atendimento")
    id_registro = str(dados.get("id_registro", ""))
    if H.setor_do_item(tipo, id_registro) and not _pode_mexer(perfil, tipo, id_registro):
        return jsonify(erro="Este item é de outro setor: só o líder daquele setor pode validar."), 403
    if not H.validar_item(tipo, id_registro, supervisor, dados.get("resposta_corrigida")):
        return jsonify(erro="Registro não encontrado."), 404
    agente.atualizar_base_validada()                 # vira fonte do RAG na hora, para todos os PCs
    app.logger.info("validado %s %s por %s", tipo, id_registro, supervisor)
    return jsonify(ok=True, tipo=tipo, id_registro=id_registro, validado_por=supervisor)


@app.post("/api/revogar")
def revogar():
    dados = _json()
    perfil = _perfil(dados.get("token"))
    if not perfil:
        return jsonify(erro="Token de validação inválido."), 403
    tipo, id_registro = str(dados.get("tipo") or "atendimento"), str(dados.get("id_registro", ""))
    if H.setor_do_item(tipo, id_registro) and not _pode_mexer(perfil, tipo, id_registro):
        return jsonify(erro="Este item é de outro setor: só o líder daquele setor pode revogar."), 403
    if not H.revogar_item(tipo, id_registro):
        return jsonify(erro="Registro não encontrado."), 404
    agente.atualizar_base_validada()
    return jsonify(ok=True)


@app.post("/api/metricas")
def metricas():
    """Painel do piloto. Líder vê o próprio setor; administrador vê todos (ou filtra por setor)."""
    if _excedeu(f"val:{_ip()}", LIMITE_VALIDACAO):
        return jsonify(erro="Muitas tentativas. Aguarde alguns minutos."), 429
    dados = _json()
    perfil = _perfil(dados.get("token"))
    if not perfil:
        return jsonify(erro="Token de validação inválido."), 403
    try:
        dias = min(365, max(1, int(dados.get("dias") or 30)))
    except (TypeError, ValueError):
        dias = 30
    setor = perfil[1] or F.setor_valido(dados.get("setor"))
    return jsonify(H.metricas(dias=dias, setor=setor))


@app.post("/api/github/status")
def github_status():
    if _excedeu(f"val:{_ip()}", LIMITE_VALIDACAO):
        return jsonify(erro="Muitas tentativas. Aguarde alguns minutos."), 429
    if not _perfil(_json().get("token")):
        return jsonify(erro="Token de validação inválido."), 403
    configurados = {r["repo"]: r for r in G.repositorios()}
    situacao = {s["repo"]: s for s in H.github_status()}
    return jsonify(intervalo_horas=G.INTERVALO_HORAS, token_configurado=bool(os.environ.get("GITHUB_TOKEN", "").strip()),
                   repositorios=[{"repo": r, "setor": c["setor"], **situacao.get(r, {})} for r, c in configurados.items()])


@app.post("/api/github/sincronizar")
def github_sincronizar():
    perfil = _perfil(_json().get("token"))
    if not perfil or perfil[0] != "admin":
        return jsonify(erro="Só o administrador pode sincronizar agora."), 403
    if not G.repositorios():
        return jsonify(erro="Nenhum repositório configurado em config/central.json (seção github)."), 400
    resultados = G.sincronizar(agente.atualizar_base_validada)
    return jsonify(resultados=resultados)


@app.get("/api/historico")
def listar_historico():
    setor = request.args.get("setor") or None
    registros = H.listar(setor=setor, apenas_validadas=request.args.get("validadas") == "1", limite=30)
    campos = ("id_registro", "setor", "data_criacao", "usuario_origem", "pergunta_usuario", "resposta_agente",
              "fontes_citadas", "validado_por_supervisor", "validado_por", "votos_util", "votos_nao_util",
              "reaproveitamentos")
    visiveis = [{k: r[k] for k in campos} for r in registros
                if r["nivel_acesso"] != "restrito_setor" or r["setor"] == setor]
    return jsonify(registros=visiveis)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
