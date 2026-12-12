"""Teste de integração da interface gráfica.

Abre a aplicação de verdade, preenche o formulário, simula e confere a tela
de resultado. Se não houver tela disponível (ex.: servidor sem monitor),
o teste é ignorado (skip) em vez de falhar.
"""

import os
import tkinter as tk
from tkinter import messagebox
import unittest

# Nos testes, o programa não deve baixar modelos ao abrir (evita acesso à rede).
os.environ["RAMPVISION_SEM_DOWNLOAD"] = "1"

from grafica import imagem
import main  # noqa: E402


class TestInterface(unittest.TestCase):
    def setUp(self):
        try:
            self.app = main.AplicacaoRampVision()
        except tk.TclError as erro:
            self.skipTest(f"Sem ambiente gráfico disponível: {erro}")
        if self.app._id_preparacao_ia is not None:
            self.app.after_cancel(self.app._id_preparacao_ia)
            self.app._id_preparacao_ia = None
        self.app.update()

    def tearDown(self):
        if hasattr(self, "app"):
            self.app.encerrar()

    def processar(self, vezes=5):
        for _ in range(vezes):
            self.app.update()

    def test_fluxo_completo(self):
        app = self.app
        app.nova_analise()
        tela = app.tela_analise
        tela.preencher("Entrada principal", "15", "200", "150")
        resultado = tela.simular()
        self.processar()
        self.assertIsNotNone(resultado)
        self.assertIs(app.tela_atual, app.tela_resultado)
        texto = app.tela_resultado.texto.get("1.0", "end")
        self.assertIn("7,50%", texto)
        self.assertIn("180,0 cm", texto)
        self.assertIsNotNone(app.tela_resultado.canvas_lateral.matriz)
        self.assertGreater(len(app.tela_resultado.canvas_lateral.find_all()), 10)

        # Alterar medidas e simular de novo atualiza o desenho
        primeira_cena = app.tela_resultado.canvas_lateral.cena
        app.mostrar_tela_analise()
        tela.preencher("Entrada principal", "30", "150", "150")
        tela.simular()
        self.processar()
        self.assertIsNot(app.tela_resultado.canvas_lateral.cena, primeira_cena)
        self.assertIn("faltam 210,0 cm", app.tela_resultado.texto.get("1.0", "end"))

    def test_validacao_na_tela(self):
        tela = self.app.tela_analise
        tela.preencher("", "-5", "0", "abc")
        self.assertIsNone(tela.simular())
        self.assertIn("não pode ser negativo", tela.var_erros.get())
        self.assertIn("maior que zero", tela.var_erros.get())
        self.assertIs(self.app.tela_atual, self.app.tela_inicial)

    def test_fotografia_e_animacao(self):
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        caminho = os.path.join(raiz, "recursos", "imagens", "exemplo_ilustracao_degrau.png")
        self.assertTrue(self.app.definir_fotografia(caminho))
        self.assertTrue(self.app.tela_analise.visualizador.possui_imagem)
        self.app.tela_analise.preencher("Teste", "15", "200", "150")
        self.app.tela_analise.simular()
        self.processar()
        self.assertTrue(self.app.tela_resultado.visualizador.possui_imagem)
        self.app.tela_resultado.iniciar_animacao()
        self.processar()
        self.assertTrue(self.app.tela_resultado.animacao.em_execucao)
        self.app.tela_resultado.parar_animacao()
        self.app.remover_fotografia()
        self.assertFalse(self.app.tela_analise.visualizador.possui_imagem)


