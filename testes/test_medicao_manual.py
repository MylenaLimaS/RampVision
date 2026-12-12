"""Testes da medição por linhas marcadas pelo usuário (ia/medicao_manual.py)."""

import unittest

from ia.medicao_manual import (
    ORIGEM_INFORMADA,
    ORIGEM_MARCACAO,
    Segmento,
    diferenca_angular,
    estimar_segmentos,
    medidas_para_rampa,
)

L, A = 1000, 800


def por_id(resultados, ident):
    return next(r for r in resultados if r.segmento.ident == ident)


class TestMedicaoManual(unittest.TestCase):
    def test_sem_referencia_nada_e_estimado(self):
        segs = [Segmento(1, "largura", (100, 500), (500, 500))]
        r = estimar_segmentos(segs, L, A)[0]
        self.assertIsNone(r.valor_cm)
        self.assertIn("pelo menos uma linha", r.observacao)
        self.assertTrue(all(m is None for m in medidas_para_rampa([r]).como_dicionario().values()))

    def test_proporcao_com_uma_referencia(self):
        # Degrau de 40 px = 18 cm -> escala 0,45 cm/px
        segs = [Segmento(1, "degrau", (500, 600), (500, 640), 18.0),
                Segmento(2, "altura_total", (510, 480), (510, 640)),     # 160 px vertical, perto
                Segmento(3, "largura", (300, 650), (700, 650))]          # 400 px horizontal
        res = estimar_segmentos(segs, L, A)
        self.assertEqual(por_id(res, 1).origem, ORIGEM_INFORMADA)
        altura = por_id(res, 2)
        self.assertAlmostEqual(altura.valor_cm, 72.0)
        self.assertEqual(altura.confianca, "baixa")          # pode incluir pisos em escorço
        self.assertIn("escorço", altura.observacao)
        self.assertEqual(altura.origem, ORIGEM_MARCACAO)
        largura = por_id(res, 3)
        self.assertAlmostEqual(largura.valor_cm, 180.0)
        self.assertEqual(largura.confianca, "baixa")                   # direção diferente
        self.assertIn("Direção diferente", largura.observacao)

    def test_escolhe_a_referencia_na_mesma_direcao(self):
        segs = [Segmento(1, "degrau", (500, 600), (500, 640), 18.0),          # vertical
                Segmento(2, "referencia", (300, 700), (500, 700), 60.0),      # lajota no chão
                Segmento(3, "comprimento", (320, 720), (720, 720))]           # 400 px no chão
        res = estimar_segmentos(segs, L, A)
        comprimento = por_id(res, 3)
        self.assertEqual(comprimento.referencia.ident, 2)
        self.assertAlmostEqual(comprimento.valor_cm, 120.0)
        self.assertEqual(comprimento.confianca, "média")

    def test_linha_distante_rebaixa_confianca(self):
        segs = [Segmento(1, "degrau", (50, 50), (50, 90), 18.0),
                Segmento(2, "degrau", (950, 700), (950, 740))]
        r = por_id(estimar_segmentos(segs, L, A), 2)
        self.assertEqual(r.confianca, "baixa")
        self.assertIn("longe da referência", r.observacao)

    def test_soma_dos_degraus_vira_altura(self):
        segs = [Segmento(1, "degrau", (500, 600), (500, 640), 18.0),
                Segmento(2, "degrau", (500, 560), (500, 600)),
                Segmento(3, "degrau", (500, 520), (500, 560))]
        medidas = medidas_para_rampa(estimar_segmentos(segs, L, A))
        self.assertAlmostEqual(medidas.altura.valor_cm, 54.0)
        self.assertEqual(medidas.altura.origem, ORIGEM_MARCACAO)
        self.assertIn("Soma", medidas.altura.observacao)
        self.assertIsNone(medidas.largura)
        self.assertTrue(any("largura" in a for a in medidas.avisos))

    def test_altura_total_informada_tem_prioridade(self):
        segs = [Segmento(1, "altura_total", (500, 480), (500, 640), 70.0),
                Segmento(2, "degrau", (520, 600), (520, 640))]
        medidas = medidas_para_rampa(estimar_segmentos(segs, L, A))
        self.assertEqual(medidas.altura.valor_cm, 70.0)
        self.assertEqual(medidas.altura.origem, ORIGEM_INFORMADA)

    def test_soma_dos_degraus_prevalece_sobre_altura_total_estimada(self):
        segs = [Segmento(1, "degrau", (500, 600), (500, 640), 18.0),
                Segmento(2, "degrau", (500, 520), (500, 560)),
                Segmento(3, "altura_total", (530, 400), (530, 640))]    # incluiria os pisos
        medidas = medidas_para_rampa(estimar_segmentos(segs, L, A))
        self.assertAlmostEqual(medidas.altura.valor_cm, 36.0)

    def test_geometria(self):
        s = Segmento(1, "largura", (0, 0), (30, 40))
        self.assertAlmostEqual(s.comprimento_px, 50.0)
        self.assertAlmostEqual(Segmento(2, "degrau", (0, 100), (0, 0)).angulo_graus, 90.0)
        self.assertAlmostEqual(diferenca_angular(5, 175), 10.0)
        self.assertAlmostEqual(diferenca_angular(0, 90), 90.0)


if __name__ == "__main__":
    unittest.main()
