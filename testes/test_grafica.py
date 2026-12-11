"""Testes das transformações, das cenas, da animação, das imagens e da exportação.

Estes testes não abrem janelas: verificam a geometria numericamente.
"""

import math
import os
import tempfile
import unittest

from PIL import Image

from calculos.simulacao import executar_simulacao
from calculos.validacao import validar_entrada
from grafica.animacao import comprimentos_acumulados, posicao_no_caminho
from grafica.desenho_rampa import (
    COR_RAMPA,
    caminho_cadeira,
    construir_cena_lateral,
    perfil_rampa,
)
from grafica.exportacao import gerar_relatorio_texto, nome_seguro, salvar_resultados
from grafica.imagem import (
    ErroImagem,
    calcular_tamanho_ajustado,
    carregar_imagem,
    redimensionar_para_caber,
)
from grafica.renderizacao import Poligono, projetar_cena, renderizar_em_imagem
from grafica.transformacoes import (
    aplicar,
    criar_transformacao_mundo_tela,
    escala,
    inverter_afim,
    multiplicar,
    rotacao,
    rotacao_em_torno,
    translacao,
)
from grafica.vista_superior import construir_cena_superior


def resultado(h, c, largura=150, reforma=False):
    return executar_simulacao(validar_entrada("Teste gráfico", str(h), str(c), str(largura), reforma))


class TestTransformacoes(unittest.TestCase):
    def assertPonto(self, p, esperado):
        self.assertAlmostEqual(p[0], esperado[0], places=9)
        self.assertAlmostEqual(p[1], esperado[1], places=9)

    def test_basicas(self):
        self.assertPonto(aplicar(translacao(3, -2), (1, 1)), (4, -1))
        self.assertPonto(aplicar(escala(2, 3), (1, 1)), (2, 3))
        self.assertPonto(aplicar(rotacao(math.pi / 2), (1, 0)), (0, 1))
        self.assertPonto(aplicar(rotacao_em_torno(math.pi, 1, 1), (2, 1)), (0, 1))

    def test_ordem_da_composicao(self):
        # T · S: primeiro escala, depois translada
        self.assertPonto(aplicar(multiplicar(translacao(10, 0), escala(2)), (1, 0)), (12, 0))
        # S · T: primeiro translada, depois escala
        self.assertPonto(aplicar(multiplicar(escala(2), translacao(10, 0)), (1, 0)), (22, 0))

    def test_inversa(self):
        m = multiplicar(translacao(5, 7), rotacao(0.3), escala(2, -2))
        p = (12.5, -3.25)
        self.assertPonto(aplicar(inverter_afim(m), aplicar(m, p)), p)

    def test_mundo_para_tela(self):
        m, s = criar_transformacao_mundo_tela(0, 0, 100, 50, 220, 120, margens=(10, 10, 10, 10))
        self.assertAlmostEqual(s, 2.0)                       # escala uniforme
        self.assertPonto(aplicar(m, (0, 50)), (10, 10))      # canto superior esquerdo
        self.assertPonto(aplicar(m, (100, 0)), (210, 110))   # canto inferior direito
        # y para cima no mundo vira y para baixo na tela
        self.assertLess(aplicar(m, (0, 10))[1], aplicar(m, (0, 0))[1])


class TestCenas(unittest.TestCase):
    def test_perfil_comeca_no_piso_e_termina_no_topo(self):
        for h, c in ((15, 200), (100, 1500), (30, 150)):
            r = resultado(h, c)
            perfil = perfil_rampa(r.dimensionamento)
            self.assertAlmostEqual(perfil[0][0], -r.dimensionamento.comprimento_total_cm)
            self.assertEqual(perfil[0][1], 0)
            self.assertEqual(perfil[-1], (0.0, float(h)))

    def test_patamar_intermediario_horizontal_de_120(self):
        perfil = perfil_rampa(resultado(100, 1500).dimensionamento)
        self.assertEqual(len(perfil), 4)
        (x1, y1), (x2, y2) = perfil[1], perfil[2]
        self.assertAlmostEqual(y1, y2)
        self.assertAlmostEqual(x2 - x1, 120)

    def test_desenho_preserva_proporcao_real(self):
        """A rampa na tela deve ter a mesma razão altura/comprimento do mundo real."""
        for h, c in ((15, 200), (20, 100), (10, 300), (30, 150)):
            with self.subTest(h=h, c=c):
                r = resultado(h, c)
                cena = construir_cena_lateral(r)
                rampa = next(p for p in cena.primitivas
                             if isinstance(p, Poligono) and p.preenchimento == COR_RAMPA)
                primitivas, _m, _s = projetar_cena(
                    type(cena)([rampa], cena.limites, margens=cena.margens, mostrar_escala=False),
                    1200, 700)
                xs = [x for x, _ in primitivas[0]["pontos"]]
                ys = [y for _, y in primitivas[0]["pontos"]]
                largura_px, altura_px = max(xs) - min(xs), max(ys) - min(ys)
                self.assertAlmostEqual(altura_px / largura_px,
                                       h / r.dimensionamento.comprimento_total_cm, places=6)

    def test_desenho_acompanha_mudanca_de_medidas(self):
        a = construir_cena_lateral(resultado(15, 200))
        b = construir_cena_lateral(resultado(30, 200))
        self.assertNotEqual(a.limites, b.limites)

    def test_cena_contem_toda_a_geometria(self):
        for h, c in ((15, 200), (100, 1500)):
            r = resultado(h, c)
            for cena in (construir_cena_lateral(r), construir_cena_superior(r)):
                xmin, ymin, xmax, ymax = cena.limites
                for p in cena.primitivas:
                    for x, y in getattr(p, "pontos", []):
                        self.assertTrue(xmin - 1e-6 <= x <= xmax + 1e-6)
                        self.assertTrue(ymin - 1e-6 <= y <= ymax + 1e-6)

    def test_renderizacao_pillow(self):
        r = resultado(15, 200)
        for cena in (construir_cena_lateral(r), construir_cena_superior(r)):
            img = renderizar_em_imagem(cena, 800, 400)
            self.assertEqual(img.size, (800, 400))
            self.assertGreater(len(img.getcolors(maxcolors=100000)), 5)  # não está em branco