class TestInterfaceIA(unittest.TestCase):
    """Tela de IA local com redes FALSAS (saídas conhecidas): verifica o fluxo da interface."""

    def setUp(self):
        import tempfile
        import time
        from tkinter import messagebox

        from testes.dados_ia import motor_falso

        try:
            self.app = main.AplicacaoRampVision()
        except tk.TclError as erro:
            self.skipTest(f"Sem ambiente gráfico disponível: {erro}")

        # Evita que a preparação automática execute durante a configuração do teste.
        if self.app._id_preparacao_ia is not None:
            self.app.after_cancel(self.app._id_preparacao_ia)
            self.app._id_preparacao_ia = None

        self.time = time
        self.motor_falso = motor_falso
        self.pasta = tempfile.TemporaryDirectory()
        self.motor, imagem = motor_falso(porta=True)
        self.caminho = os.path.join(self.pasta.name, "escada.png")
        imagem.save(self.caminho)
        self.app.obter_motor_ia = lambda: self.motor
        self._askyesno = messagebox.askyesno
        messagebox.askyesno = lambda *a, **k: False
        self.app.update()

    def tearDown(self):
        from tkinter import messagebox
        if hasattr(self, "app"):
            messagebox.askyesno = self._askyesno
            self.app.encerrar()
            self.pasta.cleanup()

    def aguardar(self, limite_s=20):
        tela = self.app.tela_ia
        fim = self.time.monotonic() + limite_s
        while self.time.monotonic() < fim:
            self.app.update()
            if not tela._em_andamento:
                self.app.update()
                return
            self.time.sleep(0.02)
        self.fail("A análise não terminou a tempo.")

    def iniciar(self):
        self.assertTrue(self.app.definir_fotografia(self.caminho))
        self.app.tela_analise.botao_ia.invoke()          # abre a tela e inicia a análise
        self.assertIs(self.app.tela_atual, self.app.tela_ia)
        self.aguardar()
        return self.app.tela_ia

    def calibrar(self, tela, valor="18"):
        tela.var_referencia.set("Altura do espelho do degrau 1")
        tela.var_valor_ref.set(valor)
        tela.aplicar_calibracao()

    def test_opcao_a_aceitar_estimativas(self):
        tela = self.iniciar()
        self.assertEqual(tela.resultado_ia.analise.numero_degraus_visiveis, 4)
        self.assertTrue(tela.visualizador_marcado.possui_imagem)
        self.assertEqual(tela.progresso["value"], 100)
        mensagens = tela.texto_mensagens.get("1.0", "end")
        self.assertIn("Imagem analisada com sucesso", mensagens)
        self.assertIn("Calibração necessária", mensagens)
        valores = [tela.tabela.item(i)["values"][1] for i in tela.tabela.get_children()]
        self.assertIn("Não foi possível estimar", valores)
        # Sem calibração, a opção A não pode prosseguir
        self.assertIsNone(tela.aceitar())
        self.assertIn("Ainda não há estimativa", tela.var_erros.get())

        self.calibrar(tela)
        self.assertEqual(tela.vars_medidas["altura"].get(), "72,0")
        self.assertIn("calibrada por referência", tela.vars_origem["altura"].get())
        self.assertIsNone(tela.aceitar())                  # falta o comprimento
        self.assertIn("comprimento horizontal disponível", tela.var_erros.get())
        tela.vars_medidas["comprimento"].set("1000")
        resultado = tela.aceitar()
        self.app.update()
        self.assertIsNotNone(resultado)
        self.assertIs(self.app.tela_atual, self.app.tela_resultado)
        self.assertAlmostEqual(resultado.dados.altura_cm, 72.0)
        texto = self.app.tela_resultado.texto.get("1.0", "end")
        self.assertIn("72,0 cm  (calibrada por referência)", texto)
        self.assertIn("1000,0 cm  (informada manualmente)", texto)

    def test_opcao_b_alterar_medidas(self):
        tela = self.iniciar()
        self.calibrar(tela)
        self.assertEqual(str(tela.entradas["altura"]["state"]), "readonly")
        tela.alterar()
        self.assertEqual(str(tela.entradas["altura"]["state"]), "normal")
        self.assertEqual(len(tela._vars_degraus), 4)
        tela._vars_degraus[0].set("20")              # corrige só um degrau
        self.assertAlmostEqual(tela.somar_degraus(), 74.0, delta=0.6)
        self.assertIn("informada manualmente", tela.vars_origem["altura"].get())
        self.assertIn("calibrada por referência", tela.vars_origem["largura"].get())
        tela.vars_medidas["comprimento"].set("1200")
        resultado = tela.calcular_rampa()
        self.app.update()
        self.assertIsNotNone(resultado)
        self.assertIn("(informada manualmente)", self.app.tela_resultado.texto.get("1.0", "end"))

        # voltar à análise e às estimativas
        self.app.mostrar_tela_ia()
        tela.alterar()
        tela.vars_medidas["altura"].set("99")
        tela.voltar_estimativas()
        self.assertEqual(tela.vars_medidas["altura"].get(), "72,0")

    def aguardar_ate(self, condicao, limite_s=20):
        fim = self.time.monotonic() + limite_s
        while self.time.monotonic() < fim:
            self.app.update()
            if condicao():
                self.app.update()
                return
            self.time.sleep(0.02)
        self.fail("Tempo esgotado esperando a interface.")

    def test_sem_escada(self):
        from testes.dados_ia import motor_sem_escada
        self.motor, imagem = motor_sem_escada()
        imagem.save(self.caminho)
        tela = self.iniciar()
        self.assertIn("Nenhuma escada identificada", tela.texto_mensagens.get("1.0", "end"))
        self.assertIsNone(tela.aceitar())

    def _baixador_falso(self, pronto_depois, erro=None):
        """Substitui o download real: informa progresso e depois deixa o motor pronto."""
        chamadas = []

        def baixar(pasta, progresso=None, **_k):
            chamadas.append(pasta)
            self.time.sleep(0.2)
            if progresso:
                progresso("SegFormer-B0", 5_000_000, 15_000_000)
                progresso("SegFormer-B0", 15_000_000, 15_000_000)
            if erro is not None:
                raise erro
            self.motor = pronto_depois
            return ["SegFormer-B0"]
        return baixar, chamadas

    def test_download_automatico_e_analise_em_seguida(self):
        """Sem modelos: clicar em Analisar baixa sozinho (sem perguntas) e analisa em seguida."""
        import interface.tela_ia as modulo
        from tkinter import messagebox

        class MotorSemModelos:
            def pronto(self):
                return False
        pronto, _imagem = self.motor_falso()
        self.motor = MotorSemModelos()
        baixar, chamadas = self._baixador_falso(pronto)
        original = modulo.baixar_modelos
        modulo.baixar_modelos = baixar
        messagebox.askyesno = lambda *a, **k: self.fail("Nenhuma pergunta deveria aparecer")
        try:
            self.app.definir_fotografia(self.caminho)
            self.app.mostrar_tela_ia(iniciar_analise=True)
            tela = self.app.tela_ia
            self.assertTrue(tela._baixando)
            self.assertIn("só na primeira vez", tela.var_status.get())
            self.aguardar_ate(lambda: tela.resultado_ia is not None)
        finally:
            modulo.baixar_modelos = original
        self.assertEqual(len(chamadas), 1)
        self.assertEqual(tela.resultado_ia.analise.numero_degraus_visiveis, 4)
        self.assertIn("pronta", self.app.var_estado_ia.get())

    def test_download_ao_abrir_o_programa(self):
        import interface.tela_ia as modulo
        pronto, _imagem = self.motor_falso()
        baixar, chamadas = self._baixador_falso(pronto)
        original = modulo.baixar_modelos
        modulo.baixar_modelos = baixar
        try:
            self.app.pasta_modelos = self.pasta.name      # pasta sem modelos
            self.app.download_automatico = True
            self.app.preparar_ia()                        # o que acontece ao abrir o programa
            self.assertTrue(self.app.tela_ia._baixando)
            self.aguardar_ate(lambda: not self.app.tela_ia._baixando)
        finally:
            modulo.baixar_modelos = original
        self.assertEqual(chamadas, [self.pasta.name])
        self.assertIn("pronta", self.app.var_estado_ia.get())

    def test_download_sem_internet(self):
        import interface.tela_ia as modulo
        from ia.modelos import ErroModelo

        class MotorSemModelos:
            def pronto(self):
                return False

        self.motor = MotorSemModelos()
        baixar, _ = self._baixador_falso(None, erro=ErroModelo("sem internet"))
        original = modulo.baixar_modelos
        modulo.baixar_modelos = baixar

        try:
            self.app.pasta_modelos = self.pasta.name
            self.app.definir_fotografia(self.caminho)
            self.app.mostrar_tela_ia(iniciar_analise=True)
            tela = self.app.tela_ia
            self.aguardar_ate(lambda: not tela._baixando)
        finally:
            modulo.baixar_modelos = original

        self.assertIsNone(tela.resultado_ia)
        self.assertIn(
            "Não foi possível baixar os modelos",
            tela.texto_mensagens.get("1.0", "end")
        )
        self.assertEqual(str(tela.botao_analisar["state"]), "normal")
        self.assertEqual(str(tela.botao_baixar["state"]), "normal")

    def test_erro_na_analise_nao_trava(self):
        class MotorComErro:
            def pronto(self):
                return True

            def analisar(self, *a, **k):
                raise RuntimeError("falha simulada")
        self.motor = MotorComErro()
        tela = self.iniciar()
        self.assertIsNone(tela.resultado_ia)
        self.assertIn("falha simulada", tela.texto_mensagens.get("1.0", "end"))
        self.assertEqual(str(tela.botao_analisar["state"]), "normal")

    def test_inverter_e_trocar_foto(self):
        self.motor, imagem = self.motor_falso(com_profundidade=False)
        imagem.save(self.caminho)
        tela = self.iniciar()
        self.assertEqual(str(tela.botao_inverter["state"]), "normal")
        tela.inverter_classificacao()
        self.assertIn("invertida", tela.resultado_ia.analise.metodo_classificacao)
        janela = tela.ampliar()
        self.assertTrue(janela.winfo_exists())
        janela.destroy()
        self.app.remover_fotografia()
        self.assertIsNone(tela.resultado_ia)


