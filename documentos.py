"""
Documentos enviados pelos PCs da rede: manuais, procedimentos, políticas e MODELOS de arquivo.

Dois usos:
  1. TEXTO para a busca (RAG): extraído de .pdf (texto selecionável), .docx, .txt e .md.
  2. ARQUIVO ORIGINAL para download: modelos de relatório, de manual, planilhas e apresentações
     (.docx, .xlsx, .pptx, .pdf...). O agente cita o modelo e a página mostra o link para baixar e editar.

Modelos costumam ter pouco texto próprio (são campos para preencher). Por isso o envio aceita uma
DESCRIÇÃO ("para que serve este arquivo"), que também entra na busca.
PDF escaneado (imagem) não tem texto: precisa de OCR antes. .doc/.xls antigos: salve como .docx/.xlsx.
"""
import io
import re
from pathlib import Path

EXTENSOES_TEXTO = {".pdf", ".txt", ".md", ".docx"}              # extraímos o texto
EXTENSOES_SO_DOWNLOAD = {".xlsx", ".pptx"}                      # só o arquivo + a descrição entram
EXTENSOES = EXTENSOES_TEXTO | EXTENSOES_SO_DOWNLOAD
TAMANHO_MAXIMO = 10 * 1024 * 1024                               # 10 MB
TIPOS_MIME = {
    ".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


class DocumentoInvalido(ValueError):
    pass


def _texto_docx(conteudo: bytes) -> str:
    """Parágrafos (títulos viram seções '#') e tabelas (linhas 'célula | célula'), na ordem do documento."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    try:
        documento = docx.Document(io.BytesIO(conteudo))
    except Exception as e:
        raise DocumentoInvalido(f"não consegui ler o Word ({type(e).__name__}); salve como .docx e tente de novo") from e
    partes = []
    for p in documento.sections[0].header.paragraphs if documento.sections else []:
        if p.text.strip():
            partes.append(p.text.strip())
    for bloco in documento.element.body.iterchildren():
        if bloco.tag.endswith("}p"):
            p = Paragraph(bloco, documento)
            texto = p.text.strip()
            if not texto:
                continue
            estilo = (p.style.name or "").lower() if p.style is not None else ""
            partes.append(f"# {texto}" if estilo.startswith(("heading", "título", "titulo", "title")) else texto)
        elif bloco.tag.endswith("}tbl"):
            linhas = []
            for linha in Table(bloco, documento).rows:
                celulas = []
                for c in linha.cells:                    # células mescladas repetem o texto: mostra uma vez
                    t = c.text.strip()
                    if t and (not celulas or celulas[-1] != t):
                        celulas.append(t)
                if celulas:
                    linhas.append(" | ".join(celulas))
            if linhas:
                partes.append("\n".join(linhas))
    unicos = []                                          # o título costuma estar no cabeçalho E no corpo
    for parte in partes:
        if parte.lstrip("# ") not in {u.lstrip("# ") for u in unicos}:
            unicos.append(parte)
    return "\n\n".join(unicos)


def extrair_texto(nome_arquivo: str, conteudo: bytes, descricao: str = "") -> str:
    """Texto que vai para a busca: a descrição do envio + o texto extraído do arquivo."""
    ext = Path(nome_arquivo).suffix.lower()
    if ext not in EXTENSOES:
        aceitos = ", ".join(sorted(e.lstrip(".").upper() for e in EXTENSOES))
        dica = " (salve o arquivo antigo como .docx ou .xlsx)" if ext in (".doc", ".xls", ".ppt") else ""
        raise DocumentoInvalido(f"formato {ext or '(sem extensão)'} não aceito{dica}; formatos aceitos: {aceitos}")
    if len(conteudo) > TAMANHO_MAXIMO:
        raise DocumentoInvalido("arquivo maior que 10 MB")
    texto = ""
    if ext == ".pdf":
        from pypdf import PdfReader
        try:
            paginas = [(p.extract_text() or "").strip() for p in PdfReader(io.BytesIO(conteudo)).pages]
        except Exception as e:
            raise DocumentoInvalido(f"não consegui ler o PDF ({type(e).__name__})") from e
        texto = "\n\n".join(f"# Página {i}\n\n{t}" for i, t in enumerate(paginas, 1) if t)
    elif ext == ".docx":
        texto = _texto_docx(conteudo)
    elif ext in (".txt", ".md"):
        for codificacao in ("utf-8", "latin-1"):
            try:
                texto = conteudo.decode(codificacao)
                break
            except UnicodeDecodeError:
                continue
    descricao = descricao.strip()
    if descricao:
        texto = f"# Para que serve este arquivo\n\n{descricao}\n\n{texto}"
    texto = re.sub(r"\n{3,}", "\n\n", texto.replace("\r\n", "\n")).strip()
    if len(texto) < 50:
        if ext in EXTENSOES_SO_DOWNLOAD:
            raise DocumentoInvalido("para planilhas e apresentações, descreva em 'Para que serve este arquivo' "
                                    "o que o modelo contém e quando usar (é isso que a busca vai encontrar)")
        raise DocumentoInvalido("o documento tem pouco texto: preencha 'Para que serve este arquivo' "
                                "(PDF escaneado precisa de OCR)")
    return texto
