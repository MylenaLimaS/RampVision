"""
ia/modelos.py
Gerencia os modelos de IA locais: onde ficam, como são baixados (uma única
vez), como são verificados e qual motor de execução é usado.

Modelos (formato ONNX, executados na CPU, sem internet após o download):

1. SegFormer-B0 treinado no ADE20K (150 classes, incluindo "stairs",
   "stairway", "step", "railing", "sidewalk", "door"...): segmentação
   semântica — diz O QUE está em cada pixel. ~15 MB.
   Licença dos pesos: NVIDIA Source Code License (uso não comercial /
   pesquisa e avaliação), adequada a um trabalho acadêmico.
2. Depth Anything V2 Small: estimativa de profundidade RELATIVA a partir de
   uma única foto (não métrica). Usada para diferenciar espelhos (faces
   verticais) de pisos (superfícies horizontais). ~100 MB. Licença Apache-2.0.
   É opcional: sem ele, a classificação usa uma heurística menos confiável.

Motores de execução (escolhidos automaticamente):
- onnxruntime (preferido; disponível para Python até 3.13/3.14);
- OpenCV DNN (cv2.dnn), usado quando o onnxruntime não está instalado
  (ex.: Python 3.15). Defina RAMPVISION_MOTOR=opencv para forçar.

Nada é baixado sem o usuário pedir (botão na tela de IA ou
ferramentas/baixar_modelos.py). Não há envio de imagens para a internet.
"""

import hashlib
import importlib.util
import json
import os
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional, Tuple

RAIZ_PROJETO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PASTA_MODELOS = os.path.join(RAIZ_PROJETO, "modelos")
ARQUIVO_MANIFESTO = "manifesto.json"
VARIAVEL_MOTOR = "RAMPVISION_MOTOR"


@dataclass(frozen=True)
class EspecificacaoModelo:
    chave: str
    nome: str
    arquivo: str
    urls: Tuple[str, ...]
    tamanho_minimo_bytes: int
    licenca: str
    obrigatorio: bool
    funcao: str
    extras: Tuple[Tuple[str, Tuple[str, ...]], ...] = field(default_factory=tuple)


SEGMENTACAO = EspecificacaoModelo(
    chave="segmentacao",
    nome="SegFormer-B0 ADE20K (segmentação semântica)",
    arquivo="segformer_b0_ade20k.onnx",
    urls=("https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512/resolve/main/onnx/model.onnx",
          "https://huggingface.co/optimum/segformer-b0-finetuned-ade-512-512/resolve/main/model.onnx"),
    tamanho_minimo_bytes=8_000_000,
    licenca="NVIDIA Source Code License (uso não comercial / pesquisa)",
    obrigatorio=True,
    funcao="Localiza escadas, degraus, corrimãos, portas, obstáculos e áreas livres.",
    extras=(("segformer_b0_ade20k_config.json",
             ("https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512/resolve/main/config.json",
              "https://huggingface.co/optimum/segformer-b0-finetuned-ade-512-512/resolve/main/config.json")),),
)

PROFUNDIDADE = EspecificacaoModelo(
    chave="profundidade",
    nome="Depth Anything V2 Small (profundidade relativa)",
    arquivo="depth_anything_v2_small.onnx",
    urls=("https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx",),
    tamanho_minimo_bytes=50_000_000,
    licenca="Apache-2.0",
    obrigatorio=False,
    funcao="Diferencia espelhos (faces verticais) de pisos (superfícies horizontais).",
)

MODELOS = (SEGMENTACAO, PROFUNDIDADE)


class ErroModelo(Exception):
    """Problema com os arquivos ou com a execução dos modelos locais."""


def caminho_modelo(especificacao, pasta=PASTA_MODELOS):
    return os.path.join(pasta, especificacao.arquivo)


@dataclass
class SituacaoModelo:
    especificacao: EspecificacaoModelo
    presente: bool
    caminho: str
    tamanho_bytes: int


def verificar_modelos(pasta=PASTA_MODELOS):
    situacoes = []
    for esp in MODELOS:
        caminho = caminho_modelo(esp, pasta)
        tamanho = os.path.getsize(caminho) if os.path.isfile(caminho) else 0
        situacoes.append(SituacaoModelo(esp, tamanho >= esp.tamanho_minimo_bytes, caminho, tamanho))
    return situacoes


def modelos_obrigatorios_presentes(pasta=PASTA_MODELOS):
    return all(s.presente for s in verificar_modelos(pasta) if s.especificacao.obrigatorio)


# ----------------------------------------------------------------------------
# Download (somente quando o usuário pede)
# ----------------------------------------------------------------------------

