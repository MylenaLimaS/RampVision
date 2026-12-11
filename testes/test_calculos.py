"""Testes das fórmulas, da formatação e da validação de entrada."""

import math
import unittest

from calculos.formatacao import (
    formatar_cm,
    formatar_m,
    formatar_numero,
    formatar_percentual,
    formatar_proporcao,
)
from calculos.inclinacao import (
    calcular_angulo_graus,
    calcular_comprimento_inclinado,
    calcular_comprimento_necessario,
    calcular_diferenca_espaco,
    calcular_inclinacao,
    calcular_numero_segmentos,
)
from calculos.validacao import (
    CAMPO_ALTURA,
    CAMPO_COMPRIMENTO,
    CAMPO_DESCRICAO,
    CAMPO_LARGURA,
    ErrosValidacao,
    converter_numero,
    validar_entrada,
)


class TestFormulas(unittest.TestCase):
    def test_inclinacao_casos_do_enunciado(self):
        # i = h / c x 100
        self.assertAlmostEqual(calcular_inclinacao(15, 200), 7.5)
        self.assertAlmostEqual(calcular_inclinacao(20, 100), 20.0)
        self.assertAlmostEqual(calcular_inclinacao(10, 300), 10 / 3)
        self.assertAlmostEqual(calcular_inclinacao(30, 150), 20.0)

    def test_comprimento_necessario(self):
        # c = h x 100 / i  -> 15 cm a 1:12 exige 180 cm
        self.assertAlmostEqual(calcular_comprimento_necessario(15, 100 / 12), 180.0)
        self.assertAlmostEqual(calcular_comprimento_necessario(20, 100 / 12), 240.0)
        self.assertAlmostEqual(calcular_comprimento_necessario(10, 5), 200.0)

    def test_formulas_sao_inversas(self):
        i = calcular_inclinacao(37.5, 410)
        self.assertAlmostEqual(calcular_comprimento_necessario(37.5, i), 410)

    def test_comprimento_inclinado_pitagoras(self):
        self.assertAlmostEqual(calcular_comprimento_inclinado(30, 40), 50.0)
        self.assertAlmostEqual(calcular_comprimento_inclinado(15, 180), math.sqrt(15 ** 2 + 180 ** 2))

    def test_angulo(self):
        self.assertAlmostEqual(calcular_angulo_graus(100), 45.0)
        self.assertAlmostEqual(calcular_angulo_graus(100 / 12), math.degrees(math.atan(1 / 12)))
        self.assertAlmostEqual(calcular_angulo_graus(0), 0.0)

    def test_espaco_zero_ou_negativo_e_rejeitado(self):
        with self.assertRaises(ValueError):
            calcular_inclinacao(15, 0)
        with self.assertRaises(ValueError):
            calcular_inclinacao(15, -10)
        with self.assertRaises(ValueError):
            calcular_inclinacao(0, 100)
        with self.assertRaises(ValueError):
            calcular_comprimento_necessario(15, 0)

    def test_numero_segmentos(self):
        self.assertEqual(calcular_numero_segmentos(15, 80), 1)
        self.assertEqual(calcular_numero_segmentos(80, 80), 1)
        self.assertEqual(calcular_numero_segmentos(80.01, 80), 2)
        self.assertEqual(calcular_numero_segmentos(160, 80), 2)
        self.assertEqual(calcular_numero_segmentos(100, 80), 2)

    def test_diferenca(self):
        self.assertAlmostEqual(calcular_diferenca_espaco(200, 180), 20)
        self.assertAlmostEqual(calcular_diferenca_espaco(100, 240), -140)


class TestFormatacao(unittest.TestCase):
    def test_numeros_com_virgula(self):
        self.assertEqual(formatar_numero(8.3333), "8,33")
        self.assertEqual(formatar_cm(180), "180,0 cm")
        self.assertEqual(formatar_m(120), "1,20 m")
        self.assertEqual(formatar_percentual(7.5), "7,50%")
        self.assertEqual(formatar_numero(-0.0001), "0,00")

    def test_proporcao(self):
        self.assertEqual(formatar_proporcao(100 / 12), "1:12")
        self.assertEqual(formatar_proporcao(8.33), "1:12")
        self.assertEqual(formatar_proporcao(5), "1:20")
        self.assertEqual(formatar_proporcao(7.5), "1:13,3")
        with self.assertRaises(ValueError):
            formatar_proporcao(0)


class TestValidacao(unittest.TestCase):
    def test_entrada_valida_aceita_virgula(self):
        dados = validar_entrada("  Entrada   principal ", "15,5", "200", "150.0", True)
        self.assertEqual(dados.descricao, "Entrada principal")
        self.assertAlmostEqual(dados.altura_cm, 15.5)
        self.assertAlmostEqual(dados.comprimento_disponivel_cm, 200)
        self.assertAlmostEqual(dados.largura_disponivel_cm, 150)
        self.assertTrue(dados.reforma)

    def test_campos_vazios(self):
        with self.assertRaises(ErrosValidacao) as ctx:
            validar_entrada("", "", "", "")
        self.assertEqual(set(ctx.exception.campos()),
                         {CAMPO_DESCRICAO, CAMPO_ALTURA, CAMPO_COMPRIMENTO, CAMPO_LARGURA})

    def test_espaco_disponivel_igual_a_zero(self):
        with self.assertRaises(ErrosValidacao) as ctx:
            validar_entrada("Local", "15", "0", "150")
        self.assertEqual(ctx.exception.campos(), [CAMPO_COMPRIMENTO])
        self.assertIn("maior que zero", str(ctx.exception))

    def test_valores_invalidos(self):
        casos = ["-5", "abc", "1,2,3", "1.234,5", "nan", "inf", "15cm"]
        for texto in casos:
            with self.subTest(texto=texto):
                with self.assertRaises(ValueError):
                    converter_numero(texto, "Altura", 1000)

    def test_mensagens_especificas(self):
        with self.assertRaisesRegex(ValueError, "negativo"):
            converter_numero("-5", "Altura", 1000)
        with self.assertRaisesRegex(ValueError, "digite um número"):
            converter_numero("abc", "Altura", 1000)
        with self.assertRaisesRegex(ValueError, "limite"):
            converter_numero("5000", "Altura", 1000)

    def test_descricao_longa(self):
        with self.assertRaises(ErrosValidacao):
            validar_entrada("x" * 81, "15", "200", "150")


if __name__ == "__main__":
    unittest.main()