class TestAnimacao(unittest.TestCase):
    def test_posicao_no_caminho(self):
        caminho = [(0, 0), (10, 0), (10, 10)]
        acumulados = comprimentos_acumulados(caminho)
        self.assertEqual(acumulados, [0, 10, 20])
        p, ang = posicao_no_caminho(caminho, acumulados, 5)
        self.assertEqual(p, (5, 0))
        self.assertAlmostEqual(ang, 0)
        p, ang = posicao_no_caminho(caminho, acumulados, 15)
        self.assertEqual(p, (10, 5))
        self.assertAlmostEqual(ang, math.pi / 2)
        p, _ = posicao_no_caminho(caminho, acumulados, 99)
        self.assertEqual(p, (10, 10))

    def test_caminho_passa_pela_rampa(self):
        r = resultado(15, 200)
        caminho = caminho_cadeira(r)
        self.assertIn((0.0, 15.0), caminho)
        self.assertLess(caminho[0][0], -r.dimensionamento.comprimento_total_cm)


class TestImagem(unittest.TestCase):
    def test_tamanho_ajustado_mantem_proporcao(self):
        self.assertEqual(calcular_tamanho_ajustado(1200, 800, 600, 600)[:2], (600, 400))
        self.assertEqual(calcular_tamanho_ajustado(800, 1200, 600, 600)[:2], (400, 600))
        with self.assertRaises(ValueError):
            calcular_tamanho_ajustado(0, 10, 10, 10)

    def test_carregar_e_corrigir_orientacao_exif(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "foto.jpg")
            original = Image.new("RGB", (300, 100), "red")
            exif = original.getexif()
            exif[0x0112] = 6   # orientação: girar 90° (comum em fotos de celular)
            original.save(caminho, exif=exif)
            img = carregar_imagem(caminho)
            self.assertEqual(img.size, (100, 300))
            self.assertEqual(redimensionar_para_caber(img, 50, 50).size, (17, 50))

    def test_erros_de_carregamento(self):
        with tempfile.TemporaryDirectory() as pasta:
            falso = os.path.join(pasta, "falsa.png")
            with open(falso, "w") as f:
                f.write("isto não é uma imagem")
            with self.assertRaises(ErroImagem):
                carregar_imagem(falso)
            with self.assertRaises(ErroImagem):
                carregar_imagem(os.path.join(pasta, "inexistente.png"))
            texto = os.path.join(pasta, "notas.txt")
            open(texto, "w").close()
            with self.assertRaises(ErroImagem):
                carregar_imagem(texto)

    def test_imagem_de_exemplo_do_projeto(self):
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        caminho = os.path.join(raiz, "recursos", "imagens", "exemplo_ilustracao_degrau.png")
        self.assertEqual(carregar_imagem(caminho).size, (1200, 800))


class TestExportacao(unittest.TestCase):
    def test_relatorio_e_arquivos(self):
        r = resultado(15, 200)
        texto = gerar_relatorio_texto(r)
        for trecho in ("7,50%", "180,0 cm", "suficiente", "não certifica"):
            self.assertIn(trecho, texto)
        with tempfile.TemporaryDirectory() as pasta:
            caminhos = salvar_resultados(r, pasta)
            for caminho in caminhos.values():
                self.assertTrue(os.path.getsize(caminho) > 0)
            # "with" fecha o arquivo; no Windows, um arquivo aberto impede apagar a pasta temporária
            with Image.open(caminhos["lateral"]) as img:
                self.assertEqual(img.size, (1600, 800))

    def test_nome_seguro(self):
        self.assertEqual(nome_seguro("Entrada / Bloco Á #2"), "entrada_bloco_a_2")
        self.assertEqual(nome_seguro("***"), "local")


if __name__ == "__main__":
    unittest.main()
