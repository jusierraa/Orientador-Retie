"""
============================================================================
ORIENTADOR RETIE - Pruebas del Procesador de Documentos RETIE
============================================================================
Descripción: Pruebas unitarias para rag/document_processor.py.
             PyPDFLoader se reemplaza por mocks para no depender del
             archivo PDF real (data/raw/RETIE.pdf) durante las pruebas.

Estrategia de mocks:
  - PyPDFLoader          → mock que devuelve Documents predefinidos
  - archivos en disco    → tmp_path de pytest

Cobertura:
  RetieDocumentProcessor.__init__
    ✓ valores por defecto correctos
    ✓ parámetros personalizados aceptados
    ✓ chunk_overlap >= chunk_size → ValueError
    ✓ chunk_overlap == chunk_size → ValueError
    ✓ separators personalizados

  _validate_pdf
    ✓ ruta inexistente   → FileNotFoundError
    ✓ archivo no-PDF     → ValueError
    ✓ PDF válido         → sin error

  _enrich_metadata (estático)
    ✓ añade source, total_pages, regulation
    ✓ no sobreescribe "page" existente

  _postprocess_chunks (estático)
    ✓ espacios múltiples colapsados
    ✓ chunks vacíos descartados
    ✓ chunk_index asignado secuencialmente (con saltos por descartados)
    ✓ strip al inicio/fin

  load_and_split (integración con mocks)
    ✓ retorna lista de Documents
    ✓ metadata enriquecida presente en chunks
    ✓ chunks vacíos no incluidos en resultado final
    ✓ RuntimeError si PyPDFLoader falla
============================================================================
"""

import pytest
from pathlib import Path
from unittest.mock import MagicMock, patch

from langchain_core.documents import Document

from rag.document_processor import (
    RetieDocumentProcessor,
    DEFAULT_CHUNK_SIZE,
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_SEPARATORS,
)


# ============================================================================
# Helpers
# ============================================================================

def _make_page(content: str, page_num: int = 0) -> Document:
    """Crea un Document de LangChain que simula una página PDF cargada."""
    return Document(page_content=content, metadata={"page": page_num, "source": "RETIE.pdf"})


def _make_fake_pages(n: int = 3) -> list[Document]:
    """Genera n páginas con texto técnico eléctrico simulado."""
    texts = [
        (
            "Artículo 10. Requisitos generales de instalaciones eléctricas. "
            "Toda instalación eléctrica debe diseñarse y construirse garantizando "
            "la seguridad de las personas y la protección del medio ambiente. "
            "Los conductores deben identificarse según la NTC 2050."
        ),
        (
            "Artículo 15. Puestas a tierra. La resistencia de puesta a tierra no "
            "debe superar los 25 ohmios en condiciones normales de operación. "
            "Se instalarán electrodos de acero recubierto de cobre según la norma."
        ),
        (
            "Artículo 20. Protecciones. Los dispositivos de protección deben "
            "coordinarse para garantizar la selectividad del sistema. "
            "Los interruptores automáticos deben cumplir con IEC 60898."
        ),
    ]
    return [_make_page(texts[i % len(texts)], i) for i in range(n)]


# ============================================================================
# __init__ — configuración del procesador
# ============================================================================

class TestRetieDocumentProcessorInit:
    def test_default_values(self):
        proc = RetieDocumentProcessor()
        assert proc.chunk_size    == DEFAULT_CHUNK_SIZE
        assert proc.chunk_overlap == DEFAULT_CHUNK_OVERLAP
        assert proc.separators    == DEFAULT_SEPARATORS

    def test_custom_chunk_size(self):
        proc = RetieDocumentProcessor(chunk_size=500, chunk_overlap=50)
        assert proc.chunk_size == 500

    def test_custom_chunk_overlap(self):
        proc = RetieDocumentProcessor(chunk_size=800, chunk_overlap=100)
        assert proc.chunk_overlap == 100

    def test_custom_separators(self):
        seps = ["\n\n", "\n", " "]
        proc = RetieDocumentProcessor(separators=seps)
        assert proc.separators == seps

    def test_chunk_overlap_equal_to_chunk_size_raises(self):
        with pytest.raises(ValueError, match="chunk_overlap"):
            RetieDocumentProcessor(chunk_size=500, chunk_overlap=500)

    def test_chunk_overlap_greater_than_chunk_size_raises(self):
        with pytest.raises(ValueError, match="chunk_overlap"):
            RetieDocumentProcessor(chunk_size=200, chunk_overlap=300)

    def test_splitter_created_on_init(self):
        proc = RetieDocumentProcessor()
        assert proc._splitter is not None


