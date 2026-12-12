"""Testes da análise de imagens LOCAL (pacote ia/) e das marcações visuais.

As redes neurais são substituídas por versões falsas (testes/dados_ia.py) com
saídas conhecidas, exceto em TestModelosReais, que só roda quando os modelos
reais estiverem instalados em modelos/ (ferramentas/baixar_modelos.py).
"""

import io
import json
import os
import tempfile
import unittest
import urllib.error

import numpy as np
from PIL import Image

from grafica.deteccao_visual import desenhar_marcacoes, texto_medida
from grafica.exportacao import gerar_relatorio_ia
from ia import deteccao_degraus as dd
from ia.analise_imagem import (
    ErroImagemInvalida,
    MotorAnaliseLocal,
    avaliar_qualidade,
    preparar_imagem,
    reclassificar_invertendo,
    validar_caixa,
)
from ia.calibracao import (
    CONFIANCA_BAIXA,
    CONFIANCA_MEDIA,
    ORIGEM_CALIBRADO,
    ORIGEM_INDETERMINADO,
    ORIGEM_PIXELS,
    ORIGEM_USUARIO,
    REF_ESPELHO,
    REF_LARGURA_ESCADA,
    ReferenciaCalibracao,
    calibrar,
    estimar,
    mensagens_situacao,
    opcoes_referencia,
)
from ia.modelos import (
    MODELOS,
    PASTA_MODELOS,
    VARIAVEL_MOTOR,
    ErroModelo,
    baixar_modelos,
    modelos_obrigatorios_presentes,
    motor_disponivel,
    verificar_modelos,
)
from ia.profundidade import posprocessar as pos_profundidade
from ia.profundidade import preprocessar as pre_profundidade
from ia.segmentacao import (
    MapaSemantico,
    carregar_rotulos,
    posprocessar,
    preprocessar,
)
from testes.dados_ia import ALTURA, LARGURA, escada_sintetica, motor_falso, motor_sem_escada


def _por_nome(estimativas, grandeza):
    return next(e for e in estimativas.estimativas if e.grandeza == grandeza)


# ----------------------------------------------------------------------------
# Modelos e motor de execução
# ----------------------------------------------------------------------------

class RespostaFalsa(io.BytesIO):
    headers = {"Content-Length": "0"}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class TestModelos(unittest.TestCase):
    def test_pasta_vazia(self):
        with tempfile.TemporaryDirectory() as pasta:
            situacoes = verificar_modelos(pasta)
            self.assertEqual(len(situacoes), len(MODELOS))
            self.assertFalse(any(s.presente for s in situacoes))
            self.assertFalse(modelos_obrigatorios_presentes(pasta))

    def test_download_invalido_e_descartado(self):
        with tempfile.TemporaryDirectory() as pasta:
            conteudo = b"x" * 9_000_000          # tamanho suficiente, mas não é ONNX
            abridor = lambda url: RespostaFalsa(conteudo)   # noqa: E731
            with self.assertRaises(ErroModelo):
                baixar_modelos(pasta, incluir_opcionais=False, abridor=abridor)
            self.assertFalse(os.path.exists(os.path.join(pasta, MODELOS[0].arquivo)))

    def test_download_sem_internet(self):
        def abridor(url):
            raise urllib.error.URLError("sem rede")
        with tempfile.TemporaryDirectory() as pasta:
            with self.assertRaisesRegex(ErroModelo, "apenas uma vez"):
                baixar_modelos(pasta, abridor=abridor)

    def test_escolha_do_motor(self):
        antigo = os.environ.get(VARIAVEL_MOTOR)
        try:
            os.environ[VARIAVEL_MOTOR] = "opencv"
            self.assertEqual(motor_disponivel(), "opencv-dnn")
        finally:
            if antigo is None:
                os.environ.pop(VARIAVEL_MOTOR, None)
            else:
                os.environ[VARIAVEL_MOTOR] = antigo

    def test_modelos_tem_licenca_e_url(self):
        for esp in MODELOS:
            self.assertTrue(esp.licenca)
            self.assertTrue(all(u.startswith("https://") for u in esp.urls))


# ----------------------------------------------------------------------------
# Pré e pós-processamento das redes
# ----------------------------------------------------------------------------

