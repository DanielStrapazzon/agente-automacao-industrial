// Interface da Central de Conhecimento (sem frameworks).
// Segurança: todo texto vindo do servidor é inserido com textContent (evita injeção de HTML / XSS).

const $ = (sel) => document.querySelector(sel);
const historico = [];                                    // [{papel: "user"|"model", texto}]

// ---------------------------------------------------------------- preferências do PC (setor e identificação)
function lerPref(chave, padrao) { try { return localStorage.getItem(chave) || padrao; } catch { return padrao; } }
function salvarPref(chave, valor) { try { localStorage.setItem(chave, valor); } catch { /* navegador sem storage */ } }
$("#usuario").value = lerPref("usuario", "");
$("#setor").addEventListener("change", (e) => { salvarPref("setor", e.target.value); mostrarExemplos(); });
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
let BOAS_VINDAS = "Olá! Sou o assistente da Central de Conhecimento. Pergunte sobre um procedimento interno ou " +
  "descreva um problema: eu procuro nos documentos da empresa e nos problemas que os colegas já resolveram.";

function mostrar(texto, classe, extra = {}) {
  const div = el("div", "msg " + classe);
  if (extra.validada) div.appendChild(el("div", "selo", "✔ Resposta validada pelo líder do setor"));
  div.appendChild(document.createTextNode(texto));
  if (extra.fontes && extra.fontes.length) {
    const f = el("div", "fontes");
    f.appendChild(el("strong", "", "Fontes consultadas:"));
    const ul = el("ul");
    extra.fontes.slice(0, 6).forEach((fonte) => {
      const li = el("li");
      const url = (extra.links || {})[fonte];
      if (url && /^https:\/\//.test(url)) {                    // ex.: issue no GitHub
        const a = el("a", "", fonte + " ↗");
        a.href = url; a.target = "_blank"; a.rel = "noopener noreferrer";
        li.appendChild(a);
      } else li.textContent = fonte;
      ul.appendChild(li);
    });
    f.appendChild(ul);
    div.appendChild(f);
  }
  if (extra.downloads && extra.downloads.length) {
    const caixaDl = el("div", "downloads");
    extra.downloads.forEach((m) => {
      const a = el("a", "", `📎 Baixar modelo: ${m.titulo} (${m.arquivo})`);
      a.href = `/api/arquivos/${encodeURIComponent(m.id_registro)}?setor=${encodeURIComponent($("#setor").value)}`;
      a.setAttribute("download", m.arquivo);
      caixaDl.appendChild(a);
    });
    div.appendChild(caixaDl);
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

// setores ativos e exemplos vêm do servidor (config/central.json): escalar não exige mexer na página
let EXEMPLOS = {};
function mostrarExemplos() {
  const caixaEx = $("#exemplos");
  caixaEx.innerHTML = "";
  (EXEMPLOS[$("#setor").value] || []).forEach((texto) => {
    const b = el("button", "", texto);
    b.type = "button";
    b.addEventListener("click", () => { $("#entrada").value = texto; $("#form-chat").requestSubmit(); });
    caixaEx.appendChild(b);
  });
}
fetch("/saude").then((r) => r.json()).then((info) => {
  EXEMPLOS = info.exemplos || {};
  const sel = $("#setor");
  info.setores.forEach((s) => sel.appendChild(el("option", "", s)));
  const salvo = lerPref("setor", "");
  sel.value = info.setores.includes(salvo) ? salvo : info.setores[0];
  if (info.nome) { document.title = info.nome; $("header h1").textContent = info.nome; }
  BOAS_VINDAS = `Olá! Sou o assistente da ${info.nome || "Central de Conhecimento"}. Por enquanto atendo ` +
    `${info.setores.join(" e ")}. Pergunte sobre um procedimento ou descreva um problema: eu procuro nos ` +
    "documentos da empresa e nos problemas que os colegas já resolveram.";
  if (!historico.length) novaConversa();
  mostrarExemplos();
}).catch(() => alerta("Não consegui falar com o servidor. Confira a conexão com a rede da empresa."));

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
  if (!form.download.checked) dados.delete("download");
  dados.append("setor", identificacao().setor);
  dados.append("usuario", identificacao().usuario);
  botao.disabled = true;
  status(form, "Enviando e extraindo o texto…", true);
  try {
    const r = await postar("/api/documentos", dados, { tempo: 120000 });
    status(form, `Documento ${r.id_registro} recebido: ${r.caracteres} caracteres de texto` +
      `${r.download ? ", arquivo original guardado para download" : ""} (${r.status}).`, true);
    form.reset();
  } catch (e) { status(form, e.message, false); }
  finally { botao.disabled = false; }
});

