"""
grafica/deteccao_visual.py
Desenha sobre uma CÓPIA da fotografia as marcações da análise por IA:
limites da escada, retângulos de cada espelho e piso, numeração dos degraus,
setas de altura e profundidade, elementos do entorno e referências de escala.

A imagem original nunca é alterada. Sem calibração, os rótulos mostram apenas
pixels; centímetros só aparecem (com "≈") quando há calibração.

Conceitos de Computação Gráfica: conversão de coordenadas normalizadas
(0..1000) para pixels (escala), composição alfa (sobreposição semitransparente)
e primitivas 2D (retângulos, linhas, polígonos, elipses e texto).
"""

import math

from PIL import Image, ImageDraw

from calculos.formatacao import formatar_numero
from grafica.renderizacao import carregar_fonte_pil
from ia.analise_imagem import NOMES_ELEMENTO
from ia.calibracao import altura_espelho_px, caixa_em_pixels

CORES_DEGRAUS = ("#ff9f1c", "#2ec4b6", "#e71d36", "#3a86ff", "#8338ec",
                 "#06d6a0", "#ffbe0b", "#fb5607", "#118ab2", "#ef476f")
CORES_ELEMENTOS = {
    "obstaculo": "#e63946", "corrimao": "#f4a261", "parede": "#adb5bd",
    "guarda_corpo": "#a0522d", "porta": "#9d4edd", "area_livre": "#2a9d8f", "outro": "#ced4da",
}
COR_ESCADA = "#00e5ff"
COR_REFERENCIA = "#ff00ff"


def _rgba(cor_hex, alfa):
    cor_hex = cor_hex.lstrip("#")
    return tuple(int(cor_hex[i:i + 2], 16) for i in (0, 2, 4)) + (alfa,)


def _tracejado(desenho, p1, p2, cor, largura, traco=12, espaco=8):
    comprimento = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if comprimento == 0:
        return
    ux, uy = (p2[0] - p1[0]) / comprimento, (p2[1] - p1[1]) / comprimento
    pos = 0.0
    while pos < comprimento:
        fim = min(pos + traco, comprimento)
        desenho.line([(p1[0] + ux * pos, p1[1] + uy * pos), (p1[0] + ux * fim, p1[1] + uy * fim)],
                     fill=cor, width=largura)
        pos += traco + espaco


def _retangulo_tracejado(desenho, caixa_px, cor, largura):
    x0, y0, x1, y1 = caixa_px
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        _tracejado(desenho, a, b, cor, largura)


def _seta_dupla(desenho, p1, p2, cor, largura, ponta):
    desenho.line([p1, p2], fill=cor, width=largura)
    for origem, destino in ((p1, p2), (p2, p1)):
        ang = math.atan2(destino[1] - origem[1], destino[0] - origem[0])
        base = (destino[0] - ponta * math.cos(ang), destino[1] - ponta * math.sin(ang))
        meia = ponta * 0.45
        desenho.polygon([destino,
                         (base[0] + meia * math.sin(ang), base[1] - meia * math.cos(ang)),
                         (base[0] - meia * math.sin(ang), base[1] + meia * math.cos(ang))],
                        fill=cor)


def _rotulo(desenho, posicao, texto, fonte, cor_texto="#ffffff", cor_fundo=(0, 0, 0, 170),
            ancora="la", largura_img=None):
    """Texto com fundo escuro semitransparente para ser legível sobre qualquer foto."""
    caixa = desenho.textbbox(posicao, texto, font=fonte, anchor=ancora)
    folga = 3
    x0, y0, x1, y1 = caixa[0] - folga, caixa[1] - folga, caixa[2] + folga, caixa[3] + folga
    deslocamento = 0
    if largura_img is not None and x1 > largura_img - 2:
        deslocamento = x1 - (largura_img - 2)
    if x0 - deslocamento < 2:
        deslocamento = x0 - 2
    desenho.rectangle((x0 - deslocamento, y0, x1 - deslocamento, y1), fill=cor_fundo)
    desenho.text((posicao[0] - deslocamento, posicao[1]), texto, fill=cor_texto, font=fonte,
                 anchor=ancora)