class TestRedes(unittest.TestCase):
    def test_preprocessamento(self):
        rgb = np.full((300, 400, 3), 128, np.uint8)
        t = preprocessar(rgb)
        self.assertEqual(t.shape, (1, 3, 512, 512))
        self.assertEqual(t.dtype, np.float32)
        self.assertAlmostEqual(float(t[0, 0, 0, 0]), (128 / 255 - 0.485) / 0.229, places=4)
        self.assertEqual(pre_profundidade(rgb).shape, (1, 3, 518, 518))

    def test_posprocessamento_segmentacao(self):
        logits = np.zeros((1, 150, 128, 128), np.float32)
        logits[0, 0] = 1.0                     # parede em todo lugar
        logits[0, 53, 64:, :] = 10.0           # escada na metade de baixo (p ≈ 0,99)
        mapa = posprocessar(logits, 300, 400, {0: "wall", 53: "stairs"})
        self.assertEqual(mapa.classes.shape, (300, 400))
        self.assertTrue(mapa.mascara_grupo("escada")[250, 200])
        self.assertFalse(mapa.mascara_grupo("escada")[20, 200])
        self.assertGreater(float(mapa.confianca[250, 200]), 0.9)
        with self.assertRaises(ValueError):
            posprocessar(np.zeros((150, 10, 10)), 10, 10, {})

    def test_posprocessamento_profundidade(self):
        mapa = pos_profundidade(np.arange(16, dtype=np.float32).reshape(1, 4, 4), 8, 8)
        self.assertEqual(mapa.shape, (8, 8))
        self.assertAlmostEqual(float(mapa.min()), 0.0)
        self.assertAlmostEqual(float(mapa.max()), 1.0)

    def test_rotulos(self):
        self.assertEqual(carregar_rotulos(None)[53], "stairs")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "config.json")
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump({"id2label": {"0": "wall", "53": "stairs", "121": "step"}}, f)
            self.assertEqual(carregar_rotulos(caminho), {0: "wall", 53: "stairs", 121: "step"})


# ----------------------------------------------------------------------------
# Detecção geométrica dos degraus (OpenCV)
# ----------------------------------------------------------------------------

class TestDeteccaoDegraus(unittest.TestCase):
    def tipos(self, resultado):
        return "".join("E" if f.tipo == dd.ESPELHO else "P" for f in reversed(resultado.faixas))

    def test_frontal_com_profundidade(self):
        rgb, mascara, prof = escada_sintetica()
        r = dd.detectar_degraus(rgb, mascara, prof)
        self.assertEqual(r.metodo_classificacao, dd.METODO_PROFUNDIDADE)
        self.assertEqual(self.tipos(r), "EPEPEPEP")
        self.assertEqual(r.tipo_vista, "frontal")
        espelhos = [f.espessura for f in r.faixas if f.tipo == dd.ESPELHO]
        for e in espelhos:
            self.assertAlmostEqual(e, 80, delta=3)

    def test_sem_profundidade_usa_heuristica(self):
        rgb, mascara, _ = escada_sintetica()
        r = dd.detectar_degraus(rgb, mascara, None)
        self.assertEqual(r.metodo_classificacao, dd.METODO_POSICAO)
        self.assertEqual(self.tipos(r), "EPEPEPEP")
        self.assertTrue(any("heurística" in a for a in r.avisos))

    def test_profundidade_sem_sentido_e_rejeitada(self):
        """Mapa aleatório ou invertido (fundo mais perto que a base) não é aceito."""
        rgb, mascara, prof = escada_sintetica()
        ruido = np.random.default_rng(5).random(prof.shape).astype(np.float32)
        for mapa in (ruido, 1.0 - prof):
            r = dd.detectar_degraus(rgb, mascara, mapa)
            self.assertEqual(r.metodo_classificacao, dd.METODO_POSICAO)
            self.assertTrue(any("não separou" in a for a in r.avisos))

    def test_inclinada_e_perspectiva(self):
        for parametros in (dict(inclinacao=0.12), dict(perspectiva=40)):
            with self.subTest(**parametros):
                rgb, mascara, prof = escada_sintetica(**parametros)
                r = dd.detectar_degraus(rgb, mascara, prof)
                self.assertEqual(r.tipo_vista, "perspectiva")
                self.assertEqual(len(r.faixas), 8)
                # a espessura é medida no centro, sem inflar pela inclinação
                self.assertAlmostEqual(r.faixas[-1].espessura, 80, delta=3)

    def test_escura_ainda_encontra_degraus(self):
        rgb, mascara, prof = escada_sintetica(brilho=0.25)
        r = dd.detectar_degraus(rgb, mascara, prof)
        self.assertGreaterEqual(sum(f.tipo == dd.ESPELHO for f in r.faixas), 3)

    def test_superficie_sem_bordas(self):
        rgb, mascara, prof = escada_sintetica(plana=True)
        r = dd.detectar_degraus(rgb, mascara, prof)
        self.assertEqual(r.faixas, [])
        self.assertTrue(r.avisos)

    def test_sem_mascara(self):
        rgb, _, _ = escada_sintetica()
        r = dd.detectar_degraus(rgb, np.zeros((ALTURA, LARGURA), bool))
        self.assertIsNone(r.caixa_escada)
        self.assertEqual(r.faixas, [])

    def test_inversao_da_heuristica(self):
        rgb, mascara, _ = escada_sintetica()
        r = dd.detectar_degraus(rgb, mascara, None)
        dd.classificar_por_posicao(r.faixas, inverter=True)
        self.assertEqual(self.tipos(r), "PEPEPEPE")


