"""
interface/estilos.py
Identidade visual centralizada: cores, fontes, estilos ttk e ícone.

Criado para evitar repetir cores e fontes em cada tela (ajuste em relação
à estrutura inicial do projeto).
"""

from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from calculos.acessibilidade import (
    STATUS_ATENCAO,
    STATUS_ATENDE,
    STATUS_INFO,
    STATUS_NAO_ATENDE,
)

FONTE = "Segoe UI"

CORES = {
    "fundo": "#f0f4f8",
    "cartao": "#ffffff",
    "primaria": "#1f5f99",
    "primaria_escura": "#174a78",
    "destaque": "#f0b429",
    "texto": "#102a43",
    "texto_suave": "#486581",
    "erro": "#b42318",
    "borda": "#d9e2ec",
}

# status -> (cor do texto, cor de fundo)
CORES_STATUS = {
    STATUS_ATENDE: ("#1b7a43", "#e3f9e5"),
    STATUS_NAO_ATENDE: ("#b42318", "#fde8e8"),
    STATUS_ATENCAO: ("#8a5300", "#fff4d6"),
    STATUS_INFO: ("#1f5f99", "#e6f0fa"),
}


def configurar_estilos(raiz):
    estilo = ttk.Style(raiz)
    estilo.theme_use("clam")
    fundo, cartao = CORES["fundo"], CORES["cartao"]

    estilo.configure(".", font=(FONTE, 10), background=fundo, foreground=CORES["texto"])
    estilo.configure("TFrame", background=fundo)
    estilo.configure("Cartao.TFrame", background=cartao, relief="solid", borderwidth=1)
    estilo.configure("CartaoInterno.TFrame", background=cartao)
    estilo.configure("TLabel", background=fundo, foreground=CORES["texto"])
    estilo.configure("Cartao.TLabel", background=cartao)
    estilo.configure("Titulo.TLabel", background=cartao, foreground=CORES["primaria"],
                     font=(FONTE, 28, "bold"))
    estilo.configure("Subtitulo.TLabel", background=cartao, foreground=CORES["texto_suave"],
                     font=(FONTE, 12))
    estilo.configure("Cabecalho.TLabel", background=fundo, foreground=CORES["primaria"],
                     font=(FONTE, 16, "bold"))
    estilo.configure("Secao.TLabel", background=cartao, foreground=CORES["texto"],
                     font=(FONTE, 11, "bold"))
    estilo.configure("Ajuda.TLabel", background=cartao, foreground=CORES["texto_suave"],
                     font=(FONTE, 9))
    estilo.configure("Rodape.TLabel", background=fundo, foreground=CORES["texto_suave"],
                     font=(FONTE, 9))
    estilo.configure("Erro.TLabel", background=cartao, foreground=CORES["erro"],
                     font=(FONTE, 9, "bold"))
    estilo.configure("Status.TLabel", background=fundo, foreground=CORES["texto_suave"],
                     font=(FONTE, 9))

    estilo.configure("TButton", padding=(12, 6), font=(FONTE, 10))
    estilo.configure("Primario.TButton", padding=(18, 9), font=(FONTE, 11, "bold"),
                     foreground="#ffffff", background=CORES["primaria"],
                     bordercolor=CORES["primaria_escura"])
    estilo.map("Primario.TButton",
               background=[("pressed", CORES["primaria_escura"]),
                           ("active", CORES["primaria_escura"])],
               foreground=[("disabled", "#d9e2ec")])

    estilo.configure("TCheckbutton", background=cartao)
    estilo.configure("TEntry", padding=5)
    estilo.configure("Erro.TEntry", padding=5, fieldbackground="#fde8e8",
                     bordercolor=CORES["erro"])
    estilo.configure("TCombobox", padding=4)
    estilo.configure("TNotebook", background=fundo)
    estilo.configure("TNotebook.Tab", padding=(14, 6), font=(FONTE, 10))
    return estilo


def criar_imagem_logo(tamanho=64):
    """Desenha o ícone (piso, degrau e rampa) com Pillow."""
    img = Image.new("RGBA", (tamanho, tamanho), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    t = tamanho
    d.rounded_rectangle((0, 0, t - 1, t - 1), radius=t // 6, fill=CORES["primaria"])
    d.rectangle((int(t * 0.62), int(t * 0.40), int(t * 0.88), int(t * 0.78)), fill="#bcccdc")
    d.polygon([(int(t * 0.12), int(t * 0.78)), (int(t * 0.62), int(t * 0.40)),
               (int(t * 0.62), int(t * 0.78))], fill=CORES["destaque"])
    d.line([(int(t * 0.10), int(t * 0.80)), (int(t * 0.90), int(t * 0.80))],
           fill="#ffffff", width=max(1, t // 20))
    return img


def aplicar_icone(janela):
    """Define o ícone da janela. Devolve a referência da imagem (precisa ser mantida)."""
    try:
        foto = ImageTk.PhotoImage(criar_imagem_logo(64))
        janela.iconphoto(True, foto)
        return foto
    except Exception:
        return None
