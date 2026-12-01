"""
Importa agora as issues do GitHub configuradas em config/central.json (seção "github").

    python sincronizar_github.py              -> só o que é novo ou mudou desde a última vez
    python sincronizar_github.py --completo   -> reimporta TODAS as issues (use se alguma ficou de fora)

O servidor (python servir.py) já faz isso sozinho ao iniciar e a cada N horas; use este script para testar
a configuração ou para agendar fora do servidor (Agendador de Tarefas do Windows / cron).
Se der erro, ele mostra um DIAGNÓSTICO do token (sem mostrar o token).
"""
import logging
import os
import sys

from dotenv import load_dotenv

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(message)s")

import github_issues as G  # noqa: E402


def diagnostico(repo: str):
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    print("\n  Diagnóstico:")
    if not token:
        print("  - GITHUB_TOKEN não encontrado no .env (ou a linha está com # na frente).")
        print("    Repositório privado precisa do token. Veja o passo a passo no README (seção Issues do GitHub).")
        return
    tipo = "fine-grained" if token.startswith("github_pat_") else "clássico" if token.startswith("ghp_") else "desconhecido"
    print(f"  - GITHUB_TOKEN encontrado (tipo {tipo}, termina em …{token[-4:]}).")
    try:
        usuario, _ = G._get(f"{G.API}/user")
        print(f"  - O token é válido e pertence a: {usuario.get('login')}")
    except G.ErroGitHub as e:
        print(f"  - O GitHub recusou o token: {e}. Crie um token novo.")
        return
    dono = repo.split("/")[0]
    if usuario.get("login", "").casefold() != dono.casefold():
        print(f"  - Atenção: o repositório é de '{dono}', mas o token é de '{usuario.get('login')}'.")
        print(f"    No token fine-grained, o 'Resource owner' precisa ser '{dono}'.")
    try:
        G._get(f"{G.API}/repos/{repo}")
        print("  - O token enxerga o repositório. Falta a permissão de issues:")
        print("    edite o token e, em Permissions -> Repository permissions -> Issues, escolha Read-only.")
    except G.ErroGitHub:
        print(f"  - O token NÃO enxerga {repo}. Edite o token no GitHub e, em 'Repository access',")
        print(f"    escolha 'Only select repositories' e marque {repo.split('/')[1]}.")
        print("    Confira também se o nome do repositório em config/central.json está escrito certo.")


if __name__ == "__main__":
    repos = G.repositorios()
    if not repos:
        print("Nenhum repositório configurado (ou setor inativo) em config/central.json -> github -> repositorios.")
    completo = "--completo" in sys.argv
    for r in G.sincronizar(completo=completo):
        if "erro" in r:
            print(f"✗ {r['repo']}: {r['erro']}")
            diagnostico(r["repo"])
        else:
            modo = "importação completa" if r["completa"] else "só o que mudou"
            print(f"✓ {r['repo']} ({r['setor']}, {modo}): {r['novas']} nova(s), {r['atualizadas']} atualizada(s) "
                  f"— total no banco: {r['total_no_banco']} issue(s)")
            if r["total_no_banco"] == 0:
                print("  O token conectou, mas nenhuma issue veio. Confira se o token tem 'Issues: Read-only' e se o")
                print("  repositório tem issues (pull requests e issues com label 'confidencial' são ignorados).")
                diagnostico(r["repo"])
    print("\nSe o servidor estiver rodando, reinicie-o (Ctrl+C e python servir.py) para as issues entrarem na busca.")