# ============================================================================
# _validate_pdf
# ============================================================================

class TestValidatePdf:
    def test_nonexistent_path_raises_file_not_found(self, tmp_path: Path):
        proc = RetieDocumentProcessor()
        with pytest.raises(FileNotFoundError, match="RETIE"):
            proc._validate_pdf(tmp_path / "no_existe.pdf")

    def test_non_pdf_extension_raises_value_error(self, tmp_path: Path):
        txt_file = tmp_path / "documento.txt"
        txt_file.write_text("contenido")
        proc = RetieDocumentProcessor()
        with pytest.raises(ValueError, match="no es un PDF"):
            proc._validate_pdf(txt_file)

    def test_valid_pdf_path_passes(self, tmp_path: Path):
        pdf_file = tmp_path / "RETIE.pdf"
        pdf_file.write_bytes(b"%PDF-1.4 fake content")
        proc = RetieDocumentProcessor()
        # No debe lanzar excepción
        proc._validate_pdf(pdf_file)


# ============================================================================
# _enrich_metadata (método estático)
# ============================================================================

class TestEnrichMetadata:
    def test_adds_source_name(self):
        pages = [_make_page("texto", 0)]
        RetieDocumentProcessor._enrich_metadata(pages, "RETIE.pdf", 100)
        assert pages[0].metadata["source"] == "RETIE.pdf"

    def test_adds_total_pages(self):
        pages = [_make_page("texto", 0), _make_page("texto 2", 1)]
        RetieDocumentProcessor._enrich_metadata(pages, "RETIE.pdf", 50)
        assert all(p.metadata["total_pages"] == 50 for p in pages)

    def test_adds_regulation(self):
        pages = [_make_page("texto", 0)]
        RetieDocumentProcessor._enrich_metadata(pages, "RETIE.pdf", 1)
        assert pages[0].metadata["regulation"] == "RETIE - Resolución 90708 de 2013"

    def test_preserves_existing_page_number(self):
        pages = [_make_page("texto", page_num=7)]
        RetieDocumentProcessor._enrich_metadata(pages, "RETIE.pdf", 10)
        assert pages[0].metadata["page"] == 7

    def test_enriches_all_pages(self):
        pages = _make_fake_pages(5)
        RetieDocumentProcessor._enrich_metadata(pages, "RETIE.pdf", 5)
        for page in pages:
            assert "regulation" in page.metadata
            assert "total_pages" in page.metadata


# ============================================================================
# _postprocess_chunks (método estático)
# ============================================================================

class TestPostprocessChunks:
    def test_collapses_multiple_spaces(self):
        chunks = [Document(page_content="texto   con    espacios", metadata={})]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        assert result[0].page_content == "texto con espacios"

    def test_collapses_tabs_and_newlines(self):
        chunks = [Document(page_content="línea1\n\nlinea2\t\tlinea3", metadata={})]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        assert result[0].page_content == "línea1 linea2 linea3"

    def test_strips_leading_trailing_whitespace(self):
        chunks = [Document(page_content="  texto con espacios  ", metadata={})]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        assert result[0].page_content == "texto con espacios"

    def test_empty_chunk_discarded(self):
        chunks = [
            Document(page_content="   ", metadata={}),
            Document(page_content="\n\n\t", metadata={}),
        ]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        assert result == []

    def test_mixed_valid_and_empty_chunks(self):
        chunks = [
            Document(page_content="Texto válido del RETIE", metadata={}),
            Document(page_content="   ", metadata={}),
            Document(page_content="Otro texto normativo", metadata={}),
        ]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        assert len(result) == 2
        assert result[0].page_content == "Texto válido del RETIE"
        assert result[1].page_content == "Otro texto normativo"

    def test_chunk_index_assigned_globally(self):
        chunks = [
            Document(page_content="Chunk A", metadata={}),
            Document(page_content="Chunk B", metadata={}),
            Document(page_content="Chunk C", metadata={}),
        ]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        indices = [c.metadata["chunk_index"] for c in result]
        assert indices == [0, 1, 2]

    def test_chunk_index_skips_discarded(self):
        # El índice es el del input original, no el del output filtrado
        chunks = [
            Document(page_content="Válido A", metadata={}),
            Document(page_content="   ", metadata={}),   # será descartado (idx=1)
            Document(page_content="Válido B", metadata={}),
        ]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        # idx=0 y idx=2 (el del medio fue descartado antes de asignar)
        assert result[0].metadata["chunk_index"] == 0
        assert result[1].metadata["chunk_index"] == 2

    def test_preserves_existing_metadata(self):
        chunks = [
            Document(page_content="Texto", metadata={"page": 5, "source": "RETIE.pdf"})
        ]
        result = RetieDocumentProcessor._postprocess_chunks(chunks)
        assert result[0].metadata["page"] == 5
        assert result[0].metadata["source"] == "RETIE.pdf"

    def test_empty_input_returns_empty_list(self):
        assert RetieDocumentProcessor._postprocess_chunks([]) == []


