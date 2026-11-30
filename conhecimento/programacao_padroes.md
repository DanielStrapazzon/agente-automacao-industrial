---
titulo: Padrões e boas práticas da Programação
setor: Programação
nivel_acesso: interno_geral
---
# Versionamento de projetos

Todo projeto de software (CLP, IHM, SCADA e aplicações) fica no servidor Git da empresa, com um repositório por projeto de cliente. Ninguém trabalha só com cópia local.

Fluxo de branches: a branch main guarda a versão entregue ao cliente; o desenvolvimento acontece em branches de funcionalidade (feature/descricao) e entra na main por pull request revisado por outro programador.

Mensagens de commit descrevem o que mudou e por quê, por exemplo "corrige intertravamento da esteira 3 quando a porta abre". Evite mensagens como "ajustes" ou "teste".

Arquivos de projeto de CLP que são binários (como os de alguns softwares de engenharia) devem ser versionados junto com uma exportação em texto ou PDF da lógica quando o software permitir, para facilitar a revisão.

# Padrões de programação de CLP

Use nomes de tags descritivos e padronizados: área, equipamento e função, por exemplo ESTEIRA_03_MOTOR_LIGA. Evite tags genéricas como M100 ou BIT_TESTE.

Comente cada rede (network) ou bloco de lógica com o objetivo dela. Blocos reaproveitáveis (motor, válvula, alarme) ficam na biblioteca padrão da empresa; não copie e cole lógica de motor em cada máquina.

Lógica de segurança (emergência, cortina de luz, intertravamentos) fica separada da lógica de processo e nunca pode ser contornada por forçamento ou bit de teste no programa entregue.

# Backup e entrega ao cliente

Ao final de cada visita de comissionamento, faça o upload do programa que está rodando no cliente e salve no repositório com a data da visita. A versão do cliente e a versão do repositório precisam ser iguais.

Na entrega final (as built), o pacote inclui: programa do CLP, projeto da IHM, lista de I/O atualizada, manual de operação e o relatório de testes.

# Licenças e ambiente de desenvolvimento

As licenças dos softwares de engenharia ficam no servidor de licenças da empresa. Se o software disser que não encontrou licença, confira se você está conectado à rede da empresa ou à VPN.

Para trabalhar fora da empresa com licença flutuante, faça o empréstimo (borrow) da licença antes de sair e devolva ao voltar. Licenças emprestadas e não devolvidas bloqueiam outros programadores.

Máquinas virtuais com versões antigas de software de engenharia ficam no servidor de VMs; peça acesso à TI. Não instale versões antigas no seu computador principal.

# Acesso remoto a clientes

Acesso remoto ao CLP ou ao servidor de um cliente só com autorização formal do cliente e pela ferramenta de acesso remoto aprovada no contrato. Registre cada acesso no diário do projeto.
