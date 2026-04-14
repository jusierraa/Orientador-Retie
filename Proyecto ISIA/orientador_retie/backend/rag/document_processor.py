"""
============================================================================
ORIENTADOR RETIE - Procesador de Documentos RETIE
============================================================================
Descripción: Carga el PDF del reglamento RETIE y lo segmenta en chunks
             optimizados para ser vectorizados e indexados en ChromaDB.

Autor: Data Engineering Team
Fecha: Abril 2026

Patrones aplicados:
  - Adapter: Encapsula PyPDFLoader y RecursiveCharacterTextSplitter de
             LangChain, evitando acoplar el resto del sistema a sus APIs.
  - Single Responsibility: Esta clase SOLO carga y segmenta; no vectoriza
             ni escribe en ChromaDB (esa responsabilidad va en otro módulo).

Dependencias (ver requirements.txt):
  - langchain==0.1.7
  - langchain-community>=0.0.20
  - pypdf>=3.17.0
============================================================================
"""

import logging
from pathlib import Path
from typing import List, Optional

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

logger = logging.getLogger(__name__)


# ============================================================================
# Constantes de segmentación
# ============================================================================

# 1 000 chars ≈ 180-200 palabras ≈ un párrafo técnico completo del RETIE.
# Suficiente para que el chunk sea autónomo semánticamente, pero pequeño
# para que el embedding lo represente con precisión.
DEFAULT_CHUNK_SIZE: int = 1000

# 200 chars de solapamiento garantizan que una oración que cruza el límite
# de dos chunks quede representada en ambos, sin perder contexto normativo.
DEFAULT_CHUNK_OVERLAP: int = 200

# Jerarquía de separadores: RecursiveCharacterTextSplitter intenta primero
# el separador más semánticamente relevante antes de cortar de forma bruta.
# El orden va de mayor a menor carga semántica:
#   \n\n  → fin de párrafo / artículo
#   \n    → fin de línea
#   .     → fin de oración
#   " "   → separación de palabras (último recurso legible)
#   ""    → corte de carácter (solo si no hay otra opción)
DEFAULT_SEPARATORS: List[str] = ["\n\n", "\n", ".", " ", ""]


# ============================================================================
# Clase principal: RetieDocumentProcessor
# ============================================================================


