"""
Extração de texto dos documentos enviados pelos PCs da rede (manuais, procedimentos, POPs).

Formatos aceitos: .pdf (texto selecionável), .txt e .md.
PDF escaneado (imagem) não tem texto: precisa de OCR antes (fora do escopo deste projeto).
"""
import io
import re
from pathlib import Path

EXTENSOES = {".pdf", ".txt", ".md"}
TAMANHO_MAXIMO = 10 * 1024 * 1024        # 10 MB


class DocumentoInvalido(ValueError):
    pass


def extrair_texto(nome_arquivo: str, conteudo: bytes) -> str:
    ext = Path(nome_arquivo).suffix.lower()
    if ext not in EXTENSOES:
        raise DocumentoInvalido(f"formato {ext or '(sem extensão)'} não aceito; envie PDF, TXT ou MD")
    if len(conteudo) > TAMANHO_MAXIMO:
        raise DocumentoInvalido("arquivo maior que 10 MB")
    if ext == ".pdf":
        from pypdf import PdfReader
        try:
            leitor = PdfReader(io.BytesIO(conteudo))
            paginas = [(p.extract_text() or "").strip() for p in leitor.pages]
        except Exception as e:
            raise DocumentoInvalido(f"não consegui ler o PDF ({type(e).__name__})") from e
        # cada página vira uma "seção": a fonte citada fica "manual.pdf (Página 3)"
        texto = "\n\n".join(f"# Página {i}\n\n{t}" for i, t in enumerate(paginas, 1) if t)
    else:
        for codificacao in ("utf-8", "latin-1"):
            try:
                texto = conteudo.decode(codificacao)
                break
            except UnicodeDecodeError:
                continue
    texto = re.sub(r"\n{3,}", "\n\n", texto.replace("\r\n", "\n")).strip()
    if len(texto) < 50:
        raise DocumentoInvalido("o documento não tem texto suficiente (PDF escaneado precisa de OCR)")
    return texto
