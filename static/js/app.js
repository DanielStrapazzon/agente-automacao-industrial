// Interface da Central de Conhecimento (sem frameworks).
// Segurança: todo texto vindo do servidor é inserido com textContent (evita injeção de HTML / XSS).

const $ = (sel) => document.querySelector(sel);
const historico = [];                                    // [{papel: "user"|"model", texto}]

// ---------------------------------------------------------------- preferências do PC (setor e identificação)
function lerPref(chave, padrao) { try { return localStorage.getItem(chave) || padrao; } catch { return padrao; } }
function salvarPref(chave, valor) { try { localStorage.setItem(chave, valor); } catch { /* navegador sem storage */ } }
$("#setor").value = lerPref("setor", "Programação");
$("#usuario").value = lerPref("usuario", "");
$("#setor").addEventListener("change", (e) => salvarPref("setor", e.target.value));
$("#usuario").addEventListener("change", (e) => salvarPref("usuario", e.target.value.trim()));
const identificacao = () => ({ setor: $("#setor").value, usuario: $("#usuario").value.trim() || "web" });

// ---------------------------------------------------------------- abas
document.querySelectorAll(".aba").forEach((botao) => botao.addEventListener("click", () => {
  document.querySelectorAll(".aba").forEach((b) => b.classList.toggle("ativa", b === botao));
  document.querySelectorAll(".painel").forEach((p) => p.classList.toggle("ativo", p.id === "painel-" + botao.dataset.aba));
}));

async function postar(url, corpo, opcoes = {}) {
  const limite = new AbortController();
  const relogio = setTimeout(() => limite.abort(), opcoes.tempo || 60000);
  try {
    const r = await fetch(url, {
      method: "POST", signal: limite.signal,
      ...(corpo instanceof FormData ? { body: corpo } : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) }),
    });
    const dados = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(dados.erro || `Erro ${r.status} no servidor`);
    return dados;
  } catch (e) {
    if (e.name === "AbortError") throw new Error("O servidor demorou demais. Se ele estava dormindo, tente de novo.");
    throw e;
  } finally { clearTimeout(relogio); }
}

function el(tag, classe, texto) {
  const n = document.createElement(tag);
  if (classe) n.className = classe;
  if (texto !== undefined) n.textContent = texto;
  return n;
}

// ---------------------------------------------------------------- chat
const caixa = $("#mensagens");
const BOAS_VINDAS = "Olá! Sou o assistente da Central de Conhecimento. Pergunte sobre procedimentos internos " +
  "(RH, Financeiro, Compras, TI, Projetos, Programação, Comercial, Marketing) ou descreva um problema: eu procuro " +
  "nos documentos da empresa e nos problemas que os colegas já resolveram.";

function mostrar(texto, classe, extra = {}) {
  const div = el("div", "msg " + classe);
  if (extra.validada) div.appendChild(el("div", "selo", "✔ Resposta validada pelo líder do setor"));
  div.appendChild(document.createTextNode(texto));
  if (extra.fontes && extra.fontes.length) {
    const f = el("div", "fontes");
    f.appendChild(el("strong", "", "Fontes consultadas:"));
    const ul = el("ul");
    extra.fontes.slice(0, 6).forEach((fonte) => ul.appendChild(el("li", "", fonte)));
    f.appendChild(ul);
    div.appendChild(f);
  }
  if (extra.etapas && extra.etapas.length) {
    const d = el("details", "etapas");
    d.appendChild(el("summary", "", "🔧 etapas do agente"));
    d.appendChild(el("div", "", extra.etapas.join(" · ")));
    div.appendChild(d);
  }
  if (extra.id_registro) {
    const acoes = el("div", "acoes");
    acoes.appendChild(el("span", "", extra.id_registro));
    if (!extra.validada) {
      const util = el("button", "", "👍 Útil"), nao = el("button", "", "👎 Não ajudou");
      const votar = async (valor) => {
        util.disabled = nao.disabled = true;
        try { await postar("/api/feedback", { id_registro: extra.id_registro, util: valor }); acoes.lastChild.textContent = "obrigado!"; }
        catch (e) { util.disabled = nao.disabled = false; alerta(e.message); }
      };
      util.onclick = () => votar(true); nao.onclick = () => votar(false);
      acoes.append(util, nao, el("span", "", ""));
    }
    div.appendChild(acoes);
  }
  caixa.appendChild(div);
  caixa.scrollTop = caixa.scrollHeight;
}
const alerta = (texto) => mostrar("⚠️ " + texto, "erro");

