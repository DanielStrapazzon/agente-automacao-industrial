# Central de Conhecimento — agente com RAG + API do Claude

Ferramenta interna onde colaboradores de **Programação, Projetos, Financeiro, RH, Comercial, Administrativo / Compras, TI / Suporte e Marketing** consultam procedimentos do dia a dia e soluções de problemas já resolvidos, de **qualquer computador da rede**, com uma memória **única e compartilhada**.

O assistente usa a **API do Claude** para entender a pergunta e redigir a resposta, mas **só responde com o que está na base da empresa** e sempre **cita a fonte** (ex.: `Chamado CH-2026-0131 - Setor Financeiro`).

```
 PC Programação ─┐
 PC Financeiro  ─┤                       ┌─ procedimentos (conhecimento/*.md + documentos enviados)
 PC RH          ─┼─► navegador ─► SERVIDOR ─┼─ histórico de chamados resolvidos
 Notebook campo ─┘   (sem instalar)         ├─ respostas validadas pelos líderes (SQLite)
                                            └─► API do Claude (só recebe os trechos encontrados)
```

## Como o agente responde

```
pergunta do colaborador (+ setor)
   │
   ├─0─ REAPROVEITAR  já existe resposta VALIDADA para essa dúvida? → devolve na hora (sem custo de API)
   ├─1─ INTERPRETAR   Claude Haiku → JSON: intenção (dúvida | dados | fora do escopo) + busca reescrita
   ├─2─ RECUPERAR     RAG: procura nos procedimentos, chamados e respostas validadas
   │                  (só o que o SETOR do usuário pode ver) + estatísticas exatas do histórico (pandas)
   ├─3─ GERAR         Claude Sonnet → resposta usando SÓ esses trechos, citando as fontes
   ├─4─ VERIFICAR     todo número/prazo da resposta está nas fontes? se não, refaz 1 vez ou avisa
   └─5─ REGISTRAR     grava no histórico central como "pendente de validação"
```

- **O Claude nunca vê a base inteira**: só os trechos que o nosso código encontrou. É isso que impede respostas inventadas.
- **Sem fonte, sem resposta inventada**: se nada for encontrado, o assistente diz que não sabe e orienta a registrar a solução depois.
- Cada resposta mostra as **fontes** e as **etapas** (🔧) que o agente executou.

## Como o agente "aprende" depois de publicado

A LLM **não é re-treinada** (e não deveria: qualquer pessoa poderia "ensinar" algo errado). O conhecimento novo entra pela base, com **curadoria humana**:

| De onde vem | Como entra | Quando vira fonte |
|---|---|---|
| Resposta do chat | automático, a cada pergunta | quando um líder valida (pode corrigir o texto) |
| Problema resolvido | aba **Alimentar → Registrar problema resolvido** | quando um líder valida |
| Documento (PDF, TXT, MD) | aba **Alimentar → Enviar documento** | quando um líder valida |
| Procedimento oficial | arquivo `.md` na pasta `conhecimento/` | ao reiniciar o servidor |

Validou → o conteúdo passa a valer **na hora, em todos os computadores**, sem reiniciar nada. Perguntas parecidas com uma resposta validada são respondidas direto do histórico (etapa 0), sem gastar API.

### Controle de acesso por setor
Cada conteúdo tem `nivel_acesso`:
- `interno_geral`: todos os setores veem;
- `restrito_setor`: só o setor dono vê (ex.: `conhecimento/rh_folha_restrito.md` só aparece para o RH).

> ⚠️ O setor é escolhido na própria página (não há login). Isso basta para organizar o conteúdo, mas **não é segurança forte**. Para conteúdo realmente sigiloso, o próximo passo é autenticar pelo login da empresa (Active Directory / Microsoft 365).

## Estrutura

```
├── app.py                 servidor Flask: página + API (chat, alimentar, curadoria)
├── servir.py              servidor para a REDE INTERNA (Windows ou Linux)
├── agente.py              o pipeline de 6 etapas
├── llm.py                 integração com a API do Claude (saída estruturada JSON)
├── recuperacao.py         RAG: busca híbrida TF-IDF (palavras + caracteres) com filtro por setor
├── historico.py           banco central SQLite: atendimentos, chamados, documentos, validações
├── documentos.py          extração de texto de PDF / TXT / MD enviados
├── ferramentas.py         setores, histórico de chamados e estatísticas (pandas)
├── conhecimento/          procedimentos por setor (EXEMPLOS: substitua pelos reais)
├── dados/chamados.csv     histórico inicial de chamados resolvidos (EXEMPLOS)
├── prompts/               instruções do Claude (interpretar.md e responder.md)
├── static/                página web (chat, alimentar, curadoria)
├── tests/                 39 testes automáticos (não usam a API)
└── render.yaml            configuração de deploy no Render
```

