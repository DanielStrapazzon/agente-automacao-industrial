---
titulo: Guia de redes e protocolos industriais
setor: Automação
nivel_acesso: interno_geral
---
# Modbus RTU e RS-485

Modbus RTU trabalha sobre RS-485, em barramento com um mestre e vários escravos, cada um com um endereço de 1 a 247. Os parâmetros que precisam ser iguais em todos os dispositivos são: velocidade (baud rate), paridade, bits de dados e bits de parada.

A rede RS-485 precisa de resistores de terminação de 120 Ω somente nas duas extremidades do barramento. Terminação faltando ou sobrando causa erros intermitentes de comunicação.

Na RS-485 use cabo de par trançado blindado, ligação em barramento (sem derivações em estrela) e aterramento da blindagem em um único ponto.

# Modbus TCP

Modbus TCP leva o mesmo protocolo sobre Ethernet, usando a porta TCP 502. Cada dispositivo precisa de IP próprio na mesma sub-rede do CLP ou de uma rota configurada.

# Profinet e EtherNet/IP

Profinet e EtherNet/IP são redes de campo baseadas em Ethernet, usadas para E/S remotas, inversores e IHMs com tempo de atualização de poucos milissegundos.

No Profinet, cada dispositivo é identificado pelo nome do dispositivo (device name), não apenas pelo IP. Ao trocar um equipamento, é preciso atribuir o mesmo nome ao novo dispositivo.

# Diagnóstico de falha de comunicação

Passo a passo para falha de comunicação: verificar LEDs de link nas portas, conferir cabos e conectores, testar a comunicação com ping (redes Ethernet), conferir endereço e parâmetros, verificar terminação (RS-485) e olhar o diagnóstico de rede no CLP.

Interferência de inversores é uma causa frequente de falhas intermitentes. Separe cabos de rede dos cabos de potência e use canaletas distintas.

# IO-Link

IO-Link é uma comunicação ponto a ponto entre um mestre e um sensor ou atuador inteligente, usando o cabo padrão de três fios. Permite parametrizar o sensor pelo CLP e ler diagnóstico, como sujeira na lente ou temperatura interna.
