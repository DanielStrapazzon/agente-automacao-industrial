---
titulo: Procedimento de backup e versionamento de programas de CLP
setor: Automação
nivel_acesso: restrito_setor
---
# Backup de programas de CLP

Este procedimento é restrito à equipe de Engenharia de Automação. Os backups dos programas de CLP e IHM ficam no servidor de engenharia, na pasta de projetos da planta, com uma subpasta por máquina.

Antes de qualquer alteração em um CLP de produção, faça o upload do programa que está rodando na máquina e salve com o nome no padrão MAQUINA_AAAAMMDD_antes. Depois da alteração, salve de novo com o sufixo _depois e descreva a mudança no registro de alterações.

Compare sempre o programa da máquina com o último backup antes de alterar. Se houver diferença não documentada, pare e comunique a coordenação de automação: alguém alterou o programa sem registro.

As senhas de acesso aos CLPs ficam no cofre de senhas corporativo. Nunca anote senhas em arquivos, na IHM ou em etiquetas no painel.
