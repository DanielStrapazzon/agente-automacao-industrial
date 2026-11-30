---
titulo: Guia de sensores e instrumentação
setor: Automação
nivel_acesso: interno_geral
---
# Sensores de presença

Sensor indutivo detecta apenas metais, sem contato, a poucos milímetros. É o mais usado para fim de curso e contagem de peças metálicas. Alumínio e cobre reduzem a distância de detecção em relação ao aço.

Sensor capacitivo detecta metais e não metais (plástico, madeira, líquidos, grãos). É usado para nível em silos e tanques. Precisa de ajuste de sensibilidade e é sensível a umidade e sujeira.

Sensor fotoelétrico detecta objetos por luz. Tipos: barreira (emissor e receptor separados, maior alcance), retrorreflexivo (com refletor) e difuso (reflexão no próprio objeto). Sujeira na lente é a causa mais comum de falha.

# PNP e NPN

Sensor PNP fornece +24 V na saída quando detecta (lógica positiva, padrão na maioria das máquinas da planta). Sensor NPN fecha a saída para 0 V quando detecta.

Trocar um sensor PNP por um NPN sem adaptar o cartão de entrada do CLP faz a entrada nunca acender. Confira sempre a etiqueta do sensor antes da troca.

Cores padrão dos cabos de sensores de três fios: marrom = +24 V, azul = 0 V e preto = sinal.

# Medição de temperatura

PT100 é um termorresistor de platina com 100 Ω a 0 °C. É preciso e estável, usado em processos até cerca de 600 °C. Ligações a três ou quatro fios compensam a resistência do cabo.

Termopar gera uma pequena tensão proporcional à diferença de temperatura. O tipo K vai até cerca de 1200 °C e o tipo J até cerca de 750 °C. Exige cabo de compensação do mesmo tipo do termopar.

Leitura de temperatura oscilando muito: verifique aterramento, blindagem do cabo, proximidade de cabos de potência (como os de inversor) e conexões soltas.

# Transmissores e sinal 4 a 20 mA

No sinal 4 a 20 mA, 4 mA representa o início da escala e 20 mA o fim. Corrente abaixo de 3,8 mA indica fio rompido ou transmissor sem alimentação; acima de 20,5 mA indica falha ou saturação do transmissor.

# Encoders

Encoder incremental gera pulsos conforme o eixo gira e perde a posição quando desligado. Encoder absoluto informa a posição real mesmo após falta de energia.

Contagem errada de encoder costuma ser causada por cabo sem blindagem, acoplamento mecânico frouxo ou frequência de pulsos acima da capacidade do cartão de contagem rápida.
