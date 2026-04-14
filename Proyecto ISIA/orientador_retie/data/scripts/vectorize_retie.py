"""
============================================================================
ORIENTADOR RETIE - Script de Vectorización
============================================================================
Descripción: SEGUNDO PASO del pipeline RAG. Lee los chunks procesados por
             ingest_retie.py, genera embeddings con OpenAI text-embedding-3-small
             y los indexa en ChromaDB.

Pipeline completo:
  [RETIE.pdf]
       ↓  ingest_retie.py
  [retie_chunks.json]
       ↓  vectorize_retie.py   ← este script
  [ChromaDB / retie_normativa]
       ↓  (consultas en tiempo real)
  [Backend FastAPI / RAG]

Uso:
  # Con ChromaDB local (desarrollo):
  python data/scripts/vectorize_retie.py --mode local

  # Con ChromaDB en Docker:
  python data/scripts/vectorize_retie.py --mode http --chroma-host localhost --chroma-port 8001

  # Verificar estado sin indexar:
  python data/scripts/vectorize_retie.py --mode local --info-only

Autor: Database Engineering Team
Fecha: Abril 2026
============================================================================
"""

import argparse
import json
import logging
import os
import sys
from pathlib import Path

# ── Ajustar path para importar desde backend/ ─────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
DATA_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DATA_VECTOR_DIR = PROJECT_ROOT / "data" / "vector_db"

sys.path.insert(0, str(BACKEND_DIR))

from rag.vector_store import RetieVectorStore  # noqa: E402
from langchain.schema import Document           # noqa: E402

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("vectorize_retie")


# =============================================================================
# Helpers
# =============================================================================

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Vectoriza los chunks del RETIE e indexa en ChromaDB.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--chunks-path",
        type=Path,
        default=DATA_PROCESSED_DIR / "retie_chunks.json",
        help="Ruta al JSON de chunks (salida de ingest_retie.py)",
    )
    parser.add_argument(
        "--mode",
        choices=["local", "http"],
        default="local",
        help="Modo ChromaDB: 'local' (PersistentClient) o 'http' (Docker)",
    )
    parser.add_argument(
        "--persist-dir",
        type=str,
        default=str(DATA_VECTOR_DIR),
        help="Directorio para PersistentClient (solo modo local)",
    )
    parser.add_argument(
        "--chroma-host",
        default="localhost",
        help="Host del servicio ChromaDB (solo modo http)",
    )
    parser.add_argument(
        "--chroma-port",
        type=int,
        default=8001,
        help="Puerto del servicio ChromaDB (solo modo http, default: 8001)",
    )
    parser.add_argument(
        "--info-only",
        action="store_true",
        help="Solo mostrar estado de la colección, sin indexar",
    )
    return parser.parse_args()


def load_chunks_from_json(path: Path) -> list[Document]:
    """
    Carga los chunks procesados desde el archivo JSON intermedio.

    Args:
        path: Ruta al archivo JSON generado por ingest_retie.py.

    Returns:
        List[Document]: Chunks como objetos Document de LangChain.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"No se encontró el archivo de chunks: {path}\n"
            "Ejecuta primero: python data/scripts/ingest_retie.py"
        )

    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    chunks = [
        Document(
            page_content=item["page_content"],
            metadata=item["metadata"],
        )
        for item in raw
        if item.get("page_content", "").strip()
    ]

    logger.info(f"Cargados {len(chunks)} chunks desde {path.name}")
    return chunks


def get_api_key() -> str:
    """
    Obtiene la API Key de OpenAI desde las variables de entorno.

    Raises:
        SystemExit: Si la variable no está configurada.
    """
    api_key = os.environ.get("OPENAI_API_KEY", "")
    if not api_key or not api_key.startswith("sk-"):
        logger.error(
            "OPENAI_API_KEY no está configurada.\n"
            "Ejecuta: export OPENAI_API_KEY='sk-...'\n"
            "O asegúrate de tener el archivo .env cargado."
        )
        sys.exit(1)
    return api_key


# =============================================================================
# Main
# =============================================================================

def main() -> int:
    args = parse_args()
    api_key = get_api_key()

    logger.info("=" * 60)
    logger.info("ORIENTADOR RETIE - Pipeline de Vectorización")
    logger.info("=" * 60)
    logger.info(f"Modo ChromaDB  : {args.mode}")
    if args.mode == "local":
        logger.info(f"Directorio DB  : {args.persist_dir}")
    else:
        logger.info(f"ChromaDB host  : {args.chroma_host}:{args.chroma_port}")

    # ── Inicializar vector store (Singleton) ──────────────────────────────────
    try:
        store = RetieVectorStore.get_instance(
            api_key=api_key,
            mode=args.mode,
            persist_dir=args.persist_dir,
            chroma_host=args.chroma_host,
            chroma_port=args.chroma_port,
        )
    except Exception as e:
        logger.error(f"No se pudo inicializar RetieVectorStore: {e}")
        return 1

    # ── Solo info ─────────────────────────────────────────────────────────────
    info = store.collection_info()
    logger.info(
        f"Estado colección '{info['collection_name']}': "
        f"{info['total_documents']} documentos | {info['status']}"
    )

    if args.info_only:
        logger.info("Modo --info-only: no se realizó indexación.")
        return 0

    # ── Cargar chunks ─────────────────────────────────────────────────────────
    try:
        chunks = load_chunks_from_json(args.chunks_path)
    except FileNotFoundError as e:
        logger.error(str(e))
        return 1

    # ── Confirmar si ya hay datos ─────────────────────────────────────────────
    if store.is_populated():
        logger.warning(
            f"La colección ya contiene {info['total_documents']} documentos. "
            "Se realizará upsert (actualización idempotente)."
        )

    # ── Indexar ───────────────────────────────────────────────────────────────
    try:
        indexed = store.add_documents(chunks)
        logger.info(f"Vectorización completada: {indexed} fragmentos indexados.")
        logger.info(
            "El sistema RAG está listo. Los endpoints del backend "
            "ya pueden usar similarity_search() para consultar el RETIE."
        )
    except RuntimeError as e:
        logger.error(f"Error durante la indexación: {e}")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

