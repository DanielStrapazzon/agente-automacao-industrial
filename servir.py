"""
Servidor para a REDE INTERNA da empresa (funciona em Windows e Linux).

    python servir.py                 -> atende todos os PCs da rede na porta 5000
    python servir.py --porta 8080    -> outra porta

Nos outros computadores, abra no navegador:  http://IP-DESTE-COMPUTADOR:5000
(o IP aparece na tela ao iniciar). No Render, use o gunicorn (veja o README).
"""
import argparse
import socket

from waitress import serve

import agente
import github_issues
from app import app, resumo_curadoria


def _ip_local() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))           # não envia nada: só descobre a interface de rede
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Central de Conhecimento - servidor da rede interna")
    parser.add_argument("--porta", type=int, default=5000)
    args = parser.parse_args()
    print(f"\n  Central de Conhecimento no ar.\n"
          f"  Neste computador:   http://localhost:{args.porta}\n"
          f"  Nos outros PCs:     http://{_ip_local()}:{args.porta}\n"
          f"  {resumo_curadoria()}\n"
          f"  (Ctrl+C para parar)\n")
    if github_issues.iniciar_agendador(agente.atualizar_base_validada):
        print(f"  Issues do GitHub: {len(github_issues.repositorios())} repositório(s), "
              f"sincronização a cada {github_issues.INTERVALO_HORAS:g} h\n")
    serve(app, host="0.0.0.0", port=args.porta, threads=8)
