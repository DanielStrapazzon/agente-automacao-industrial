"""
ETAPA 3 — Treina o classificador de FALHA da máquina (manutenção preditiva).

    python treinar.py        (gera dados/ se não existir; salva modelo/ e reports/treinamento/)

O que este script ensina:
  1. Pipeline = engenharia de variáveis + pré-processamento + modelo, tudo num .joblib só.
     O modelo salvo aceita os dados LEGÍVEIS (°C, rpm, N·m, "L"/"M"/"H").
  2. Dados DESBALANCEADOS (~3% de falhas): acurácia engana (um modelo que sempre diz "não falha"
     acerta 97%). Por isso escolhemos o modelo pelo F1 da classe "sim" e olhamos recall/precisão.
  3. Comparação justa: 3 algoritmos, mesma divisão treino/teste, validação cruzada estratificada.
  4. Rede de segurança: amostra_conferencia.json (5 entradas + previsão no treino) para conferir
     a ponte legível -> modelo quando o app iniciar.
"""
import json
import warnings
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, precision_score,
                             recall_score)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, OneHotEncoder, StandardScaler

from engenharia import DERIVADAS, ENTRADAS_NUMERICAS, adicionar_variaveis

warnings.filterwarnings("ignore", category=UserWarning)
BASE = Path(__file__).parent
ALVO, POSITIVA = "falha", "sim"
CATEGORICAS = ["tipo_produto"]
SEMENTE = 42

arquivo = BASE / "dados" / "dataset_legivel.csv"
if not arquivo.exists():
    from gerar_dados import gerar
    arquivo.parent.mkdir(exist_ok=True)
    gerar().to_csv(arquivo, index=False)
df = pd.read_csv(arquivo)

X = df[ENTRADAS_NUMERICAS + CATEGORICAS]
y = df[ALVO]
X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=SEMENTE, stratify=y)


def montar(modelo) -> Pipeline:
    prep = ColumnTransformer([
        ("num", StandardScaler(), ENTRADAS_NUMERICAS + DERIVADAS),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAS),
    ])
    return Pipeline([
        ("engenharia", FunctionTransformer(adicionar_variaveis)),
        ("prep", prep),
        ("modelo", modelo),
    ])


CANDIDATOS = {
    "Regressão Logística": (LogisticRegression(max_iter=2000, class_weight="balanced"),
                            {"modelo__C": [0.1, 1, 10]}),
    "Random Forest": (RandomForestClassifier(random_state=SEMENTE, class_weight="balanced_subsample", n_jobs=-1),
                      {"modelo__n_estimators": [200], "modelo__max_depth": [8, None],
                       "modelo__min_samples_leaf": [1, 3]}),
    "Gradient Boosting": (HistGradientBoostingClassifier(random_state=SEMENTE, class_weight="balanced"),
                          {"modelo__learning_rate": [0.05, 0.1], "modelo__max_depth": [3, None]}),
}

cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEMENTE)
resultados, melhores = [], {}
for nome, (modelo, grade) in CANDIDATOS.items():
    busca = GridSearchCV(montar(modelo), grade, cv=cv, n_jobs=-1,
                         scoring=sklearn.metrics.make_scorer(f1_score, pos_label=POSITIVA))
    busca.fit(X_tr, y_tr)
    prev = busca.best_estimator_.predict(X_te)
    linha = {
        "modelo": nome,
        "f1_cv": round(float(busca.best_score_), 3),
        "acuracia_teste": round(float(accuracy_score(y_te, prev)), 3),
        "precisao_teste": round(float(precision_score(y_te, prev, pos_label=POSITIVA)), 3),
        "recall_teste": round(float(recall_score(y_te, prev, pos_label=POSITIVA)), 3),
        "f1_teste": round(float(f1_score(y_te, prev, pos_label=POSITIVA)), 3),
        "parametros": {k.replace("modelo__", ""): v for k, v in busca.best_params_.items()},
    }
    resultados.append(linha)
    melhores[nome] = busca.best_estimator_
    print(f"{nome:22s} F1(cv)={linha['f1_cv']}  F1(teste)={linha['f1_teste']}  "
          f"recall={linha['recall_teste']}  precisão={linha['precisao_teste']}")

# escolhemos pelo F1 da validação cruzada (o teste fica só para reportar, sem "espiar")
vencedor = max(resultados, key=lambda r: r["f1_cv"])
MODELO_FINAL = melhores[vencedor["modelo"]]
prev = MODELO_FINAL.predict(X_te)
vn, fp, fn, vp = confusion_matrix(y_te, prev, labels=["nao", "sim"]).ravel()

(BASE / "modelo").mkdir(exist_ok=True)
joblib.dump(MODELO_FINAL, BASE / "modelo" / "modelo.joblib")

importancias = {}
if hasattr(MODELO_FINAL.named_steps["modelo"], "feature_importances_"):
    nomes = MODELO_FINAL.named_steps["prep"].get_feature_names_out()
    valores = MODELO_FINAL.named_steps["modelo"].feature_importances_
    importancias = {n.split("__")[-1]: round(float(v), 3)
                    for n, v in sorted(zip(nomes, valores), key=lambda t: -t[1])}

metricas = {
    "modelo": f"{vencedor['modelo']} {vencedor['parametros']}",
    "acuracia_teste": vencedor["acuracia_teste"],
    "f1_teste": vencedor["f1_teste"],
    "precisao_teste": vencedor["precisao_teste"],
    "recall_teste": vencedor["recall_teste"],
    "matriz_confusao_teste": {"verdadeiro_negativo": int(vn), "falso_positivo": int(fp),
                              "falso_negativo": int(fn), "verdadeiro_positivo": int(vp)},
    "registros_treino": int(len(X_tr)), "registros_teste": int(len(X_te)),
    "importancia_variaveis": importancias,
    "sklearn_version": sklearn.__version__,
}
(BASE / "modelo" / "metricas.json").write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8")

# amostra para conferir a PONTE (inclui falhas, para testar as duas classes)
amostra_X = pd.concat([X_te[y_te == "sim"].head(2), X_te[y_te == "nao"].head(3)])
amostra = [{"entrada": {k: (v.item() if hasattr(v, "item") else v) for k, v in linha.items()},
            "previsao_no_treino": str(p)}
           for (_, linha), p in zip(amostra_X.iterrows(), MODELO_FINAL.predict(amostra_X))]
(BASE / "modelo" / "amostra_conferencia.json").write_text(json.dumps(amostra, ensure_ascii=False, indent=1),
                                                         encoding="utf-8")

relatorio = BASE / "reports" / "treinamento"
relatorio.mkdir(parents=True, exist_ok=True)
pd.DataFrame(resultados).to_csv(relatorio / "comparacao_modelos.csv", index=False)
print("\nVENCEDOR:", metricas["modelo"])
print(json.dumps({k: v for k, v in metricas.items() if k != "importancia_variaveis"}, ensure_ascii=False, indent=1))
print("Importância:", importancias)