## Passo a passo

### 0. Pré-requisitos
- **Python 3.12 ou 3.13** (`python --version`).
- **Chave da API do Claude**: em https://platform.claude.com → *Settings* → *API Keys* → *Create Key*. A API é paga por uso; configure um limite de gastos no console. Veja os preços em https://platform.claude.com/docs/en/about-claude/pricing.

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
ANTHROPIC_API_KEY=sk-ant-...
SUPERVISOR_TOKEN=uma-senha-forte-para-os-lideres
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

Vantagens: os documentos e o histórico ficam **dentro da empresa** (para o Claude vão apenas os trechos usados em cada resposta) e o banco `dados/historico.db` fica salvo em disco. **Faça backup desse arquivo** (ele é o conhecimento acumulado).

### 3. Publicar no Render (acesso pela internet, bom para demonstração)
1. Em https://render.com → **New → Blueprint** → conecte este repositório (o `render.yaml` já tem tudo).
2. Preencha `ANTHROPIC_API_KEY` e `SUPERVISOR_TOKEN` quando o Render pedir.
3. Abra `https://seu-app.onrender.com/saude` para testar.

> ⚠️ **No plano gratuito do Render o disco é temporário**: o histórico, os chamados e os documentos enviados pela aba Alimentar **são apagados a cada deploy ou reinício**. Para uso real na nuvem, troque o SQLite por um banco PostgreSQL gerenciado (a interface de `historico.py` foi feita para essa troca).
> O plano gratuito "dorme" após alguns minutos sem acesso; a primeira abertura demora cerca de 1 minuto.

### 4. Testar
```bash
pip install -r requirements-dev.txt
python -m pytest -q          # 39 testes, sem gastar API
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
3. **Setores**: a lista fica em `ferramentas.py` (`SETORES`) e no `<select>` de `static/index.html`.

**Dica de qualidade:** escreva parágrafos curtos, um assunto por parágrafo, com as palavras que as pessoas usariam na pergunta ("reembolso", "VPN", "férias"). A busca encontra melhor.

## Custos e privacidade
- Cada pergunta nova faz **2 chamadas** à API (Haiku para interpretar + Sonnet para responder), às vezes 3 (quando a verificação pede para refazer). Respostas validadas reaproveitadas e perguntas fora do escopo ou sem fonte custam **0 ou 1** chamada.
- Para economizar, use `CLAUDE_MODEL_RESPONDER=claude-haiku-5-5` no `.env`.
- Limites embutidos: 40 mensagens a cada 10 min por IP e 150 mensagens por dia no total (`app.py`). Ajuste conforme o uso.
- Não coloque senhas, salários ou dados pessoais nos documentos de uso geral. Dados pessoais estão sujeitos à **LGPD**: alinhe com o jurídico o que pode ir para a base.

## Variáveis de ambiente

| Variável | Para quê | Padrão |
|---|---|---|
| `ANTHROPIC_API_KEY` | chave da API do Claude | (obrigatória) |
| `SUPERVISOR_TOKEN` | senha dos líderes para a curadoria | sem ela, a curadoria fica desligada |
| `CLAUDE_MODEL_INTERPRETAR` | modelo da etapa 1 | `claude-haiku-5-5` |
| `CLAUDE_MODEL_RESPONDER` | modelo da etapa 3 | `claude-sonnet-5-5` |
| `HISTORICO_DB` | caminho do banco central | `dados/historico.db` |
| `LLM_PROVIDER` | `claude` ou `gemini` (alternativa) | `claude` |

## Próximos passos sugeridos
- Login com as contas da empresa (Microsoft 365 / Google Workspace) em vez de escolher o setor na tela.
- PostgreSQL + pgvector (busca por embeddings), como na arquitetura de referência, quando a base passar de alguns milhares de documentos.
- Importação automática de pastas da rede, do SharePoint ou do sistema de chamados.
- Painel com as perguntas que ficaram **sem fonte**: elas mostram o que falta documentar.
