from langchain_chroma import Chroma
from langchain_core.documents import Document

from step1_parse import HERE
from step2_chunk import CHUNKS_PATH, load_parsed
from step3_embed import get_embeddings

CHROMA_DIR = HERE / "chroma_db"
COLLECTION_NAME = "youth_welfare_2026"


def get_vectorstore() -> Chroma:
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=str(CHROMA_DIR),
        collection_configuration={"hnsw": {"space": "cosine"}},
    )


def chunk_id(doc: Document) -> str:
    return f"page-{doc.metadata['page']}"


def store_chunks(vectorstore: Chroma, chunks: list[Document]) -> None:
    vectorstore.add_documents(chunks, ids=[chunk_id(c) for c in chunks])


def main() -> None:
    chunks = load_parsed(CHUNKS_PATH)
    vectorstore = get_vectorstore()
    store_chunks(vectorstore, chunks)

    collection = vectorstore._collection
    print(f"만든 청크 {len(chunks)}개 / DB 청크 {collection.count()}개")
    print(f"거리 기준: {collection.configuration['hnsw']['space']}")
    print(f"저장 위치: {CHROMA_DIR.relative_to(HERE)}")


if __name__ == "__main__":
    main()
