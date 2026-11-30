"""Setores ativos e consultas determinísticas ao histórico de chamados."""
import ferramentas as F


def test_setores_ativos_vem_da_configuracao():
    assert F.SETORES == F.CONFIG["setores_ativos"]
    assert set(F.CONFIG["setores_disponiveis"]) <= set(F.SETORES_TODOS)


def test_setor_valido_so_aceita_ativos():
    assert F.setor_valido("programacao") == "Programação"
    assert F.setor_valido(" PROJETOS ") == "Projetos"
    assert F.setor_valido("Financeiro") is None           # existe, mas ainda não está ativo no piloto
    assert F.setor_valido("setor que não existe") is None


def test_chamados_so_dos_setores_ativos():
    assert set(F.CHAMADOS_CSV["setor"]) <= set(F.SETORES)


def test_chamados_por_setor_somam_o_total():
    grupos = F.estatisticas("quantidade_chamados", "setor")["por_grupo"]
    assert sum(g["chamados"] for g in grupos) == len(F.CHAMADOS) == F.estatisticas("quantidade_chamados")["total_de_chamados"]


def test_filtro_por_setor():
    r = F.estatisticas("tempo_resolucao_min", "", "Projetos")
    esperado = F.CHAMADOS[F.CHAMADOS.setor == "Projetos"]["tempo_resolucao_min"]
    assert r["filtro_setor"] == "Projetos" and r["resumo"]["count"] == len(esperado)


def test_consulta_invalida_vira_erro():
    assert "erro" in F.estatisticas("salario_medio")
    assert "erro" in F.estatisticas("quantidade_chamados", "cpf")


def test_exemplos_so_dos_setores_ativos():
    assert set(F.EXEMPLOS) <= set(F.SETORES) and all(F.EXEMPLOS.values())
