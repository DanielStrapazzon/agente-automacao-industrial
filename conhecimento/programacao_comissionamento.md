---
titulo: Checklist de comissionamento em campo
setor: Programação
nivel_acesso: interno_geral
---
# Antes de viajar

Faça o empréstimo (borrow) das licenças dos softwares de engenharia que vai usar, enquanto ainda está na rede da empresa ou na VPN.

Atualize sua cópia do projeto com git pull e confira se a versão que vai levar é a última da branch combinada com o gerente do projeto.

Leve no notebook de campo: cabos de programação e conversores, cabo de rede, o projeto atualizado, a lista de I/O, o roteiro de testes do SAT e uma cópia do último backup do programa que está no cliente.

Confirme com o gerente do projeto se o adiantamento de viagem e a autorização de acesso à planta do cliente já estão liberados.

# Ao chegar no cliente

Antes de alterar qualquer coisa, faça o upload do programa que está rodando no CLP do cliente e compare com o repositório. Se houver diferença não documentada, registre e avise o gerente do projeto antes de carregar uma nova versão.

Nunca conecte o notebook da empresa na rede industrial do cliente sem autorização do responsável do cliente.

Siga as regras de segurança do cliente: integração, EPIs e liberação de trabalho. Testes com a máquina em movimento só com o operador do cliente presente.

# Durante a visita

Registre no diário do projeto, todos os dias, o que foi alterado, o que foi testado e as pendências encontradas.

Alterações de lógica de segurança só com a aprovação do responsável técnico do projeto e reteste completo da função de segurança alterada.

# Ao final da visita

Faça o upload do programa final do CLP e da IHM, faça o commit no repositório e crie a tag da visita. A versão do cliente e a do repositório precisam ficar iguais.

Atualize a lista de pendências do projeto e envie ao gerente do projeto o resumo da visita no mesmo dia.

Ao voltar para a empresa, devolva as licenças emprestadas e faça a prestação de contas da viagem.
