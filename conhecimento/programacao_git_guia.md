---
titulo: Guia prático de Git para a Programação
setor: Programação
nivel_acesso: interno_geral
---
# Primeiro acesso a um projeto

Para começar a trabalhar num projeto, clone o repositório do servidor Git da empresa com git clone e o endereço do repositório. Não copie a pasta de um colega: a cópia pode estar desatualizada ou com alterações que não foram enviadas.

Configure seu nome e e-mail da empresa uma única vez no computador com git config --global user.name e git config --global user.email. Os commits sem identificação correta dificultam saber quem fez cada alteração.

# Nomes de branches

Use o padrão tipo/descricao-curta, em letras minúsculas e com hífens: feature/ para funcionalidade nova (feature/receita-lote-ihm), fix/ para correção (fix/alarme-esteira-3) e hotfix/ para correção urgente na versão que está no cliente.

A branch main só recebe alterações por pull request revisado. Nunca faça push direto na main.

# Fluxo do dia a dia

Antes de começar, atualize sua cópia com git pull na main e crie sua branch a partir dela com git switch -c feature/descricao.

Faça commits pequenos e frequentes, cada um com uma alteração que faça sentido sozinha. Envie a branch para o servidor com git push ao final do dia, mesmo que o trabalho não esteja pronto: o servidor é o backup.

Quando terminar, abra o pull request, peça revisão a outro programador e descreva o que mudou e como testar.

# Resolvendo conflito de merge

Conflito de merge acontece quando duas pessoas alteram o mesmo trecho. Atualize sua branch com a main (git pull origin main), abra os arquivos marcados como conflitados, escolha o conteúdo correto entre os marcadores, teste e faça o commit da resolução.

Em arquivos binários de projeto de CLP ou IHM o Git não consegue juntar as alterações: combine com o colega quem fica com cada parte do projeto antes de começar e evite que duas pessoas editem o mesmo arquivo binário ao mesmo tempo.

# Versão entregue ao cliente

A cada entrega ou visita de comissionamento, crie uma tag com a data e o cliente, por exemplo entrega-2026-11-20. A tag permite voltar exatamente à versão que está rodando no cliente.

# O que não vai para o repositório

Não versione senhas, chaves de acesso remoto, arquivos temporários do software de engenharia e pastas de compilação. Use o arquivo .gitignore padrão de automação da empresa, disponível no repositório modelo.
