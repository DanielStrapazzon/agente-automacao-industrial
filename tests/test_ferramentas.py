"""Consultas determinísticas ao histórico de chamados."""
import ferramentas as F


def test_setor_valido_aceita_variacoes():
    assert F.setor_valido("ti") == "TI / Suporte"
    assert F.setor_valido("compras") == "Administrativo / Compras"
    assert F.setor_valido("programacao") == "Programação"
    assert F.setor_valido("setor que não existe") is None


def test_total_de_chamados_bate_com_o_csv():
    assert F.estatisticas("quantidade_chamados")["total_de_chamados"] == len(F.CHAMADOS)


def test_chamados_por_setor_somam_o_total():
    grupos = F.estatisticas("quantidade_chamados", "setor")["por_grupo"]
    assert sum(g["chamados"] for g in grupos) == len(F.CHAMADOS)


def test_filtro_por_setor():
    r = F.estatisticas("tempo_resolucao_min", "", "Financeiro")
    esperado = F.CHAMADOS[F.CHAMADOS.setor == "Financeiro"]["tempo_resolucao_min"]
    assert r["filtro_setor"] == "Financeiro" and r["resumo"]["count"] == len(esperado)


def test_consulta_invalida_vira_erro():
    assert "erro" in F.estatisticas("salario_medio")
    assert "erro" in F.estatisticas("quantidade_chamados", "cpf")


def test_fatos_sao_texto_com_fonte():
    fatos = F.fatos_dos_chamados()
    assert fatos and all(f["fonte"] and str(len(F.CHAMADOS)) in fatos[0]["texto"] for f in fatos[:1])