function novaConversa() { historico.length = 0; caixa.innerHTML = ""; mostrar(BOAS_VINDAS, "model"); }
novaConversa();
$("#nova").addEventListener("click", novaConversa);
document.querySelectorAll("#exemplos button").forEach((b) => b.addEventListener("click", () => {
  $("#entrada").value = b.textContent; $("#form-chat").requestSubmit();
}));

$("#form-chat").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const texto = $("#entrada").value.trim();
  if (!texto) return;
  mostrar(texto, "user");
  $("#entrada").value = "";
  $("#enviar").disabled = true;
  const pensando = el("div", "msg model", "Procurando nos documentos e no histórico…");
  caixa.appendChild(pensando); caixa.scrollTop = caixa.scrollHeight;
  try {
    const r = await postar("/api/chat", { mensagem: texto, historico, ...identificacao() });
    pensando.remove();
    mostrar(r.resposta, "model", r);
    historico.push({ papel: "user", texto }, { papel: "model", texto: r.resposta });
  } catch (e) { pensando.remove(); alerta(e.message); }
  finally { $("#enviar").disabled = false; $("#entrada").focus(); }
});

// ---------------------------------------------------------------- alimentar
function status(form, texto, ok) { const s = form.querySelector(".status"); s.textContent = texto; s.className = "status " + (ok ? "ok" : "falha"); }

$("#form-chamado").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = ev.target, botao = form.querySelector("button");
  const dados = Object.fromEntries(new FormData(form));
  botao.disabled = true;
  try {
    const r = await postar("/api/chamados", { ...dados, ...identificacao() });
    status(form, `Registro ${r.id_registro} criado (${r.status}).`, true);
    form.reset();
  } catch (e) { status(form, e.message, false); }
  finally { botao.disabled = false; }
});

$("#form-documento").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = ev.target, botao = form.querySelector("button");
  const dados = new FormData(form);
  dados.append("setor", identificacao().setor);
  dados.append("usuario", identificacao().usuario);
  botao.disabled = true;
  status(form, "Enviando e extraindo o texto…", true);
  try {
    const r = await postar("/api/documentos", dados, { tempo: 120000 });
    status(form, `Documento ${r.id_registro} recebido: ${r.caracteres} caracteres de texto (${r.status}).`, true);
    form.reset();
  } catch (e) { status(form, e.message, false); }
  finally { botao.disabled = false; }
});

// ---------------------------------------------------------------- curadoria (o token fica só na memória da página)
const NOMES = { atendimento: "Resposta do chat", chamado: "Problema resolvido", documento: "Documento enviado" };

async function carregarPendencias(form) {
  const lista = $("#pendencias");
  const r = await postar("/api/pendentes", { token: $("#token").value });
  lista.innerHTML = "";
  if (!r.itens.length) lista.appendChild(el("p", "dica", "Nenhuma pendência. 🎉"));
  r.itens.forEach((item) => lista.appendChild(cartaoPendencia(item)));
  if (form) status(form, `${r.itens.length} pendência(s).`, true);
}

function cartaoPendencia(item) {
  const c = el("div", "pendencia");
  const votos = item.tipo === "atendimento" ? ` · 👍 ${item.votos_util} 👎 ${item.votos_nao_util}` : "";
  c.appendChild(el("div", "meta", `${NOMES[item.tipo]} · ${item.id_registro} · ${item.setor} · ${item.usuario_origem} · ${item.data}${votos}`));
  c.appendChild(el("div", "titulo", item.titulo));
  let editor = null;
  if (item.tipo === "atendimento") { editor = el("textarea"); editor.value = item.conteudo; c.appendChild(editor); }
  else c.appendChild(el("pre", "", item.conteudo));
  const acoes = el("div", "acoes");
  const validar = el("button", "validar", item.tipo === "atendimento" ? "✔ Validar (com as correções)" : "✔ Validar");
  const msg = el("span", "", "");
  validar.onclick = async () => {
    validar.disabled = true;
    try {
      await postar("/api/validar", {
        tipo: item.tipo, id_registro: item.id_registro, supervisor: $("#supervisor").value.trim(), token: $("#token").value,
        resposta_corrigida: editor && editor.value !== item.conteudo ? editor.value : null,
      });
      c.style.opacity = .5; msg.textContent = "validado: já é fonte do assistente em todos os computadores";
    } catch (e) { validar.disabled = false; msg.textContent = e.message; }
  };
  acoes.append(validar, msg);
  c.appendChild(acoes);
  return c;
}

$("#form-supervisor").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = ev.target, botao = form.querySelector("button");
  botao.disabled = true;
  try { await carregarPendencias(form); } catch (e) { status(form, e.message, false); }
  finally { botao.disabled = false; }
});
