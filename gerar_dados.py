"""
ETAPA 2 — Gera o dataset de MANUTENÇÃO PREDITIVA de uma fresadora CNC (dados sintéticos).

Por que sintético? Ainda não temos os dados reais da fábrica. Para aprender (e depois trocar),
reproduzimos as REGRAS FÍSICAS do dataset público "AI4I 2020 Predictive Maintenance"
(UCI, Matzka 2020), que também é sintético e foi feito para refletir máquinas reais.

Quando houver dados reais (CLP/SCADA/MES), basta gerar um CSV com as MESMAS colunas abaixo
e rodar  python treinar.py  de novo.

Colunas (formato LEGÍVEL: unidades de engenharia, sem codificar texto):
  tipo_produto      L (baixa qualidade, 50%), M (média, 30%), H (alta, 20%)
  temp_ar_c         temperatura do ar ambiente [°C]
  temp_processo_c   temperatura do processo / cabeçote [°C]
  rotacao_rpm       rotação do fuso [rpm]
  torque_nm         torque no fuso [N·m]
  desgaste_min      tempo de uso da ferramenta de corte [min]
  falha             "sim" / "nao"  (ALVO do modelo)
  modo_falha        nenhuma | desgaste_ferramenta | dissipacao_calor | potencia | sobrecarga | aleatoria

Modos de falha (regras do AI4I, que o código de diagnóstico também usa — ver ferramentas.py):
  desgaste_ferramenta: a ferramenta falha ao atingir entre 200 e 240 min de uso
  dissipacao_calor:    (temp_processo - temp_ar) < 8,6 °C  E  rotação < 1380 rpm
  potencia:            potência mecânica < 3500 W ou > 9000 W   (P = torque × rotação × 2π/60)
  sobrecarga:          desgaste × torque > 11000 (L), 12000 (M) ou 13000 (H) min·N·m
  aleatoria:           0,1% de chance em qualquer ciclo

    python gerar_dados.py      -> dados/dataset_legivel.csv  (semente fixa: sempre o mesmo arquivo)
"""
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).parent
N = 10_000
SEMENTE = 42
LIMITE_SOBRECARGA = {"L": 11_000, "M": 12_000, "H": 13_000}
DESGASTE_POR_CICLO = {"L": 2, "M": 3, "H": 5}          # minutos que cada produto acrescenta à ferramenta


def _passeio_aleatorio(rng, n, desvio):
    """Temperatura muda devagar ao longo do turno: passeio aleatório normalizado."""
    passos = rng.normal(0, 1, n).cumsum()
    passos = (passos - passos.mean()) / passos.std()
    return passos * desvio


def gerar(n: int = N, semente: int = SEMENTE) -> pd.DataFrame:
    rng = np.random.default_rng(semente)
    tipo = rng.choice(["L", "M", "H"], size=n, p=[0.5, 0.3, 0.2])

    temp_ar_k = 300 + _passeio_aleatorio(rng, n, 2.0)
    temp_proc_k = temp_ar_k + 10 + _passeio_aleatorio(rng, n, 1.0)

    torque = np.clip(rng.normal(40, 10, n), 3.8, 76.6)
    potencia_alvo = rng.normal(6400, 900, n)                       # W
    rotacao = np.clip(potencia_alvo * 60 / (2 * np.pi * torque), 1168, 2886).round()

    # desgaste acumulado: cresce a cada ciclo e zera quando a ferramenta é trocada
    desgaste = np.zeros(n)
    falha_desgaste = np.zeros(n, dtype=bool)
    atual, troca_em = 0.0, rng.uniform(200, 240)
    for i in range(n):
        atual += DESGASTE_POR_CICLO[tipo[i]] * rng.uniform(0.5, 1.5)
        if atual >= troca_em:
            atual = min(atual, 253)
            falha_desgaste[i] = rng.uniform() < 0.57                # ~57% quebra; o resto é troca preventiva
            desgaste[i] = round(atual)
            atual, troca_em = 0.0, rng.uniform(200, 240)
            continue
        desgaste[i] = round(atual)

    potencia = torque * rotacao * 2 * np.pi / 60
    dif_temp = temp_proc_k - temp_ar_k
    limite = np.vectorize(LIMITE_SOBRECARGA.get)(tipo)
    modos = {
        "desgaste_ferramenta": falha_desgaste,
        "dissipacao_calor": (dif_temp < 8.6) & (rotacao < 1380),
        "potencia": (potencia < 3500) | (potencia > 9000),
        "sobrecarga": desgaste * torque > limite,
        "aleatoria": rng.uniform(size=n) < 0.001,
    }
    modo = np.full(n, "nenhuma", dtype=object)
    for nome, mascara in modos.items():                             # se houver 2 modos, fica o 1º
        modo[(modo == "nenhuma") & mascara] = nome

    return pd.DataFrame({
        "tipo_produto": tipo,
        "temp_ar_c": (temp_ar_k - 273.15).round(1),
        "temp_processo_c": (temp_proc_k - 273.15).round(1),
        "rotacao_rpm": rotacao.astype(int),
        "torque_nm": torque.round(1),
        "desgaste_min": desgaste.astype(int),
        "falha": np.where(modo != "nenhuma", "sim", "nao"),
        "modo_falha": modo,
    })


if __name__ == "__main__":
    df = gerar()
    (BASE / "dados").mkdir(exist_ok=True)
    df.to_csv(BASE / "dados" / "dataset_legivel.csv", index=False)
    print(df.head(), "\n")
    print(df["falha"].value_counts().to_dict(), df["modo_falha"].value_counts().to_dict())
    print(df.describe().round(2))