# ============================================================================
# load_and_split — integración con PyPDFLoader mockeado
# ============================================================================

LOADER_TARGET = "rag.document_processor.RetieDocumentProcessor._load_pages"


class TestLoadAndSplit:
    def _fake_pdf(self, tmp_path: Path) -> Path:
        """Crea un archivo .pdf falso en disco (solo necesitamos que exista)."""
        pdf = tmp_path / "RETIE.pdf"
        pdf.write_bytes(b"%PDF-1.4 fake")
        return pdf

    def test_returns_list_of_documents(self, tmp_path: Path):
        fake_pages = _make_fake_pages(3)
        with patch(LOADER_TARGET, return_value=fake_pages):
            proc = RetieDocumentProcessor()
            chunks = proc.load_and_split(self._fake_pdf(tmp_path))
        assert isinstance(chunks, list)
        assert all(isinstance(c, Document) for c in chunks)

    def test_chunks_contain_text(self, tmp_path: Path):
        fake_pages = _make_fake_pages(2)
        with patch(LOADER_TARGET, return_value=fake_pages):
            proc = RetieDocumentProcessor()
            chunks = proc.load_and_split(self._fake_pdf(tmp_path))
        assert all(len(c.page_content) > 0 for c in chunks)

    def test_chunks_have_regulation_metadata(self, tmp_path: Path):
        fake_pages = _make_fake_pages(2)
        with patch(LOADER_TARGET, return_value=fake_pages):
            proc = RetieDocumentProcessor()
            chunks = proc.load_and_split(self._fake_pdf(tmp_path))
        assert all("regulation" in c.metadata for c in chunks)

    def test_chunks_have_chunk_index(self, tmp_path: Path):
        fake_pages = _make_fake_pages(2)
        with patch(LOADER_TARGET, return_value=fake_pages):
            proc = RetieDocumentProcessor()
            chunks = proc.load_and_split(self._fake_pdf(tmp_path))
        assert all("chunk_index" in c.metadata for c in chunks)

    def test_nonexistent_pdf_raises_file_not_found(self, tmp_path: Path):
        proc = RetieDocumentProcessor()
        with pytest.raises(FileNotFoundError):
            proc.load_and_split(tmp_path / "no_existe.pdf")

    def test_loader_runtime_error_propagates(self, tmp_path: Path):
        with patch(LOADER_TARGET, side_effect=RuntimeError("PDF corrupto")):
            proc = RetieDocumentProcessor()
            with pytest.raises(RuntimeError, match="PDF corrupto"):
                proc.load_and_split(self._fake_pdf(tmp_path))

    def test_chunk_size_respected(self, tmp_path: Path):
        """Ningún chunk debe superar el chunk_size configurado."""
        max_size = 300
        fake_pages = _make_fake_pages(3)
        with patch(LOADER_TARGET, return_value=fake_pages):
            proc = RetieDocumentProcessor(chunk_size=max_size, chunk_overlap=50)
            chunks = proc.load_and_split(self._fake_pdf(tmp_path))
        oversized = [c for c in chunks if len(c.page_content) > max_size]
        assert oversized == [], (
            f"Se encontraron {len(oversized)} chunks > {max_size} chars"
        )

    def test_pages_with_only_whitespace_excluded(self, tmp_path: Path):
        """Páginas en blanco no deben generar chunks en el resultado."""
        pages = [
            _make_page("Texto normativo válido para fragmentación correcta.", 0),
            _make_page("   \n\n\t   ", 1),  # página en blanco
        ]
        with patch(LOADER_TARGET, return_value=pages):
            proc = RetieDocumentProcessor()
            chunks = proc.load_and_split(self._fake_pdf(tmp_path))
        assert all(c.page_content.strip() != "" for c in chunks)

    def test_source_name_in_metadata(self, tmp_path: Path):
        fake_pages = _make_fake_pages(1)
        pdf_path = self._fake_pdf(tmp_path)
        with patch(LOADER_TARGET, return_value=fake_pages):
            proc = RetieDocumentProcessor()
            chunks = proc.load_and_split(pdf_path)
        assert all(c.metadata.get("source") == "RETIE.pdf" for c in chunks)