# ----------------------------------------------------------------------------
# Análise completa com redes falsas
# ----------------------------------------------------------------------------

class TestAnaliseLocal(unittest.TestCase):
    def test_analise_completa(self):
        motor, imagem = motor_falso(porta=True)
        etapas = []
        resultado = motor.analisar(imagem, progresso=lambda t, f: etapas.append(f))
        a = resultado.analise
        self.assertTrue(a.possui_escada)
        self.assertEqual(a.numero_degraus_visiveis, 4)
        self.assertEqual([d.numero for d in a.degraus], [1, 2, 3, 4])
        centros = [(d.caixa_espelho[0] + d.caixa_espelho[2]) / 2 for d in a.degraus]
        self.assertEqual(centros, sorted(centros, reverse=True))   # 1 = mais baixo
        self.assertTrue(all(d.caixa_piso is not None for d in a.degraus))
        self.assertEqual(a.tipo_vista, "frontal")
        self.assertEqual(a.metodo_classificacao, dd.METODO_PROFUNDIDADE)
        self.assertIn(a.confianca_deteccao, ("media", "alta"))
        self.assertEqual(etapas, sorted(etapas))                   # progresso crescente
        self.assertTrue(any(e.tipo == "porta" for e in a.elementos))
        self.assertTrue(any(e.tipo == "area_livre" for e in a.elementos))
        self.assertEqual(len(a.referencias_escala), 1)
        self.assertIsNone(a.referencias_escala[0].valor_sugerido_cm)  # nunca inventa medida

    def test_sem_escada(self):
        motor, imagem = motor_sem_escada()
        a = motor.analisar(imagem).analise
        self.assertFalse(a.possui_escada)
        self.assertEqual(a.degraus, [])
        titulos = [m.titulo for m in mensagens_situacao(a, estimar(a, LARGURA, ALTURA))]
        self.assertIn("Nenhuma escada identificada", titulos)

    def test_degraus_nao_identificaveis(self):
        motor, imagem = motor_falso(plana=True)
        a = motor.analisar(imagem).analise
        self.assertTrue(a.possui_escada)
        self.assertEqual(a.degraus, [])
        titulos = [m.titulo for m in mensagens_situacao(a, estimar(a, LARGURA, ALTURA))]
        self.assertIn("Degraus não delimitados", titulos)

    def test_pouca_iluminacao(self):
        motor, imagem = motor_falso(brilho=0.25)
        a = motor.analisar(imagem).analise
        self.assertIn("pouca iluminação", a.problemas_imagem)
        self.assertEqual(a.qualidade_imagem, "ruim")
        self.assertEqual(a.confianca_deteccao, "baixa")

    def test_sem_modelo_de_profundidade(self):
        motor, imagem = motor_falso(com_profundidade=False)
        resultado = motor.analisar(imagem)
        self.assertEqual(resultado.analise.metodo_classificacao, dd.METODO_POSICAO)
        self.assertEqual(resultado.analise.confianca_deteccao, "baixa")
        reclassificar_invertendo(resultado)
        self.assertIn("invertida", resultado.analise.metodo_classificacao)

    def test_imagem_invalida(self):
        with self.assertRaises(ErroImagemInvalida):
            preparar_imagem(None)
        with self.assertRaises(ErroImagemInvalida):
            preparar_imagem(Image.new("RGB", (200, 150)))
        with self.assertRaises(ErroImagemInvalida):
            preparar_imagem(Image.new("RGB", (800, 600)), "foto.heic")
        self.assertEqual(max(preparar_imagem(Image.new("RGB", (4000, 3000))).shape[:2]), 1024)

    def test_qualidade(self):
        nitida = (np.indices((400, 400)).sum(axis=0) % 2 * 255).astype(np.uint8)
        self.assertEqual(avaliar_qualidade(np.dstack([nitida] * 3))[0], "boa")
        escura = np.full((400, 400, 3), 20, np.uint8)
        classe, problemas = avaliar_qualidade(escura)
        self.assertEqual(classe, "ruim")
        self.assertIn("pouca iluminação", problemas)

    def test_motor_sem_modelos_instalados(self):
        motor = MotorAnaliseLocal(pasta_modelos=tempfile.gettempdir() + "/nao_existe_rv")
        self.assertFalse(motor.pronto())
        with self.assertRaises(ErroModelo):
            motor.analisar(Image.new("RGB", (800, 600)))

    def test_validar_caixa(self):
        self.assertEqual(validar_caixa([30, 40, 10, 20]), (10, 20, 30, 40))
        self.assertIsNone(validar_caixa([1, 2, 3]))


