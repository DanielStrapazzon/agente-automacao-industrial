---
titulo: Guia de CLPs e controladores da planta
setor: Automação
nivel_acesso: interno_geral
---
# Conceitos de CLP

O CLP (Controlador Lógico Programável) executa o programa em ciclos de varredura (scan): lê as entradas, executa a lógica e atualiza as saídas. O tempo de scan típico das máquinas da planta fica entre poucos milissegundos e algumas dezenas de milissegundos.

As linguagens de programação padronizadas pela norma IEC 61131-3 são: Ladder (LD), Diagrama de Blocos de Funções (FBD), Texto Estruturado (ST), Lista de Instruções (IL, obsoleta) e SFC (Sequential Function Chart).

Entradas e saídas digitais trabalham normalmente em 24 V CC. Entradas analógicas usam 4 a 20 mA ou 0 a 10 V. O sinal 4 a 20 mA é preferido em ambiente industrial porque resiste melhor a ruído e permite detectar fio rompido (corrente abaixo de 4 mA).

# LEDs de estado do CLP

LED RUN aceso: o CLP está executando o programa normalmente. LED STOP: o programa está parado, por comando do operador ou por erro.

LED ERROR aceso ou piscando: há falha de hardware, de programa ou de comunicação. Consulte o buffer de diagnóstico do CLP pelo software de programação antes de reiniciar.

LED MAINT: existe uma solicitação de manutenção, como variáveis forçadas, cartão de memória ou bateria fraca.

# CLP entrou em STOP: o que fazer

Quando o CLP entra em STOP sozinho, a causa mais comum é erro de programa (por exemplo, divisão por zero ou acesso a endereço inexistente), estouro do tempo de ciclo (watchdog) ou falha em um módulo de E/S.

Procedimento: não reinicie o CLP às cegas. Primeiro leia o buffer de diagnóstico, anote o código e o horário do evento, verifique se algum módulo está com LED de falha e só então coloque o CLP em RUN. Registre a ocorrência no sistema de chamados.

Estouro de watchdog (tempo de ciclo excedido) costuma ser causado por laços (loops) muito longos no programa ou por excesso de comunicação. A correção é feita pela engenharia de automação.

# Boas práticas de programação e alteração

Toda alteração de programa em CLP de produção precisa de ordem de serviço, backup do programa antes e depois e registro do que mudou.

Forçar variáveis (force) só é permitido para teste, com a máquina em condição segura e com autorização do responsável. Nunca deixe variáveis forçadas após o teste: o LED MAINT indica forçamento ativo.

Nunca use o forçamento para burlar dispositivos de segurança, como sensores de porta, cortina de luz ou botão de emergência. Isso é proibido pela NR-12.

# Entradas e saídas: diagnóstico rápido

Entrada digital não acende no CLP: confira se o sensor está alimentado, se o LED do próprio sensor acende, se o tipo do sensor (PNP ou NPN) é compatível com o cartão de entrada e se há 24 V no borne.

Saída digital acionada no CLP, mas o atuador não funciona: verifique o fusível da saída, o relé ou contator intermediário, o cabo e a bobina do atuador.

Entrada analógica marcando valor máximo ou mínimo travado: provável fio rompido, transmissor sem alimentação ou escala configurada errada no CLP.
