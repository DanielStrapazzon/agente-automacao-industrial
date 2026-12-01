# Central de Conhecimento — agente com RAG + API do Gemini

Ferramenta interna onde os colaboradores consultam procedimentos do dia a dia e soluções de problemas já resolvidos, de **qualquer computador da rede**, com uma memória **única e compartilhada**.

> **Piloto:** a central começa com **Programação** e **Projetos**. Financeiro, RH, Comercial, Administrativo / Compras, TI / Suporte e Marketing já têm conteúdo de exemplo pronto e são ativados com **uma linha de configuração** (veja [Escalando para novos setores](#escalando-para-novos-setores)).

O assistente usa a **API do Gemini (plano gratuito)** para entender a pergunta e redigir a resposta, mas **só responde com o que está na base da empresa** e sempre **cita a fonte** (ex.: `Chamado CH-2026-0131 - Setor Financeiro`).

## 🔗 Acessar a central

| Onde | Link |
|---|---|
| **Render (internet)** | _ainda não publicado_ — depois do deploy, troque por `https://SEU-SERVICO.onrender.com` |
| **Rede interna da empresa** | `http://IP-DO-SERVIDOR:5000` (o endereço aparece na tela ao rodar `python servir.py`) |
| **Teste rápido (está no ar?)** | acrescente `/saude` ao link, ex.: `https://SEU-SERVICO.onrender.com/saude` |

**Publicar no Render com um clique:**

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/DanielStrapazzon/agente-automacao-industrial)

O botão abre o Render já com a configuração do `render.yaml`; ele só pede as senhas (`GEMINI_API_KEY`, `TOKENS_LIDERES`, `SUPERVISOR_TOKEN`). O passo a passo completo está em [Publicar no Render](#3-publicar-no-render-acesso-pela-internet-bom-para-demonstração).

```
 PC Programação ─┐
 PC Financeiro  ─┤                       ┌─ procedimentos (conhecimento/*.md + documentos enviados)
 PC RH          ─┼─► navegador ─► SERVIDOR ─┼─ histórico de chamados resolvidos
 Notebook campo ─┘   (sem instalar)         ├─ respostas validadas pelos líderes (SQLite)
                                            └─► API do Gemini (só recebe os trechos encontrados)
```

## Como o agente responde

```
pergunta do colaborador (+ setor)
   │
   ├─0─ REAPROVEITAR  já existe resposta VALIDADA para essa dúvida? → devolve na hora (sem custo de API)
   ├─1─ INTERPRETAR   Gemini → JSON: intenção (dúvida | dados | conversa | fora do escopo) + busca reescrita
   ├─2─ RECUPERAR     RAG: procura nos procedimentos, chamados e respostas validadas
   │                  (só o que o SETOR do usuário pode ver) + estatísticas exatas do histórico (pandas)
   ├─3─ GERAR         Gemini → resposta usando SÓ esses trechos, citando as fontes
   ├─4─ VERIFICAR     todo número/prazo da resposta está nas fontes? se não, refaz 1 vez ou avisa
   └─5─ REGISTRAR     grava no histórico central como "pendente de validação"
```

- **O Gemini nunca vê a base inteira**: só os trechos que o nosso código encontrou. É isso que impede respostas inventadas.
- **Sem fonte, sem resposta inventada**: se a base não tiver a resposta, o assistente diz isso, sugere formas mais específicas de perguntar e mostra os assuntos que conhece (usando o **catálogo da base**: a lista de documentos, modelos e assuntos disponíveis para o setor).
- **Conversa natural**: entende perguntas de acompanhamento ("esse é o único modelo?"), pede esclarecimento quando a pergunta é vaga e responde cumprimentos e agradecimentos sem gastar cota.
- Cada resposta mostra as **fontes** e as **etapas** (🔧) que o agente executou.

## Como o agente "aprende" depois de publicado

A LLM **não é re-treinada** (e não deveria: qualquer pessoa poderia "ensinar" algo errado). O conhecimento novo entra pela base, com **curadoria humana**:

| De onde vem | Como entra | Quando vira fonte |
|---|---|---|
| Resposta do chat | automático, a cada pergunta | quando um líder valida (pode corrigir o texto) |
| Problema resolvido | aba **Alimentar → Registrar problema resolvido** | quando um líder valida |
| Documento ou **modelo de arquivo** (Word, PDF, Excel, PowerPoint, TXT, MD) | aba **Alimentar → Enviar documento ou modelo** | quando um líder valida |
| Procedimento oficial | arquivo `.md` na pasta `conhecimento/` | ao reiniciar o servidor |
| **Issues do GitHub** (tarefas, bugs, erros) | importadas automaticamente dos repositórios configurados | na sincronização diária (sem curadoria: são registros da própria equipe) |

Validou → o conteúdo passa a valer **na hora, em todos os computadores**, sem reiniciar nada. Perguntas parecidas com uma resposta validada são respondidas direto do histórico (etapa 0), sem gastar API.

### Controle de acesso por setor
Cada conteúdo tem `nivel_acesso`:
- `interno_geral`: todos os setores veem;
- `restrito_setor`: só o setor dono vê.

### Líderes e administrador
- **Líder de setor** (`TOKENS_LIDERES`): valida e vê as métricas **somente do próprio setor**. O líder de Projetos não consegue validar um item da Programação.
- **Administrador** (`SUPERVISOR_TOKEN`): valida e vê as métricas de **todos** os setores.

> ⚠️ O setor do colaborador é escolhido na própria página (não há login). Isso basta para organizar o conteúdo, mas **não é segurança forte**. Para conteúdo realmente sigiloso, o próximo passo é autenticar pelo login da empresa (Active Directory / Microsoft 365 / Google).

## Modelos de arquivo para baixar e editar
Modelos de relatório, de manual, de proposta, planilhas e apresentações podem ser disponibilizados para todos:

1. Na aba **Alimentar → Enviar documento ou modelo**, escolha o arquivo (.docx, .xlsx, .pptx, .pdf...), dê um título e preencha **"Para que serve este arquivo"**: modelos têm pouco texto próprio, então é essa descrição que faz a busca encontrar o modelo (ex.: "modelo padrão de manual técnico de equipamento, com identificação, capítulos e histórico de revisões").
2. Deixe marcado **"Disponibilizar o arquivo original para download e edição"**.
3. O líder do setor, na aba **Curadoria**, clica em **📎 Baixar para revisar**, confere o arquivo e valida.
4. A partir daí, quando alguém perguntar ("tem modelo de manual técnico?"), a resposta explica como preencher e mostra o botão **📎 Baixar modelo**, que entrega o arquivo original, pronto para editar no Word/Excel/PowerPoint.

Do Word (.docx) são lidos também os títulos e as **tabelas**; de Excel e PowerPoint só entram o título e a descrição na busca. Arquivos antigos .doc/.xls/.ppt precisam ser salvos como .docx/.xlsx/.pptx antes. Modelos `restrito_setor` só podem ser baixados por quem está naquele setor.

Os originais ficam em `dados/arquivos/` (não vão para o GitHub). **Inclua essa pasta no backup**, junto com `dados/historico.db`.

## Issues do GitHub (tarefas, bugs e erros da equipe)
O servidor lê as issues dos repositórios da equipe **todos os dias** e coloca na base:
- **issue fechada** → problema resolvido: o agente explica como foi resolvido (a solução costuma estar nos últimos comentários);
- **issue aberta** → assunto em andamento: o agente avisa que já existe uma issue, diz quem é o responsável e mostra o link;
- toda resposta que usa uma issue mostra a fonte **clicável**, que abre a issue no GitHub;
- perguntas de números também funcionam: "quantas issues abertas temos?", "quantos bugs por repositório?".

Pode ser **qualquer repositório** (não precisa ser o da central), público ou privado, e quantos quiser. Há dois tipos:
- **`conhecimento`**: as issues são artigos, conceitos e procedimentos escritos pela equipe (como um quadro "Conceitos" no GitHub Projects). Aberta ou fechada não importa: tudo é conteúdo. Issues longas com seções `##` viram vários trechos, e o HTML colado é limpo;
- **`tarefas`**: as issues são bugs, erros e tarefas. Fechada = resolvida (a solução vem dos comentários); aberta = em andamento.

**Configurar:**
1. Em `config/central.json`, na seção `github`, liste os repositórios, o setor e o tipo de cada um:
   ```json
   "repositorios": [
     {"repo": "DanielStrapazzon/AutomacaoIndustrial", "setor": "Programação", "tipo": "conhecimento",
      "nivel_acesso": "interno_geral", "estado": "all", "labels": [], "labels_ignoradas": ["confidencial"]},
     {"repo": "empresa/projeto-ihm-cliente-x", "setor": "Programação", "tipo": "tarefas",
      "nivel_acesso": "interno_geral", "estado": "all", "labels": [], "labels_ignoradas": ["confidencial"]}
   ]
   ```
   - `estado`: `all` (todas), `open` (só abertas) ou `closed` (só fechadas);
   - `labels`: importa só issues com essas labels (vazio = todas);
   - `labels_ignoradas`: issues com essas labels ficam **de fora** (e saem da base se receberem a label depois).
2. Para **repositórios privados**, crie um token no GitHub: *Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token*. Em *Repository access*, escolha **só** os repositórios da lista; em *Permissions → Repository permissions → Issues*, marque **Read-only**. Coloque no `.env`:
   ```
   GITHUB_TOKEN=github_pat_...
   ```
3. Reinicie o servidor. A tela mostra `Issues do GitHub: N repositório(s), sincronização a cada 24 h`. A primeira sincronização acontece logo depois de iniciar (até 500 issues; as seguintes trazem só o que mudou).

**Acompanhar:** na aba **Curadoria** aparece o painel do GitHub (issues abertas/fechadas por repositório, horário da última sincronização e erros). O administrador tem o botão **🔄 Sincronizar agora**. Também dá para testar pelo terminal: `python sincronizar_github.py`.

> ⚠️ **Privacidade:** o texto das issues usadas numa resposta vai para o Gemini. No plano gratuito, o Google pode usar esse conteúdo para melhorar os produtos dele. Não importe repositórios com dados sigilosos de clientes e use a label `confidencial` (ou outra em `labels_ignoradas`) nas issues que não podem sair da empresa.

## Métricas do piloto
Na aba **Curadoria**, depois de entrar com o token, aparece o painel dos últimos 30 dias:
- perguntas feitas e pessoas diferentes que usaram;
- **horário de pico** (perguntas por hora) e perguntas por dia;
- % respondida pelo **histórico validado** (custo zero de API) e votos 👍 / 👎;
- chamadas ao Gemini no dia de pico e **erros de cota**: mostram se o plano gratuito está dando conta;
- **perguntas que ficaram sem fonte**: a lista do que falta documentar. É o principal guia para melhorar a base.

Sugestão para avaliar o piloto depois de 2 a 4 semanas: pessoas usando, % de 👍, % sem fonte caindo semana a semana e se houve erros de cota.

## Estrutura

```
├── app.py                 servidor Flask: página + API (chat, alimentar, curadoria)
├── servir.py              servidor para a REDE INTERNA (Windows ou Linux)
├── agente.py              o pipeline de 6 etapas
├── llm.py                 integração com a API do Gemini (saída estruturada JSON)
├── recuperacao.py         RAG: busca híbrida TF-IDF (palavras + caracteres) com filtro por setor
├── historico.py           banco central SQLite: atendimentos, chamados, documentos, validações
├── github_issues.py       importação diária das issues do GitHub (tarefas, bugs, erros)
├── sincronizar_github.py  importa as issues agora, pelo terminal
├── documentos.py          extração de texto de Word / PDF / TXT / MD e formatos de modelo para download
├── ferramentas.py         setores, histórico de chamados e estatísticas (pandas)
├── config/central.json    setores ATIVOS, setores disponíveis e exemplos de perguntas
├── conhecimento/          procedimentos por setor (EXEMPLOS: substitua pelos reais)
├── dados/chamados.csv     histórico inicial de chamados resolvidos (EXEMPLOS)
├── prompts/               instruções da LLM (interpretar.md e responder.md)
├── static/                página web (chat, alimentar, curadoria)
├── tests/                 73 testes automáticos (não usam a API)
└── render.yaml            configuração de deploy no Render
```

## Passo a passo

### 0. Pré-requisitos
- **Python 3.12 ou 3.13** (`python --version`).
- **Chave gratuita do Gemini**: em https://aistudio.google.com → *Get API key* → *Create API key*. **Não ative faturamento (billing)**: assim você fica no plano gratuito e nunca é cobrado. Os limites diários aparecem em *Rate limits* no AI Studio.

### 1. Rodar no seu computador
```bash
git clone https://github.com/DanielStrapazzon/agente-automacao-industrial.git
cd agente-automacao-industrial
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                   # Windows: copy .env.example .env
```
Edite o `.env` (sem aspas, sem espaços):
```
GEMINI_API_KEY=AIza...
TOKENS_LIDERES=Programação=senha-lider-prog;Projetos=senha-lider-proj
SUPERVISOR_TOKEN=senha-do-administrador
```
Rode e abra http://localhost:5000:
```bash
python servir.py
```

### 2. Disponibilizar para todos os PCs da rede (recomendado para uso real)
Escolha **um** computador ou servidor que fique ligado durante o expediente:
1. Faça o passo 1 nele.
2. Rode `python servir.py`. A tela mostra o endereço para os outros PCs, por exemplo `http://192.168.1.50:5000`.
3. **Windows:** na primeira vez, o Firewall pergunta se libera o Python na rede: marque **Rede privada** e permita.
4. Nos outros computadores, basta abrir esse endereço no navegador (dica: crie um atalho ou favorito para todos).
5. Peça à TI um **IP fixo** para esse computador (ou um nome na rede, como `http://central:5000`).
6. Para iniciar sozinho com o Windows: crie uma tarefa no **Agendador de Tarefas** que executa `C:\caminho\.venv\Scripts\python.exe servir.py` "Ao iniciar o computador", com a pasta do projeto em "Iniciar em".

Vantagens: os documentos e o histórico ficam **dentro da empresa** (para o Gemini vão apenas os trechos usados em cada resposta) e ficam salvos em disco. **Faça backup do arquivo `dados/historico.db` e da pasta `dados/arquivos/`** (são o conhecimento acumulado e os modelos enviados).

### 3. Publicar no Render (acesso pela internet, bom para demonstração)
1. Crie uma conta gratuita em https://render.com, entrando com a sua conta do GitHub (assim o Render enxerga o repositório, inclusive se ele for privado).
2. Clique no botão **Deploy to Render** do início deste README (ou, no painel do Render: **New → Blueprint** → escolha este repositório).
3. O Render lê o `render.yaml` e pede três valores. Cole os mesmos do seu `.env`:
   - `GEMINI_API_KEY`
   - `TOKENS_LIDERES` (ex.: `Programação=senha1;Projetos=senha2`)
   - `SUPERVISOR_TOKEN`
4. Clique em **Apply / Deploy** e espere o build terminar (alguns minutos). O status muda para **Live**.
5. O link aparece no topo da página do serviço, no formato `https://central-de-conhecimento.onrender.com` (se o nome já estiver em uso, o Render acrescenta letras ao final).
6. Teste abrindo `…/saude`. Depois abra o link principal e **atualize a tabela [Acessar a central](#-acessar-a-central)** deste README com o endereço.

A cada `git push` na branch `main`, o Render publica a nova versão sozinho.

> ⚠️ **No plano gratuito do Render o disco é temporário**: o histórico, os chamados, os documentos e os modelos enviados pela aba Alimentar **são apagados a cada deploy ou reinício**. Use o Render para demonstrar e testar; para o uso do dia a dia, use o servidor na rede interna (passo 2) ou um banco PostgreSQL externo.
> O plano gratuito "dorme" após alguns minutos sem acesso; a primeira abertura demora cerca de 1 minuto.
> Se o chat responder "Gemini 403" só no Render (e funcionar no seu PC), o Google pode estar recusando chamadas vindas do servidor do Render; nesse caso, use o servidor na rede interna.

### 4. Testar
```bash
pip install -r requirements-dev.txt
python -m pytest -q          # 73 testes, sem gastar API
```

## Substituindo os exemplos pelo conteúdo real da empresa

Os arquivos de `conhecimento/` e `dados/chamados.csv` são **exemplos fictícios** para o sistema funcionar desde o primeiro dia. Para colocar o conteúdo real:

1. **Procedimentos**: um `.md` por assunto em `conhecimento/`, com o cabeçalho:
   ```
   ---
   titulo: Política de viagens
   setor: Financeiro
   nivel_acesso: interno_geral
   ---
   # Seção
   Um parágrafo curto e autoexplicativo por regra (cada parágrafo vira um trecho da busca).
   ```
   Ou envie PDFs pela aba **Alimentar** (precisam ter texto selecionável; PDF escaneado precisa de OCR antes).
2. **Chamados antigos**: exporte do sistema de chamados para `dados/chamados.csv` (separador `;`) com as colunas `id_registro;data;setor;categoria;assunto;problema;causa;solucao;tempo_resolucao_min`.
3. **Setores**: ficam em `config/central.json` (veja a seção abaixo).

**Dica de qualidade:** escreva parágrafos curtos, um assunto por parágrafo, com as palavras que as pessoas usariam na pergunta ("reembolso", "VPN", "férias"). A busca encontra melhor.

## Escalando para novos setores
Tudo o que muda de um setor para outro está em **configuração e conteúdo**, não no código:

1. **Ative o setor** em `config/central.json`, movendo o nome de `setores_disponiveis` para `setores_ativos`:
   ```json
   "setores_ativos": ["Programação", "Projetos", "Financeiro"],
   ```
   Opcional: acrescente em `exemplos` as perguntas de exemplo que aparecem como botões para esse setor.
2. **Revise o conteúdo** do setor em `conhecimento/` (os arquivos de exemplo já existem, como `financeiro_procedimentos.md`) e os chamados dele em `dados/chamados.csv`. Substitua pelos procedimentos reais.
3. **Crie a senha do líder** acrescentando o setor em `TOKENS_LIDERES` (`...;Financeiro=senha-do-lider`).
4. **Reinicie o servidor.** O setor aparece na lista da página e o conteúdo dele passa a ser buscado.
5. Acompanhe as métricas do novo setor nas primeiras semanas, principalmente as perguntas **sem fonte**.

Para criar um setor que não está na lista, acrescente o nome em `setores_ativos` e use exatamente esse nome no cabeçalho `setor:` dos documentos.

**Quando a central crescer**, estes são os sinais de que é hora de evoluir a infraestrutura:
- erros de cota frequentes → ativar o faturamento do Gemini (o código não muda);
- vários milhares de documentos ou busca ficando imprecisa → embeddings com PostgreSQL + pgvector;
- conteúdo sigiloso ou muitos setores → login com as contas da empresa;
- mais de um servidor ou uso na nuvem → trocar o SQLite por PostgreSQL.

## Custos, limites e privacidade
- **Custo zero** no plano gratuito do Gemini (sem billing ativado). Em troca, há **limite de requisições por minuto e por dia**; quando estoura, a página mostra "Limite gratuito do Gemini atingido" e volta a funcionar depois.
- Consumo por mensagem:

  | Mensagem | Chamadas ao Gemini |
  |---|---|
  | cumprimento ou agradecimento ("oi", "bom dia", "valeu") | **0** (resposta pronta) |
  | pergunta já validada antes (reaproveitada) | **0** |
  | fora do assunto da empresa | 1 |
  | pergunta normal, conversa, ou sem resposta na base (com sugestões de como reformular) | 2 |
  | quando a verificação pede para refazer a resposta | 3 |

  Cada pergunta normal envia em média uns 2.500 tokens (instruções + catálogo da base + trechos encontrados). **Quanto mais respostas validadas, menos cota se gasta.**
- Limites embutidos no app para proteger a cota: 40 mensagens a cada 10 min por IP e 150 por dia no total (`app.py`). Ajuste conforme o limite da sua chave.
- ⚠️ **Privacidade no plano gratuito:** pelos termos do Google, o conteúdo enviado no plano gratuito **pode ser usado para melhorar os produtos do Google**. Para cada pergunta, vão ao Gemini a pergunta e os trechos encontrados. Por isso: **não coloque na base informações sigilosas** (salários, dados pessoais, contratos, dados de clientes) enquanto usar o plano gratuito. Se precisar desse tipo de conteúdo, o caminho é o plano pago do Gemini ou outra LLM com contrato corporativo (confira os termos de uso de dados vigentes antes de decidir). Dados pessoais estão sujeitos à **LGPD**: alinhe com o jurídico.

## Variáveis de ambiente

| Variável | Para quê | Padrão |
|---|---|---|
| `GEMINI_API_KEY` | chave gratuita do Google AI Studio | (obrigatória) |
| `TOKENS_LIDERES` | senha de cada líder: `Setor=senha;Setor=senha` | — |
| `SUPERVISOR_TOKEN` | senha de administrador (todos os setores) | sem nenhum token, a curadoria fica desligada |
| `GEMINI_MODEL` | modelo do Gemini usado nas duas etapas | `gemini-3.5-flash-lite` |
| `HISTORICO_DB` | caminho do banco central | `dados/historico.db` |
| `FUSO_HORARIO` | fuso das métricas por hora | `America/Sao_Paulo` |
| `GITHUB_TOKEN` | token só de leitura de issues (repositórios privados) | — |

## Próximos passos sugeridos
- Login com as contas da empresa (Microsoft 365 / Google Workspace) em vez de escolher o setor na tela.
- PostgreSQL + pgvector (busca por embeddings), como na arquitetura de referência, quando a base passar de alguns milhares de documentos.
- Importação automática de pastas da rede, do SharePoint ou do sistema de chamados.
- Painel com as perguntas que ficaram **sem fonte**: elas mostram o que falta documentar.
