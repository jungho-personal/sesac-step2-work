from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_upstage import UpstageEmbeddings

from step1_genres import HERE
from step3_documents import load_documents

CHROMA_DIR = HERE / "chroma_db"
COLLECTION_NAME = "movies_2026"


def get_embeddings() -> UpstageEmbeddings:
    load_dotenv()
    return UpstageEmbeddings(model="solar-embedding-2")


def get_vectorstore() -> Chroma:
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embeddings(),
        persist_directory=str(CHROMA_DIR),
        collection_configuration={"hnsw": {"space": "cosine"}},
    )


def movie_id(doc: Document) -> str:
    return str(doc.metadata["id"])


def store_documents(vectorstore: Chroma, docs: list[Document]) -> None:
    vectorstore.add_documents(docs, ids=[movie_id(d) for d in docs])


def main() -> None:
    docs = load_documents()
    vectorstore = get_vectorstore()
    store_documents(vectorstore, docs)

    collection = vectorstore._collection
    print(f"만든 Document {len(docs)}개 / DB 영화 {collection.count()}개")
    print(f"거리 기준: {collection.configuration['hnsw']['space']}")
    sample = vectorstore.get(ids=[movie_id(docs[0])], include=["metadatas"])["metadatas"][0]
    print(f"DB에서 꺼낸 '{sample['title']}' genres: {sample['genres']} ({type(sample['genres']).__name__})")
    print(f"저장 위치: {CHROMA_DIR.relative_to(HERE)}")


if __name__ == "__main__":
    main()