def _baixar_arquivo(urls, destino, progresso=None, rotulo="", abridor=None):
    abrir = abridor or (lambda url: urllib.request.urlopen(url, timeout=60))
    ultimo_erro = None
    for url in urls:
        temporario = destino + ".part"
        try:
            with abrir(url) as resposta, open(temporario, "wb") as saida:
                total = int(resposta.headers.get("Content-Length") or 0) if hasattr(resposta, "headers") else 0
                recebido = 0
                while True:
                    bloco = resposta.read(1024 * 256)
                    if not bloco:
                        break
                    saida.write(bloco)
                    recebido += len(bloco)
                    if progresso:
                        progresso(rotulo, recebido, total)
            os.replace(temporario, destino)
            return url
        except (urllib.error.URLError, OSError) as erro:
            ultimo_erro = erro
            if os.path.exists(temporario):
                os.remove(temporario)
    raise ErroModelo(f"Não foi possível baixar {os.path.basename(destino)}: {ultimo_erro}. "
                     f"Verifique a internet (o download é necessário apenas uma vez).")


def _sha256(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1024 * 1024), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def baixar_modelos(pasta=PASTA_MODELOS, incluir_opcionais=True, progresso=None, abridor=None):
    """Baixa os modelos ausentes, confere tamanho e se o ONNX abre, e registra o SHA-256."""
    os.makedirs(pasta, exist_ok=True)
    manifesto_caminho = os.path.join(pasta, ARQUIVO_MANIFESTO)
    try:
        with open(manifesto_caminho, encoding="utf-8") as f:
            manifesto = json.load(f)
    except (OSError, json.JSONDecodeError):
        manifesto = {}

    baixados = []
    for esp in MODELOS:
        if not esp.obrigatorio and not incluir_opcionais:
            continue
        for arquivo_extra, urls_extra in esp.extras:
            destino_extra = os.path.join(pasta, arquivo_extra)
            if not os.path.isfile(destino_extra):
                _baixar_arquivo(urls_extra, destino_extra, progresso, arquivo_extra, abridor)
        destino = caminho_modelo(esp, pasta)
        if os.path.isfile(destino) and os.path.getsize(destino) >= esp.tamanho_minimo_bytes:
            continue
        url = _baixar_arquivo(esp.urls, destino, progresso, esp.nome, abridor)
        if os.path.getsize(destino) < esp.tamanho_minimo_bytes:
            os.remove(destino)
            raise ErroModelo(f"O arquivo baixado para '{esp.nome}' está incompleto.")
        try:
            SessaoONNX(destino)
        except ErroModelo:
            os.remove(destino)
            raise
        manifesto[esp.arquivo] = {"origem": url, "sha256": _sha256(destino),
                                  "bytes": os.path.getsize(destino), "licenca": esp.licenca}
        baixados.append(esp.nome)
    with open(manifesto_caminho, "w", encoding="utf-8") as f:
        json.dump(manifesto, f, ensure_ascii=False, indent=2)
    return baixados


# ----------------------------------------------------------------------------
# Execução ONNX
# ----------------------------------------------------------------------------

def motor_disponivel():
    """Nome do motor que será usado: 'onnxruntime' ou 'opencv-dnn'."""
    if os.environ.get(VARIAVEL_MOTOR, "").lower() == "opencv":
        return "opencv-dnn"
    return "onnxruntime" if importlib.util.find_spec("onnxruntime") else "opencv-dnn"


class SessaoONNX:
    """Executa um modelo ONNX com onnxruntime ou, na falta dele, com OpenCV DNN."""

    def __init__(self, caminho, motor=None):
        if not os.path.isfile(caminho):
            raise ErroModelo(f"Modelo não encontrado: {caminho}")
        self.caminho = caminho
        self.motor = motor or motor_disponivel()
        self._trava = threading.Lock()
        try:
            if self.motor == "onnxruntime":
                import onnxruntime as ort
                opcoes = ort.SessionOptions()
                opcoes.log_severity_level = 3
                self._sessao = ort.InferenceSession(caminho, sess_options=opcoes,
                                                    providers=["CPUExecutionProvider"])
                self.nome_entrada = self._sessao.get_inputs()[0].name
            else:
                import cv2
                self._rede = cv2.dnn.readNetFromONNX(caminho)
                self.nome_entrada = None
        except Exception as erro:  # arquivo corrompido ou operação não suportada
            raise ErroModelo(f"Não foi possível carregar o modelo {os.path.basename(caminho)} "
                             f"com {self.motor}: {erro}") from None

    def executar(self, tensor):
        """Recebe um tensor float32 NCHW e devolve a primeira saída como numpy."""
        with self._trava:
            try:
                if self.motor == "onnxruntime":
                    return self._sessao.run(None, {self.nome_entrada: tensor})[0]
                self._rede.setInput(tensor)
                return self._rede.forward()
            except Exception as erro:
                raise ErroModelo(f"Falha ao executar o modelo com {self.motor}: {erro}") from None


_cache_sessoes = {}
_trava_cache = threading.Lock()


def obter_sessao(especificacao, pasta=PASTA_MODELOS) -> Optional[SessaoONNX]:
    """Sessão em cache (carregar o modelo é a parte lenta). None se o arquivo não existir."""
    caminho = caminho_modelo(especificacao, pasta)
    if not os.path.isfile(caminho) or os.path.getsize(caminho) < especificacao.tamanho_minimo_bytes:
        return None
    chave = (caminho, motor_disponivel())
    with _trava_cache:
        if chave not in _cache_sessoes:
            _cache_sessoes[chave] = SessaoONNX(caminho)
        return _cache_sessoes[chave]