def texto_medida(prefixo, valor_px, calibracao, direcao):
    """Rótulo de uma medida: em px sem calibração; em cm (≈) somente com calibração."""
    if calibracao is None:
        return f"{prefixo}: {formatar_numero(valor_px, 0)} px"
    texto = f"{prefixo} ≈ {formatar_numero(valor_px * calibracao.cm_por_px, 1)} cm"
    if calibracao.direcao != direcao:
        texto += " (?)"
    return texto


def desenhar_marcacoes(imagem, analise, calibracao=None):
    """Devolve (nova_imagem, lista_de_rotulos). A imagem original não é modificada."""
    base = imagem.convert("RGBA")          # convert() sempre cria uma cópia
    largura, altura = base.size
    camada = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(camada)
    fator = max(largura, altura) / 1000.0
    linha = max(2, round(3 * fator))
    fonte = carregar_fonte_pil(max(12, round(17 * fator)), True)
    fonte_pequena = carregar_fonte_pil(max(11, round(14 * fator)), False)
    rotulos = []
    lateral = analise.tipo_vista == "lateral"

    def px(caixa):
        return caixa_em_pixels(caixa, largura, altura)

    def pts(poligono):
        return [(x / 1000.0 * largura, y / 1000.0 * altura) for x, y in poligono]

    # 1) Limites aproximados da escada (região analisada)
    if analise.caixa_escada is not None:
        caixa = px(analise.caixa_escada)
        _retangulo_tracejado(d, caixa, _rgba(COR_ESCADA, 255), linha)

    # 2) Elementos do entorno
    for elemento in analise.elementos:
        if elemento.caixa is None:
            continue
        cor = CORES_ELEMENTOS.get(elemento.tipo, "#ced4da")
        caixa = px(elemento.caixa)
        d.rectangle(caixa, outline=_rgba(cor, 255), width=max(1, linha - 1),
                    fill=_rgba(cor, 30 if elemento.tipo != "area_livre" else 45))
        texto = NOMES_ELEMENTO.get(elemento.tipo, elemento.tipo)
        _rotulo(d, (caixa[0] + 3, caixa[3] - 3), texto, fonte_pequena, ancora="lb",
                largura_img=largura)
        rotulos.append(texto)

    # 3) Referências de escala sugeridas pela IA
    for ref in analise.referencias_escala:
        caixa = px(ref.caixa)
        d.rectangle(caixa, outline=_rgba(COR_REFERENCIA, 255), width=linha)
        texto = f"referência: {ref.descricao}"
        _rotulo(d, (caixa[0], caixa[1] - 4), texto, fonte_pequena, ancora="lb", largura_img=largura)
        rotulos.append(texto)

    # 4) Degraus: espelho (altura), piso (profundidade), numeração e setas
    ponta = max(8, round(12 * fator))
    for degrau in analise.degraus:
        cor = CORES_DEGRAUS[(degrau.numero - 1) % len(CORES_DEGRAUS)]
        if degrau.caixa_piso is not None:
            x0, y0, x1, y1 = px(degrau.caixa_piso)
            if degrau.poligono_piso:
                contorno = pts(degrau.poligono_piso)
                d.polygon(contorno, fill=_rgba(cor, 35))
                for a, b in zip(contorno, contorno[1:] + contorno[:1]):
                    _tracejado(d, a, b, _rgba(cor, 255), max(1, linha - 1))
            else:
                d.rectangle((x0, y0, x1, y1), fill=_rgba(cor, 35))
                _retangulo_tracejado(d, (x0, y0, x1, y1), _rgba(cor, 255), max(1, linha - 1))
            if lateral:
                y_seta = max(ponta, y0 - 2 * linha)
                _seta_dupla(d, (x0, y_seta), (x1, y_seta), _rgba(cor, 255), linha, ponta)
                texto = texto_medida(f"p{degrau.numero}", x1 - x0, calibracao, "horizontal")
                _rotulo(d, ((x0 + x1) / 2, y_seta - ponta), texto, fonte_pequena, ancora="mb",
                        largura_img=largura)
                rotulos.append(texto)
            else:
                texto = f"piso {degrau.numero}"
                _rotulo(d, ((x0 + x1) / 2, (y0 + y1) / 2), texto, fonte_pequena, ancora="mm",
                        cor_fundo=_rgba(cor, 150), largura_img=largura)
                rotulos.append(texto)

        if degrau.caixa_espelho is not None:
            x0, y0, x1, y1 = px(degrau.caixa_espelho)
            espessura = altura_espelho_px(degrau, largura, altura)
            if degrau.poligono_espelho:
                contorno = pts(degrau.poligono_espelho)
                d.polygon(contorno, fill=_rgba(cor, 70), outline=_rgba(cor, 255), width=linha)
                # seta no lado direito, com a altura vertical medida no polígono
                (_, ya), (xb, yb), (_, yc), (_, yd) = contorno
                y_topo, y_base = yb, yc
                x_seta = min(largura - ponta, xb + 3 * linha + ponta / 2)
            else:
                d.rectangle((x0, y0, x1, y1), outline=_rgba(cor, 255), width=linha, fill=_rgba(cor, 70))
                y_topo, y_base = y0, y1
                x_seta = min(largura - ponta, x1 + 3 * linha + ponta / 2)
            _seta_dupla(d, (x_seta, y_topo), (x_seta, y_base), _rgba(cor, 255), linha,
                        min(ponta, max(2.0, (y_base - y_topo) / 2.5)))
            y0, y1 = y_topo, y_base
            texto = texto_medida(f"e{degrau.numero}", espessura, calibracao, "vertical")
            _rotulo(d, (x_seta + ponta, (y0 + y1) / 2), texto, fonte_pequena, ancora="lm",
                    largura_img=largura)
            rotulos.append(texto)

        # Numeração do degrau (círculo à esquerda)
        referencia = degrau.caixa_espelho or degrau.caixa_piso
        x0, y0, x1, y1 = px(referencia)
        raio = max(11, round(15 * fator))
        cx, cy = max(raio + 2, x0 - raio - 4), (y0 + y1) / 2
        d.ellipse((cx - raio, cy - raio, cx + raio, cy + raio), fill=_rgba(cor, 235),
                  outline=(255, 255, 255, 255), width=2)
        d.text((cx, cy), str(degrau.numero), fill="#ffffff", font=fonte, anchor="mm")
        rotulos.append(f"degrau {degrau.numero}")

    # Rótulo da escada por último, acima da caixa, para não ser coberto pelos degraus
    if analise.caixa_escada is not None:
        caixa = px(analise.caixa_escada)
        texto = "limites aproximados da escada"
        _rotulo(d, (caixa[0] + 2, caixa[1] - 4), texto, fonte_pequena, ancora="lb",
                cor_fundo=(0, 120, 140, 200), largura_img=largura)
        rotulos.append(texto)

    # 5) Faixa superior com o estado da análise
    if not analise.possui_escada and not analise.degraus:
        linha1 = "Nenhuma escada identificada pela IA local"
    elif not analise.degraus:
        linha1 = "Região de escada identificada · degraus não delimitados"
    else:
        linha1 = (f"{analise.numero_degraus_visiveis} degrau(s) identificado(s) pela IA local · "
                  f"vista {analise.tipo_vista}")
    if calibracao is None:
        linha2 = "Marcações aproximadas · SEM calibração: valores em pixels, não em centímetros"
    else:
        linha2 = (f"Calibrado por: {calibracao.descricao} = "
                  f"{formatar_numero(calibracao.referencia.valor_cm, 1)} cm · "
                  f"estimativas (≈), confiança {calibracao.confianca}")
    altura_faixa = round(52 * fator) + 16
    d.rectangle((0, 0, largura, altura_faixa), fill=(10, 25, 47, 190))
    d.text((10, 6), linha1, fill="#ffffff", font=fonte)
    d.text((10, 6 + round(26 * fator) + 4), linha2, fill="#ffd166", font=fonte_pequena)
    rotulos.extend([linha1, linha2])

    resultado = Image.alpha_composite(base, camada).convert("RGB")
    return resultado, rotulos
