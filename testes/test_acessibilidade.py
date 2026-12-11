"""Testes dos critérios da NBR 9050 implementados e da simulação completa."""

import unittest

from calculos.acessibilidade import (
    STATUS_ATENCAO,
    STATUS_ATENDE,
    STATUS_INFO,
    STATUS_NAO_ATENDE,
    avaliar_largura,
    classificar_inclinacao,
    dimensionar_rampa,
    inclinacao_mais_suave_que_cabe,
    opcoes_referencia,
    solucao_menor_comprimento,
)
from calculos.simulacao import executar_simulacao
from calculos.validacao import validar_entrada


def simular(h, c, largura=150, reforma=False, referencia=None):
    dados = validar_entrada("Teste", str(h), str(c), str(largura), reforma)
    return executar_simulacao(dados, referencia)


def status_por_titulo(resultado):
    return {criterio.titulo: criterio.status for criterio in resultado.criterios}


class TestClassificacao(unittest.TestCase):
    def test_limites_da_tabela_4(self):
        casos = [
            (4.99, "piso", None),
            (5.0, "faixa", "T4-a"),
            (5.01, "faixa", "T4-b"),
            (6.25, "faixa", "T4-b"),
            (6.26, "faixa", "T4-c"),
            (100 / 12, "faixa", "T4-c"),   # exatamente 1:12 não pode ser reprovado
        ]
        for i, situacao, codigo in casos:
            with self.subTest(i=i):
                c = classificar_inclinacao(i, reforma=False)
                self.assertEqual(c.situacao, situacao)
                self.assertEqual(c.faixa.codigo if c.faixa else None, codigo)

    def test_tabela_5_so_em_reforma(self):
        self.assertEqual(classificar_inclinacao(9.0, False).situacao, "somente_reforma")
        self.assertEqual(classificar_inclinacao(9.0, True).faixa.codigo, "T5-a")
        self.assertEqual(classificar_inclinacao(12.5, True).faixa.codigo, "T5-b")
        self.assertEqual(classificar_inclinacao(12.6, True).situacao, "acima_do_limite")
        self.assertEqual(classificar_inclinacao(20.0, False).situacao, "acima_do_limite")

    def test_opcoes_de_referencia(self):
        self.assertEqual(len(opcoes_referencia(False)), 4)
        self.assertEqual(len(opcoes_referencia(True)), 6)


class TestDimensionamento(unittest.TestCase):
    def test_segmentos_e_patamares(self):
        d = dimensionar_rampa(100, 100 / 12, classificar_inclinacao(100 / 12, False).faixa)
        self.assertEqual(d.numero_segmentos, 2)
        self.assertAlmostEqual(d.desnivel_segmento_cm, 50)
        self.assertAlmostEqual(d.comprimento_segmento_cm, 600)
        self.assertEqual(d.numero_patamares_intermediarios, 1)
        self.assertAlmostEqual(d.comprimento_total_cm, 2 * 600 + 120)

    def test_menor_comprimento(self):
        self.assertAlmostEqual(solucao_menor_comprimento(15, False).comprimento_total_cm, 180)
        # Em reforma, 20 cm a 10% (Tabela 5) ocupa 200 cm
        self.assertAlmostEqual(solucao_menor_comprimento(20, True).comprimento_total_cm, 200)
        # 1300 cm a 8,33% exigiria 17 segmentos (> 15): passa para 6,25%
        d = solucao_menor_comprimento(1300, False)
        self.assertAlmostEqual(d.inclinacao, 6.25)
        self.assertEqual(d.numero_segmentos, 13)

    def test_mais_suave_que_cabe(self):
        self.assertAlmostEqual(inclinacao_mais_suave_que_cabe(10, 300, False).inclinacao, 10 / 3)
        self.assertAlmostEqual(inclinacao_mais_suave_que_cabe(15, 200, False).inclinacao, 7.5)
        self.assertIsNone(inclinacao_mais_suave_que_cabe(30, 150, False))

    def test_largura(self):
        d = dimensionar_rampa(15, 100 / 12, classificar_inclinacao(100 / 12, False).faixa)
        self.assertEqual(avaliar_largura(150, False, d).status, STATUS_ATENDE)
        self.assertEqual(avaliar_largura(120, False, d).status, STATUS_ATENDE)
        self.assertEqual(avaliar_largura(100, False, d).status, STATUS_NAO_ATENDE)
        self.assertEqual(avaliar_largura(100, True, d).status, STATUS_ATENCAO)
        self.assertEqual(avaliar_largura(80, True, d).status, STATUS_NAO_ATENDE)
        longo = dimensionar_rampa(40, 100 / 12, classificar_inclinacao(100 / 12, False).faixa)
        self.assertEqual(avaliar_largura(100, True, longo).status, STATUS_NAO_ATENDE)


