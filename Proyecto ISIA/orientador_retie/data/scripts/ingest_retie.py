"""
============================================================================
ORIENTADOR RETIE - Script de Ingestión del Reglamento
============================================================================
Descripción: Punto de entrada CLI para procesar el PDF del RETIE y producir
             los chunks listos para ser vectorizados en ChromaDB.

             Este script es el PRIMER PASO del pipeline RAG:

               [RETIE.pdf] → [ingest_retie.py] → [chunks] → [embed.py] → [ChromaDB]

Uso:
    # Desde la raíz del proyecto:
    python data/scripts/ingest_retie.py

    # Con parámetros personalizados:
    python data/scripts/ingest_retie.py --chunk-size 800 --chunk-overlap 150

    # Solo mostrar estadísticas sin guardar:
    python data/scripts/ingest_retie.py --dry-run

Autor: Data Engineering Team
Fecha: Abril 2026
============================================================================
"""

import argparse
import json
import logging
import sys
from pathlib import Path

# ── Ajustar path para importar desde backend/ ─────────────────────────────────
# Este script se ejecuta desde la raíz del proyecto, por lo que necesitamos
# añadir 'backend/' al sys.path para poder importar el módulo rag.
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
DATA_RAW_DIR = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

sys.path.insert(0, str(BACKEND_DIR))

from rag.document_processor import RetieDocumentProcessor  # noqa: E402

# ── Configuración de logging ──────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("ingest_retie")


# =============================================================================
# Lógica principal
# =============================================================================

def parse_args() -> argparse.Namespace:
    """Define y parsea los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Procesa el PDF del RETIE y genera chunks para vectorización.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ejemplos:
  python data/scripts/ingest_retie.py
  python data/scripts/ingest_retie.py --chunk-size 800 --chunk-overlap 150
  python data/scripts/ingest_retie.py --dry-run
        """,
    )
    parser.add_argument(
        "--pdf-path",
        type=Path,
        default=DATA_RAW_DIR / "RETIE.pdf",
        help="Ruta al PDF del RETIE (default: data/raw/RETIE.pdf)",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=1000,
        help="Tamaño máximo de cada chunk en caracteres (default: 1000)",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=200,
        help="Solapamiento entre chunks consecutivos (default: 200)",
    )
    parser.add_argument(
        "--output-path",
        type=Path,
        default=DATA_PROCESSED_DIR / "retie_chunks.json",
        help="Archivo JSON donde se guardarán los chunks procesados",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Procesa y muestra estadísticas, pero NO guarda el resultado",
    )
    return parser.parse_args()


def save_chunks_to_json(chunks: list, output_path: Path) -> None:
    """
    Serializa los chunks a un archivo JSON intermedio.

    Este archivo puede ser usado por el siguiente paso del pipeline
    (vectorización) sin necesidad de re-procesar el PDF.

    Args:
        chunks: Lista de Document objetos ya procesados.
        output_path: Ruta de destino del archivo JSON.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    serialized = [
        {
            "chunk_index": chunk.metadata.get("chunk_index", i),
            "page_content": chunk.page_content,
            "metadata": chunk.metadata,
        }
        for i, chunk in enumerate(chunks)
    ]

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(serialized, f, ensure_ascii=False, indent=2)

    logger.info(f"Chunks guardados en: {output_path}")
    logger.info(f"Tamaño del archivo: {output_path.stat().st_size / 1024:.1f} KB")


def print_sample_chunks(chunks: list, n: int = 3) -> None:
    """Imprime una muestra de chunks para verificación visual."""
    print("\n" + "=" * 70)
    print(f"MUESTRA DE CHUNKS (primeros {n})")
    print("=" * 70)

    for i, chunk in enumerate(chunks[:n]):
        print(f"\n--- Chunk #{chunk.metadata.get('chunk_index', i)} ---")
        print(f"Página RETIE : {chunk.metadata.get('page', '?') + 1}")
        print(f"Longitud     : {len(chunk.page_content)} caracteres")
        print(f"Regulación   : {chunk.metadata.get('regulation', '')}")
        print(f"\nContenido:\n{chunk.page_content[:300]}...")
        print("-" * 70)


def main() -> int:
    """
    Función principal del script de ingestión.

    Returns:
        int: Código de salida (0 = éxito, 1 = error).
    """
    args = parse_args()

    logger.info("=" * 60)
    logger.info("ORIENTADOR RETIE - Pipeline de Ingestión")
    logger.info("=" * 60)
    logger.info(f"PDF origen   : {args.pdf_path}")
    logger.info(f"Chunk size   : {args.chunk_size}")
    logger.info(f"Chunk overlap: {args.chunk_overlap}")
    logger.info(f"Dry run      : {args.dry_run}")

    # ── Procesamiento ─────────────────────────────────────────────────────────
    try:
        processor = RetieDocumentProcessor(
            chunk_size=args.chunk_size,
            chunk_overlap=args.chunk_overlap,
        )
        chunks = processor.load_and_split(args.pdf_path)

    except FileNotFoundError as e:
        logger.error(f"Archivo no encontrado: {e}")
        return 1
    except RuntimeError as e:
        logger.error(f"Error al procesar el PDF: {e}")
        return 1
    except Exception as e:
        logger.error(f"Error inesperado: {e}", exc_info=True)
        return 1

    # ── Muestra de resultado ──────────────────────────────────────────────────
    print_sample_chunks(chunks, n=3)

    # ── Guardar (a menos que sea dry-run) ─────────────────────────────────────
    if not args.dry_run:
        save_chunks_to_json(chunks, args.output_path)
        logger.info("Ingestión completada exitosamente.")
        logger.info(
            "Siguiente paso: ejecutar el script de vectorización "
            "para cargar los chunks en ChromaDB."
        )
    else:
        logger.info("Modo dry-run: no se guardaron archivos.")

    return 0


if __name__ == "__main__":
    sys.exit(main())