# ----------------------------------------------------------------------------
# Calibração e estimativas
# ----------------------------------------------------------------------------

class TestCalibracao(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        motor, cls.imagem = motor_falso()
        cls.analise = motor.analisar(cls.imagem).analise

    def test_sem_calibracao_nada_em_cm(self):
        e = estimar(self.analise, LARGURA, ALTURA)
        self.assertIsNone(e.altura_total_cm)
        self.assertTrue(all(x.unidade != "cm" for x in e.estimativas))
        espelho = _por_nome(e, "Altura do espelho 1")
        self.assertEqual(espelho.origem, ORIGEM_PIXELS)
        self.assertAlmostEqual(espelho.valor, 80, delta=3)
        titulos = [m.titulo for m in mensagens_situacao(self.analise, e)]
        self.assertIn("Calibração necessária", titulos)
        self.assertIn("Comprimento disponível", titulos)

    def test_calibracao_por_um_degrau(self):
        c = calibrar(self.analise, LARGURA, ALTURA, ReferenciaCalibracao(REF_ESPELHO, 1, 18.0))
        e = estimar(self.analise, LARGURA, ALTURA, c)
        self.assertAlmostEqual(e.altura_total_cm, 72.0, delta=2.5)      # 4 x 18 cm
        self.assertEqual(_por_nome(e, "Altura do espelho 1").origem, ORIGEM_USUARIO)
        self.assertEqual(_por_nome(e, "Altura do espelho 3").origem, ORIGEM_CALIBRADO)
        # Largura: 624 px x (18/80) ≈ 140 cm; válida (confiança média) porque a vista é frontal
        largura = _por_nome(e, "Largura aparente da escada")
        self.assertAlmostEqual(largura.valor, 624 * 18 / 80, delta=6)
        self.assertEqual(largura.confianca, CONFIANCA_MEDIA)
        self.assertIsNone(_por_nome(e, "Profundidade do piso 1").valor)
        self.assertEqual(_por_nome(e, "Profundidade do piso 1").origem, ORIGEM_INDETERMINADO)

    def test_calibracao_pela_largura(self):
        c = calibrar(self.analise, LARGURA, ALTURA, ReferenciaCalibracao(REF_LARGURA_ESCADA, 0, 140.0))
        e = estimar(self.analise, LARGURA, ALTURA, c)
        self.assertEqual(_por_nome(e, "Largura aparente da escada").origem, ORIGEM_USUARIO)
        self.assertAlmostEqual(e.altura_total_cm, 4 * 80 * 140 / 624, delta=3)

    def test_perspectiva_rebaixa_confianca(self):
        motor, _imagem = motor_falso(perspectiva=40)
        analise = motor.analisar(_imagem).analise
        c = calibrar(analise, LARGURA, ALTURA, ReferenciaCalibracao(REF_ESPELHO, 1, 18.0))
        self.assertEqual(c.confianca, CONFIANCA_BAIXA)
        e = estimar(analise, LARGURA, ALTURA, c)
        self.assertEqual(_por_nome(e, "Largura aparente da escada").confianca, CONFIANCA_BAIXA)
        self.assertIn("Distorção de perspectiva", [m.titulo for m in mensagens_situacao(analise, e)])

    def test_referencias_invalidas_e_opcoes(self):
        rotulos = [o.rotulo for o in opcoes_referencia(self.analise)]
        self.assertIn("Altura do espelho do degrau 1", rotulos)
        self.assertIn("Largura da escada", rotulos)
        for ref in (ReferenciaCalibracao(REF_ESPELHO, 1, 0), ReferenciaCalibracao(REF_ESPELHO, 9, 18)):
            with self.assertRaises(ValueError):
                calibrar(self.analise, LARGURA, ALTURA, ref)

    def test_valor_atipico(self):
        c = calibrar(self.analise, LARGURA, ALTURA, ReferenciaCalibracao(REF_ESPELHO, 1, 60.0))
        self.assertTrue(any("atípico" in a for a in estimar(self.analise, LARGURA, ALTURA, c).avisos))


# ----------------------------------------------------------------------------
# Marcações e relatório
# ----------------------------------------------------------------------------

class TestMarcacoes(unittest.TestCase):
    def test_original_preservada_e_sem_cm(self):
        motor, imagem = motor_falso()
        analise = motor.analisar(imagem).analise
        antes = imagem.tobytes()
        marcada, rotulos = desenhar_marcacoes(imagem, analise)
        self.assertEqual(imagem.tobytes(), antes)
        self.assertEqual(marcada.size, imagem.size)
        self.assertNotEqual(marcada.tobytes(), antes)
        self.assertIn("degrau 4", rotulos)
        self.assertFalse(any(" cm" in r for r in rotulos if not r.startswith("Marcações")))
        c = calibrar(analise, LARGURA, ALTURA, ReferenciaCalibracao(REF_ESPELHO, 1, 18.0))
        _, rotulos_cal = desenhar_marcacoes(imagem, analise, c)
        self.assertIn("e2 ≈ 18,0 cm", rotulos_cal)
        self.assertEqual(texto_medida("p1", 100, None, "horizontal"), "p1: 100 px")

    def test_todas_as_situacoes_desenham(self):
        for motor, imagem in (motor_falso(), motor_sem_escada(), motor_falso(plana=True),
                              motor_falso(perspectiva=40)):
            marcada, rotulos = desenhar_marcacoes(imagem, motor.analisar(imagem).analise)
            self.assertEqual(marcada.mode, "RGB")
            self.assertTrue(rotulos)

    def test_relatorio(self):
        motor, imagem = motor_falso()
        resultado = motor.analisar(imagem)
        texto = gerar_relatorio_ia(resultado, estimar(resultado.analise, LARGURA, ALTURA), None)
        self.assertIn("IA LOCAL", texto)
        self.assertIn("nenhuma (valores em pixels)", texto)


# ----------------------------------------------------------------------------
# Modelos reais (só quando instalados no computador)
# ----------------------------------------------------------------------------

@unittest.skipUnless(modelos_obrigatorios_presentes(PASTA_MODELOS),
                     "Modelos reais não instalados (rode ferramentas/baixar_modelos.py).")
class TestModelosReais(unittest.TestCase):
    def test_executa_com_os_pesos_reais(self):
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        foto = os.path.join(raiz, "recursos", "imagens", "exemplo_ilustracao_degrau.png")
        resultado = MotorAnaliseLocal(PASTA_MODELOS).analisar(Image.open(foto))
        self.assertIsInstance(resultado.analise.possui_escada, bool)
        self.assertGreater(resultado.duracao_s, 0)
        mapa = MotorAnaliseLocal(PASTA_MODELOS)._obter_segmentador().segmentar(
            np.zeros((400, 400, 3), np.uint8))
        self.assertIsInstance(mapa, MapaSemantico)


if __name__ == "__main__":
    unittest.main()