class RetieDocumentProcessor:
    """
    Adapter para cargar y segmentar el reglamento RETIE desde un archivo PDF.

    Encapsula PyPDFLoader (LangChain) y RecursiveCharacterTextSplitter para
    producir una lista de ``langchain.schema.Document`` lista para ser
    enviada al pipeline de vectorización (embeddings → ChromaDB).

    Attributes:
        chunk_size (int): Tamaño máximo de cada chunk en caracteres.
        chunk_overlap (int): Caracteres compartidos entre chunks consecutivos.
        separators (List[str]): Jerarquía de separadores para el splitter.

    Example:
        >>> processor = RetieDocumentProcessor()
        >>> chunks = processor.load_and_split("data/raw/RETIE.pdf")
        >>> print(f"Total chunks: {len(chunks)}")
        >>> print(chunks[0].page_content[:200])
        >>> print(chunks[0].metadata)
    """

    def __init__(
        self,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
        separators: Optional[List[str]] = None,
    ) -> None:
        """
        Inicializa el procesador con la estrategia de segmentación.

        Args:
            chunk_size:   Tamaño máximo de cada chunk (chars). Default 1000.
            chunk_overlap: Solapamiento entre chunks (chars). Default 200.
            separators:   Lista de separadores en orden de preferencia.
                          Si es None usa DEFAULT_SEPARATORS.

        Raises:
            ValueError: Si chunk_overlap >= chunk_size (configuración inválida).
        """
        if chunk_overlap >= chunk_size:
            raise ValueError(
                f"chunk_overlap ({chunk_overlap}) debe ser menor que " f"chunk_size ({chunk_size})."
            )

        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separators = separators or DEFAULT_SEPARATORS

        # Instanciar el splitter una sola vez (reutilizable para múltiples PDFs)
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            separators=self.separators,
            length_function=len,
            is_separator_regex=False,
        )

        logger.debug(
            "RetieDocumentProcessor inicializado | "
            f"chunk_size={self.chunk_size} | chunk_overlap={self.chunk_overlap}"
        )

    # -------------------------------------------------------------------------
    # Método público principal
    # -------------------------------------------------------------------------

    def load_and_split(self, pdf_path: str | Path) -> List[Document]:
        """
        Carga el PDF del RETIE y lo divide en chunks para vectorización.

        Flujo interno:
          1. Validar existencia del PDF.
          2. Cargar con PyPDFLoader → lista de Document (1 por página).
          3. Enriquecer metadata de cada página con información de origen.
          4. Aplicar RecursiveCharacterTextSplitter → lista de chunks.
          5. Limpiar texto de artefactos del PDF (espacios múltiples, etc.).

        Args:
            pdf_path: Ruta absoluta o relativa al archivo PDF del RETIE.

        Returns:
            List[Document]: Chunks listos para ser vectorizados. Cada
            Document contiene:
              - page_content (str): Fragmento de texto del reglamento.
              - metadata (dict): {
                    "source": str,       # nombre del archivo
                    "page": int,         # número de página (0-indexed)
                    "total_pages": int,  # total de páginas del PDF
                    "chunk_index": int,  # índice del chunk (global)
                    "regulation": str,   # "RETIE - Resolución 90708 de 2013"
                }

        Raises:
            FileNotFoundError: Si el PDF no existe en la ruta indicada.
            RuntimeError: Si ocurre un error al leer o procesar el PDF.
        """
        pdf_path = Path(pdf_path).resolve()
        self._validate_pdf(pdf_path)

        logger.info(f"Cargando PDF: {pdf_path.name} ({pdf_path.stat().st_size / 1024:.1f} KB)")

        # ── Paso 1: Cargar páginas ────────────────────────────────────────────
        raw_pages = self._load_pages(pdf_path)
        total_pages = len(raw_pages)
        logger.info(f"Páginas cargadas: {total_pages}")

        # ── Paso 2: Enriquecer metadata ───────────────────────────────────────
        self._enrich_metadata(raw_pages, source_name=pdf_path.name, total_pages=total_pages)

        # ── Paso 3: Segmentar ─────────────────────────────────────────────────
        chunks = self._splitter.split_documents(raw_pages)
        logger.info(
            f"Segmentación completa: {len(chunks)} chunks generados "
            f"(size={self.chunk_size}, overlap={self.chunk_overlap})"
        )

        # ── Paso 4: Limpiar texto y numerar chunks ────────────────────────────
        chunks = self._postprocess_chunks(chunks)

        self._log_statistics(chunks)
        return chunks

    # -------------------------------------------------------------------------
    # Métodos privados de soporte
    # -------------------------------------------------------------------------

    def _validate_pdf(self, pdf_path: Path) -> None:
        """Valida que el archivo exista y sea un PDF."""
        if not pdf_path.exists():
            raise FileNotFoundError(
                f"No se encontró el PDF del RETIE en: {pdf_path}\n"
                "Asegúrate de copiarlo en 'data/raw/RETIE.pdf'."
            )
        if pdf_path.suffix.lower() != ".pdf":
            raise ValueError(f"El archivo '{pdf_path.name}' no es un PDF.")

    def _load_pages(self, pdf_path: Path) -> List[Document]:
        """
        Carga las páginas del PDF usando PyPDFLoader de LangChain.

        Se usa langchain_community primero (nueva ubicación recomendada);
        si no está disponible, cae al paquete base de langchain (v0.1.x).
        """
        try:
            from langchain_community.document_loaders import PyPDFLoader
        except ImportError:
            # Fallback para langchain==0.1.x sin langchain-community instalado
            from langchain.document_loaders import PyPDFLoader

        try:
            loader = PyPDFLoader(str(pdf_path))
            return loader.load()
        except Exception as exc:
            raise RuntimeError(f"Error al leer el PDF '{pdf_path.name}': {exc}") from exc

    @staticmethod
    def _enrich_metadata(
        pages: List[Document],
        source_name: str,
        total_pages: int,
    ) -> None:
        """
        Enriquece in-place la metadata de cada página con información adicional.

        La metadata llega desde PyPDFLoader con {'source': ..., 'page': N}.
        Se añaden campos para trazabilidad en ChromaDB.
        """
        for doc in pages:
            doc.metadata["source"] = source_name
            doc.metadata["total_pages"] = total_pages
            doc.metadata["regulation"] = "RETIE - Resolución 90708 de 2013"
            # "page" ya viene en metadata desde PyPDFLoader (0-indexed)

    @staticmethod
    def _postprocess_chunks(chunks: List[Document]) -> List[Document]:
        """
        Limpia el texto de cada chunk y añade el índice global del chunk.

        Limpieza aplicada:
          - Eliminar espacios múltiples consecutivos (artefacto de OCR/PDF).
          - Eliminar líneas vacías repetidas.
          - Strip de espacios al inicio/fin.
        """
        cleaned: List[Document] = []
        for idx, chunk in enumerate(chunks):
            # Normalizar espacios
            text = chunk.page_content
            text = " ".join(text.split())  # colapsa espacios/tabs/newlines múltiples
            text = text.strip()

            if not text:  # Descartar chunks vacíos (páginas en blanco, índices)
                continue

            chunk.page_content = text
            chunk.metadata["chunk_index"] = idx
            cleaned.append(chunk)

        return cleaned

    @staticmethod
    def _log_statistics(chunks: List[Document]) -> None:
        """Registra estadísticas del resultado para observabilidad."""
        if not chunks:
            logger.warning("No se generaron chunks. Verifica el contenido del PDF.")
            return

        sizes = [len(c.page_content) for c in chunks]
        pages = {c.metadata.get("page", 0) for c in chunks}

        logger.info(
            f"Estadísticas de segmentación:\n"
            f"  Total chunks : {len(chunks)}\n"
            f"  Páginas cubiertas: {len(pages)}\n"
            f"  Chars por chunk  → min={min(sizes)} | max={max(sizes)} | "
            f"avg={sum(sizes) // len(sizes)}"
        )