class TestSimulacaoCasosDoEnunciado(unittest.TestCase):
    def test_h15_c200(self):
        r = simular(15, 200)
        self.assertAlmostEqual(r.inclinacao_calculada, 7.5)
        self.assertAlmostEqual(r.dimensionamento.comprimento_total_cm, 180)
        self.assertAlmostEqual(r.diferenca_espaco_cm, 20)
        self.assertTrue(r.espaco_suficiente)
        s = status_por_titulo(r)
        self.assertEqual(s["Espaço longitudinal disponível"], STATUS_ATENDE)
        self.assertEqual(s["Inclinação se a rampa ocupar todo o espaço disponível"], STATUS_ATENDE)
        self.assertEqual(s["Patamar de início (mín. 1,20 m)"], STATUS_ATENCAO)

    def test_h20_c100(self):
        r = simular(20, 100)
        self.assertAlmostEqual(r.inclinacao_calculada, 20)
        self.assertAlmostEqual(r.dimensionamento.comprimento_total_cm, 240)
        self.assertAlmostEqual(r.diferenca_espaco_cm, -140)
        self.assertFalse(r.espaco_suficiente)
        s = status_por_titulo(r)
        self.assertEqual(s["Inclinação se a rampa ocupar todo o espaço disponível"], STATUS_NAO_ATENDE)
        self.assertEqual(s["Espaço longitudinal disponível"], STATUS_NAO_ATENDE)

    def test_h10_c300(self):
        r = simular(10, 300)
        self.assertAlmostEqual(r.inclinacao_calculada, 10 / 3)
        self.assertAlmostEqual(r.dimensionamento.comprimento_total_cm, 120)
        self.assertAlmostEqual(r.diferenca_espaco_cm, 180)
        s = status_por_titulo(r)
        self.assertEqual(s["Inclinação se a rampa ocupar todo o espaço disponível"], STATUS_ATENDE)
        self.assertEqual(s["Patamar de início (mín. 1,20 m)"], STATUS_ATENDE)

    def test_h30_c150(self):
        r = simular(30, 150)
        self.assertAlmostEqual(r.inclinacao_calculada, 20)
        self.assertAlmostEqual(r.dimensionamento.comprimento_total_cm, 360)
        self.assertAlmostEqual(r.diferenca_espaco_cm, -210)
        self.assertFalse(r.espaco_suficiente)

    def test_referencia_escolhida(self):
        r = simular(15, 200, referencia=5.0)
        self.assertAlmostEqual(r.dimensionamento.comprimento_total_cm, 300)
        self.assertFalse(r.espaco_suficiente)

    def test_referencia_de_reforma_sem_reforma_e_reprovada(self):
        r = simular(10, 200, referencia=10.0)
        self.assertEqual(status_por_titulo(r)["Inclinação de referência adotada"], STATUS_NAO_ATENDE)

    def test_desnivel_pequeno_gera_observacao(self):
        r = simular(1.5, 100)
        self.assertEqual(r.criterios[-1].status, STATUS_INFO)

    def test_sempre_ha_aviso_e_itens_nao_avaliados(self):
        r = simular(15, 200)
        self.assertTrue(any("profissional habilitado" in s for s in r.sugestoes))
        self.assertTrue(any("Corrimãos" in item for item in r.nao_avaliados))


if __name__ == "__main__":
    unittest.main()