// ---------------------------------------------------------------- curadoria (o token fica só na memória da página)
const NOMES = { atendimento: "Resposta do chat", chamado: "Problema resolvido", documento: "Documento enviado" };

async function carregarPendencias(form) {
  const lista = $("#pendencias");
  $("#token").value = $("#token").value.trim();
  const r = await postar("/api/pendentes", { token: $("#token").value });
  lista.innerHTML = "";
  if (form) status(form, r.perfil === "admin" ? "Administrador: vendo todos os setores." : `Líder do setor ${r.setor}.`, true);
  if (!r.itens.length) lista.appendChild(el("p", "dica", "Nenhuma pendência. 🎉"));
  r.itens.forEach((item) => lista.appendChild(cartaoPendencia(item)));
  $("#titulo-pendencias").textContent = `Pendências de validação (${r.itens.length})`;
  return r.perfil;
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
  if (item.download) {                                     // modelo: o líder baixa o original para revisar
    const revisar = el("button", "", "📎 Baixar para revisar");
    revisar.type = "button";
    revisar.onclick = async () => {
      try {
        const r = await fetch(`/api/arquivos/${encodeURIComponent(item.id_registro)}`, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: $("#token").value }) });
        if (!r.ok) throw new Error((await r.json().catch(() => ({}))).erro || "Não consegui baixar.");
        const nome = (r.headers.get("Content-Disposition") || "").match(/filename\*?=(?:UTF-8'')?"?([^";]+)/i);
        const link = document.createElement("a");
        link.href = URL.createObjectURL(await r.blob());
        link.download = nome ? decodeURIComponent(nome[1]) : item.id_registro;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 5000);
      } catch (e) { msg.textContent = e.message; }
    };
    acoes.appendChild(revisar);
  }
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

function kpi(valor, rotulo) {
  const k = el("div", "kpi");
  k.append(el("div", "valor", String(valor)), el("div", "rotulo", rotulo));
  return k;
}

function grafico(titulo, dados, rotuloCurto = (k) => k) {
  const bloco = el("div");
  bloco.appendChild(el("h3", "", titulo));
  const chaves = Object.keys(dados);
  if (!chaves.length) { bloco.appendChild(el("p", "dica", "Sem dados ainda.")); return bloco; }
  const maximo = Math.max(...Object.values(dados));
  const barras = el("div", "barras"), eixo = el("div", "eixo");
  chaves.forEach((k) => {
    const b = el("div", "barra");
    b.style.height = `${Math.max(2, (dados[k] / maximo) * 100)}%`;
    b.title = `${k}: ${dados[k]}`;
    barras.appendChild(b);
    eixo.appendChild(el("span", "", rotuloCurto(k)));
  });
  bloco.append(barras, eixo);
  return bloco;
}

