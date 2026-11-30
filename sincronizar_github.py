"""
Importa agora as issues do GitHub configuradas em config/central.json (seção "github").

    python sincronizar_github.py

O servidor (python servir.py) já faz isso sozinho ao iniciar e a cada N horas; use este script para testar
a configuração ou para agendar fora do servidor (Agendador de Tarefas do Windows / cron).
Se o servidor estiver rodando, ele pega as issues novas na próxima reindexação (ou use o botão na Curadoria).
"""
import logging

from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(message)s")

import github_issues  # noqa: E402

if __name__ == "__main__":
    repos = github_issues.repositorios()
    if not repos:
        print("Nenhum repositório configurado (ou setor inativo) em config/central.json -> github -> repositorios.")
    for r in github_issues.sincronizar():
        if "erro" in r:
            print(f"✗ {r['repo']}: {r['erro']}")
        else:
            print(f"✓ {r['repo']} ({r['setor']}): {r['novas']} nova(s), {r['atualizadas']} atualizada(s)")
