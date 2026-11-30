---
titulo: Modelo de previsão de falha e dataset de manutenção preditiva
setor: Geral
nivel_acesso: interno_geral
---
# O dataset de manutenção preditiva

O dataset tem um registro por ciclo de usinagem da fresadora FR-02, com as colunas: tipo de produto (L, M ou H), temperatura do ar em °C, temperatura do processo em °C, rotação em rpm, torque em N·m, desgaste da ferramenta em minutos, se houve falha (sim ou não) e o modo da falha.

Os dados foram gerados com as mesmas regras físicas do dataset público AI4I 2020 Predictive Maintenance (UCI), que também é sintético. Servem para desenvolver e testar o agente até que os dados reais do CLP e do SCADA estejam disponíveis.

As falhas são raras: a grande maioria dos ciclos não tem falha. Por isso, a acurácia sozinha engana: um modelo que sempre responde "não vai falhar" já teria acurácia alta. As métricas que importam são o recall (quantas falhas reais o modelo pega), a precisão (quantos alarmes do modelo eram falhas de verdade) e o F1, que combina as duas.

# Como o modelo foi escolhido

Foram comparados três algoritmos com a mesma divisão de treino e teste (80% e 20%, estratificada): Regressão Logística, Random Forest e Gradient Boosting. Cada um teve os hiperparâmetros ajustados por validação cruzada de 5 partes, usando o F1 da classe falha.

O Random Forest venceu porque as regras de falha são limiares (por exemplo, desgaste acima de 200 minutos ou potência acima de 9000 W), e árvores de decisão representam limiares muito bem. A Regressão Logística ficou bem atrás porque traça uma fronteira linear.

O modelo usa variáveis de engenharia calculadas dentro do Pipeline: potência mecânica (torque × rotação × 2π / 60), diferença de temperatura (processo menos ar) e desgaste × torque. Essas variáveis traduzem a física das falhas em números que o modelo aprende com facilidade.

# Limitações do modelo

O modelo prevê se o ciclo tem falha, mas não garante: é uma estimativa estatística. Falsos negativos (falhas não previstas) ainda acontecem, então o modelo não substitui a manutenção preventiva nem a inspeção.

Falhas aleatórias (cerca de 0,1% dos ciclos) não têm relação com os sinais medidos e não podem ser previstas por nenhum modelo.

Os casos semelhantes mostrados para validar uma previsão vêm do mesmo dataset usado no treino. A comparação é indicativa, não uma prova independente.

Valores fora da faixa vista no treino (por exemplo, rotação acima da máxima registrada) geram uma extrapolação: o modelo responde, mas com um alerta, porque nunca viu casos parecidos.

O modelo foi treinado com dados sintéticos. Antes de usar em decisões reais, ele precisa ser retreinado e validado com os dados históricos reais da máquina.

# Como o agente aprende com o uso

A LLM (Gemini ou Claude) não é retreinada com as conversas. O conhecimento novo entra de duas formas: pela base de conhecimento (manuais, chamados e respostas validadas por supervisores, com efeito imediato) e pelo retreino periódico do modelo de falha com dados novos.

Somente respostas validadas por um supervisor do setor passam a ser usadas como fonte. Respostas sem validação ficam registradas no histórico, mas não são reaproveitadas.