async function carregarMetricas() {
  const m = await postar("/api/metricas", { token: $("#token").value, dias: 30 });
  const caixaM = $("#metricas");
  caixaM.innerHTML = "";
  const p = el("div", "painel-metricas");
  p.appendChild(el("h2", "", `Uso do piloto — últimos ${m.periodo_dias} dias (${m.setor})`));
  const pct = (x) => `${Math.round(x * 100)}%`;
  const kpis = el("div", "kpis");
  kpis.append(
    kpi(m.perguntas, "perguntas feitas"),
    kpi(m.usuarios_distintos, "pessoas diferentes"),
    kpi(pct(m.taxa_reaproveitamento), "respondidas pelo histórico validado"),
    kpi(pct(m.taxa_sem_fonte), "sem fonte (falta documentar)"),
    kpi(`${m.votos_util} / ${m.votos_nao_util}`, "👍 útil / 👎 não ajudou"),
    kpi(m.respostas_validadas, "respostas validadas"),
    kpi(m.chamadas_llm_pico_dia, "chamadas ao Gemini no dia de pico"),
    kpi(m.erros_de_cota_ou_api, "erros de cota ou da API"));
  p.appendChild(kpis);
  // completa com zero as horas do expediente e os últimos 14 dias, para o gráfico mostrar o "formato" do uso
  const horas = {};
  for (let h = 6; h <= 22; h++) horas[`${String(h).padStart(2, "0")}h`] = 0;
  Object.entries(m.por_hora).forEach(([h, n]) => { horas[h] = n; });
  const dias = {};
  for (let i = 13; i >= 0; i--) {
    const d = new Date(Date.now() - i * 86400000);
    dias[`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`] = 0;
  }
  Object.entries(m.por_dia).forEach(([d, n]) => { if (d in dias) dias[d] = n; });
  p.appendChild(grafico("Perguntas por hora do dia (horário de pico)", Object.fromEntries(Object.entries(horas).sort())));
  p.appendChild(grafico("Perguntas por dia (últimos 14 dias)", dias, (k) => k.slice(8)));
  p.appendChild(el("h3", "", "Perguntas que ficaram sem fonte (documente estes assuntos)"));
  if (!m.perguntas_sem_fonte.length) p.appendChild(el("p", "dica", "Nenhuma até agora. 🎉"));
  const ul = el("ul", "lista-sem-fonte");
  m.perguntas_sem_fonte.forEach((s) => {
    const li = el("li", "", s.pergunta + " ");
    li.appendChild(el("span", "meta", `(${s.setor}, ${s.data.slice(0, 10)})`));
    ul.appendChild(li);
  });
  p.appendChild(ul);
  caixaM.appendChild(p);
}

async function carregarGithub(perfil) {
  const caixaG = $("#github");
  caixaG.innerHTML = "";
  const g = await postar("/api/github/status", { token: $("#token").value });
  if (!g.repositorios.length) return;
  const p = el("div", "painel-metricas");
  p.appendChild(el("h2", "", `Issues do GitHub (sincroniza a cada ${g.intervalo_horas} h)`));
  if (!g.token_configurado) p.appendChild(el("p", "dica", "Sem GITHUB_TOKEN: só repositórios públicos funcionam (e com limite baixo de requisições)."));
  const ul = el("ul", "lista-sem-fonte");
  g.repositorios.forEach((r) => {
    const quando = r.ultima_sincronizacao ? `última sincronização ${r.ultima_sincronizacao.replace("T", " ").slice(0, 16)} UTC` : "ainda não sincronizado";
    const li = el("li", "", `${r.repo} (${r.setor}): ${r.abertas || 0} aberta(s), ${r.fechadas || 0} fechada(s) — ${quando}`);
    if (r.ultimo_erro) li.appendChild(el("div", "status falha", `Erro: ${r.ultimo_erro}`));
    ul.appendChild(li);
  });
  p.appendChild(ul);
  if (perfil === "admin") {
    const botao = el("button", "", "🔄 Sincronizar agora");
    botao.type = "button";
    const msg = el("span", "dica", "");
    botao.onclick = async () => {
      botao.disabled = true; msg.textContent = " sincronizando…";
      try {
        const r = await postar("/api/github/sincronizar", { token: $("#token").value }, { tempo: 300000 });
        msg.textContent = " " + r.resultados.map((x) => x.erro ? `${x.repo}: ${x.erro}` : `${x.repo}: ${x.novas} nova(s), ${x.atualizadas} atualizada(s)`).join(" · ");
        await carregarGithub(perfil);
      } catch (e) { msg.textContent = " " + e.message; }
      finally { botao.disabled = false; }
    };
    const acoes = el("div", "acoes");
    acoes.append(botao, msg);
    p.appendChild(acoes);
  }
  caixaG.appendChild(p);
}

$("#form-supervisor").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = ev.target, botao = form.querySelector("button");
  botao.disabled = true;
  try {
    const perfil = await carregarPendencias(form);
    $("#titulo-pendencias").hidden = false;
    await carregarMetricas();
    await carregarGithub(perfil);
  } catch (e) { status(form, e.message, false); }
  finally { botao.disabled = false; }
});
