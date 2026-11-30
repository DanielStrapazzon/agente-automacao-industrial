---
titulo: Manual de manutenção da fresadora CNC FR-02 (Linha 2)
setor: Manutenção
nivel_acesso: interno_geral
---
# Visão geral da fresadora FR-02

A fresadora CNC FR-02 da Linha 2 usina três famílias de produto: L (baixa exigência, cerca de metade da produção), M (média) e H (alta exigência). Produtos H desgastam mais a ferramenta de corte a cada ciclo do que produtos M e L.

Os sinais monitorados pelo CLP da máquina são: temperatura do ar ambiente, temperatura do processo (cabeçote), rotação do fuso em rpm, torque no fuso em N·m e tempo de uso da ferramenta em minutos. Esses são os mesmos sinais usados pelo modelo de previsão de falha.

A potência mecânica no fuso é calculada como torque × rotação × 2π / 60, em watts. A faixa normal de operação da FR-02 fica entre 3500 W e 9000 W.

# Modo de falha: desgaste da ferramenta

A ferramenta de corte falha ao atingir entre 200 e 240 minutos de uso. A troca preventiva deve ser feita ao atingir 200 minutos, sem esperar sinais de quebra.

Sinais de ferramenta no fim da vida útil: acabamento ruim na peça, rebarbas, aumento de ruído e vibração, aumento gradual do torque para a mesma operação.

Procedimento de troca de ferramenta: aplicar bloqueio e etiquetagem (LOTO), retirar o porta-ferramenta, conferir o cone e limpar, montar a ferramenta nova com o torque de aperto do fabricante, zerar o contador de uso da ferramenta na IHM e fazer a medição de comprimento (presetter) antes de liberar a máquina.

# Modo de falha: dissipação de calor

A falha por dissipação de calor acontece quando a diferença entre a temperatura do processo e a temperatura do ar fica abaixo de 8,6 °C e, ao mesmo tempo, a rotação está abaixo de 1380 rpm. Nessa condição o fluido de corte e o ar não retiram calor suficiente do cabeçote.

Ações para falha de dissipação de calor: verificar nível e concentração do fluido de corte, limpar os filtros e o trocador de calor, conferir o funcionamento do ventilador do cabeçote e evitar operar por longos períodos em rotação baixa.

# Modo de falha: potência

A falha de potência acontece quando a potência mecânica no fuso fica abaixo de 3500 W ou acima de 9000 W. Potência alta indica sobrecarga elétrica no motor do fuso; potência muito baixa costuma indicar escorregamento, correia frouxa ou programa CNC com parâmetros de corte errados.

Ações para falha de potência: conferir os parâmetros de corte do programa CNC (avanço e profundidade), verificar a tensão da correia, verificar o inversor do fuso e o histórico de alarmes de sobrecorrente.

# Modo de falha: sobrecarga (overstrain)

A falha por sobrecarga acontece quando o produto desgaste × torque passa do limite do produto: 11000 min·N·m para L, 12000 para M e 13000 para H. Ou seja, uma ferramenta já gasta trabalhando com torque alto quebra antes.

Ações para sobrecarga: reduzir o torque (avanço menor ou profundidade de corte menor) quando a ferramenta estiver com muito uso, ou antecipar a troca da ferramenta em lotes de torque alto.

# Falhas aleatórias

Cerca de 0,1% dos ciclos têm falhas aleatórias, sem relação com os sinais monitorados (por exemplo, defeito de material). Nenhum modelo consegue prever esse tipo de falha.

# Plano de manutenção preventiva da FR-02

Diário: limpeza de cavacos, conferência do nível do fluido de corte e do óleo de lubrificação, teste do botão de emergência.

Semanal: limpeza dos filtros do fluido de corte, inspeção das correias, verificação de folgas nos eixos.

Mensal: análise do histórico de alarmes do CLP e do inversor, reaperto de bornes no painel elétrico (com LOTO), limpeza dos filtros de ar do painel.
