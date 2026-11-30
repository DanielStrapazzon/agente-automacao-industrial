---
titulo: Manual interno dos inversores de frequência INV-200
setor: Manutenção
nivel_acesso: interno_geral
---
# Sobre os inversores INV-200

Os inversores de frequência INV-200 controlam a velocidade dos motores de indução da planta, inclusive o motor do fuso da fresadora FR-02. Eles convertem a rede trifásica em tensão contínua (barramento CC) e depois geram tensão alternada com frequência variável.

Os códigos de falha abaixo são da padronização interna INV-200. Ao ver um código, anote-o, consulte esta tabela e registre o chamado antes de rearmar.

# Código F01: sobrecorrente

F01 indica sobrecorrente na saída do inversor. Causas comuns: curto-circuito no cabo ou no motor, rampa de aceleração curta demais, carga mecânica travada ou motor com isolamento danificado.

Ações para F01: com o inversor desenergizado e bloqueado, meça o isolamento do motor e do cabo com megôhmetro, verifique se o eixo gira livre à mão e aumente o tempo de rampa de aceleração se a carga tiver alta inércia.

# Código F02: sobretensão no barramento CC

F02 indica sobretensão no barramento CC. Normalmente acontece na desaceleração de cargas com muita inércia, quando o motor devolve energia ao inversor.

Ações para F02: aumente o tempo da rampa de desaceleração, verifique se o resistor de frenagem está conectado e em bom estado e confira se a tensão da rede está dentro da faixa.

# Código F03: subtensão

F03 indica subtensão no barramento CC, geralmente causada por queda ou falta de fase na rede de alimentação, contatos ruins ou fusíveis queimados.

# Código F04: sobretemperatura do inversor

F04 indica sobretemperatura no dissipador do inversor. Verifique o ventilador do inversor, a limpeza dos filtros do painel e a temperatura interna do painel, que deve ficar abaixo de 40 °C.

# Código F05: sobrecarga do motor (I²t)

F05 indica que o motor trabalhou acima da corrente nominal por tempo demais. Verifique a carga mecânica, os parâmetros de corrente nominal do motor no inversor e se o processo exige mais do que o motor suporta.

# Código F06: falta de fase na saída

F06 indica falta de fase entre o inversor e o motor. Verifique conexões, bornes, cabo e a caixa de ligação do motor.

# Código F07: falha de comunicação

F07 indica perda de comunicação com o CLP (rede industrial). Verifique cabo, conectores, terminação da rede, endereço do inversor e o tempo de timeout configurado.

# Boas práticas com inversores

Após desligar o inversor, espere pelo menos 10 minutos antes de abrir: os capacitores do barramento CC mantêm tensão perigosa. Confirme a ausência de tensão com multímetro antes de tocar.

Rearmar (reset) uma falha repetidas vezes sem investigar a causa pode danificar o inversor e o motor. Se a mesma falha voltar duas vezes, pare e abra chamado para a manutenção elétrica.

Use cabo blindado entre inversor e motor, com a blindagem aterrada nas duas pontas, para reduzir interferência eletromagnética em sensores e redes.
