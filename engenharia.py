"""
Variáveis de ENGENHARIA (feature engineering) usadas DENTRO do Pipeline do modelo.

Por que um arquivo separado? O joblib salva uma REFERÊNCIA a esta função ("engenharia.adicionar_variaveis"),
não o código dela. Quem carregar o modelo (ferramentas.py, o servidor no Render) precisa conseguir
importar este módulo. Se a função estivesse dentro do treinar.py, o servidor teria de importar o script de treino.

As variáveis traduzem a FÍSICA da máquina em números que o modelo aprende com facilidade:
  potencia_w        = torque × rotação × 2π/60        (falha de potência: < 3500 W ou > 9000 W)
  dif_temp_c        = temp_processo − temp_ar         (dissipação de calor ruim: < 8,6 °C com rotação baixa)
  desgaste_x_torque = desgaste × torque               (sobrecarga: > 11000 a 13000, conforme o produto)
"""
import math

import pandas as pd

ENTRADAS_NUMERICAS = ["temp_ar_c", "temp_processo_c", "rotacao_rpm", "torque_nm", "desgaste_min"]
DERIVADAS = ["potencia_w", "dif_temp_c", "desgaste_x_torque"]


def adicionar_variaveis(X: pd.DataFrame) -> pd.DataFrame:
    X = X.copy()
    X["potencia_w"] = X["torque_nm"] * X["rotacao_rpm"] * 2 * math.pi / 60
    X["dif_temp_c"] = X["temp_processo_c"] - X["temp_ar_c"]
    X["desgaste_x_torque"] = X["desgaste_min"] * X["torque_nm"]
    return X