class TestMarcacaoNaFoto(unittest.TestCase):
    """Aba “Marcar medidas na foto”: linhas desenhadas com o mouse e medida de referência."""

    def setUp(self):
        import tempfile

        from PIL import Image
        try:
            self.app = main.AplicacaoRampVision()
        except tk.TclError as erro:
            self.skipTest(f"Sem ambiente gráfico disponível: {erro}")
        self.app.geometry("1400x860+0+0")
        self.pasta = tempfile.TemporaryDirectory()
        self.caminho = os.path.join(self.pasta.name, "foto.png")
        Image.new("RGB", (1000, 800), "#888888").save(self.caminho)
        self.app.definir_fotografia(self.caminho)
        self.app.mostrar_tela_ia()
        self.tela = self.app.tela_ia
        self.tela.mostrar_marcacao()
        for _ in range(5):
            self.app.update()
        self.marcador = self.tela.marcador

    def tearDown(self):
        if hasattr(self, "app"):
            self.app.encerrar()
            self.pasta.cleanup()

    def arrastar(self, p1, p2, shift=False):
        """Simula clicar e arrastar com o mouse entre dois pontos da FOTO."""
        c = self.marcador.canvas
        (x1, y1), (x2, y2) = self.marcador.imagem_para_tela(p1), self.marcador.imagem_para_tela(p2)
        estado = 0x0001 if shift else 0
        c.event_generate("<ButtonPress-1>", x=int(x1), y=int(y1))
        c.event_generate("<B1-Motion>", x=int(x2), y=int(y2), state=estado | 0x0100)
        c.event_generate("<ButtonRelease-1>", x=int(x2), y=int(y2), state=estado | 0x0100)
        self.app.update()

    def test_marcar_referencia_e_usar_medidas(self):
        m = self.marcador
        self.assertIsNotNone(m.imagem)
        m.var_tipo.set("degrau")
        self.arrastar((500, 600), (500, 680))                 # 80 px
        self.assertEqual(len(m.segmentos), 1)
        self.assertAlmostEqual(m.segmentos[0].comprimento_px, 80, delta=4)
        # transformação inversa: o ponto clicado volta às coordenadas da foto
        self.assertAlmostEqual(m.segmentos[0].p1[0], 500, delta=3)

        m.var_tipo.set("altura_total")
        self.arrastar((520, 360), (523, 680), shift=True)      # Shift: reta vertical
        self.assertEqual(m.segmentos[1].p1[0], m.segmentos[1].p2[0])
        m.var_tipo.set("largura")
        self.arrastar((300, 700), (700, 700))
        m.var_tipo.set("comprimento")
        self.arrastar((500, 790), (500, 720))
        self.assertEqual(len(m.segmentos), 4)

        # Sem referência, nada é estimado
        self.assertIsNone(m.usar_medidas())
        # Referência: o degrau (linha #1) mede 18 cm
        m.tabela.selection_set("1")
        self.app.update()
        m.var_valor.set("18")
        self.assertTrue(m.definir_referencia())
        estimadas = {r.segmento.ident: r.valor_cm for r in m.resultados}
        self.assertAlmostEqual(estimadas[2], 72.0, delta=3)   # 320 px x 0,225 cm/px
        self.assertAlmostEqual(estimadas[3], 90.0, delta=4)

        medidas = m.usar_medidas()
        self.assertIsNotNone(medidas)
        # A altura usa a soma dos degraus marcados (a linha "altura total" estimada atravessaria
        # os pisos em escorço); aqui há um único degrau, de 18 cm, informado pelo usuário.
        self.assertEqual(self.tela.vars_medidas["altura"].get(), "18,0")
        self.assertIn("informada manualmente", self.tela.vars_origem["altura"].get())
        self.assertEqual(self.tela.vars_medidas["largura"].get(), formatar(estimadas[3]))
        self.assertIn("marcação na foto", self.tela.vars_origem["largura"].get())
        self.assertIn("marcação na foto", self.tela.vars_origem["comprimento"].get())

        resultado = self.tela.aceitar()                        # opção A
        self.app.update()
        self.assertIsNotNone(resultado)
        self.assertIs(self.app.tela_atual, self.app.tela_resultado)
        self.assertIn("(calibrada por referência (marcação na foto))",
                      self.app.tela_resultado.texto.get("1.0", "end"))

    def test_desfazer_remover_e_trocar_foto(self):
        m = self.marcador
        m.adicionar_segmento("largura", (100, 100), (400, 100))
        m.adicionar_segmento("degrau", (200, 300), (200, 350))
        m.desfazer()
        self.assertEqual(len(m.segmentos), 1)
        m.tabela.selection_set("1")
        self.app.update()
        m.remover_selecionado()
        self.assertEqual(m.segmentos, [])
        m.adicionar_segmento("largura", (100, 100), (400, 100))
        self.app.remover_fotografia()
        self.assertEqual(m.segmentos, [])

    def test_valor_invalido(self):
        m = self.marcador
        m.adicionar_segmento("degrau", (500, 600), (500, 680))
        m.var_valor.set("-3")
        self.assertFalse(m.definir_referencia())
        self.assertIn("negativo", m.var_mensagem.get())


def formatar(valor):
    from calculos.formatacao import formatar_numero
    return formatar_numero(valor, 1)


if __name__ == "__main__":
    unittest.main()
