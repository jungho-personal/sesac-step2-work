import json
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document

from step1_genres import GENRES_PATH, HERE
from step2_collect import MOVIES_PATH

DOCUMENTS_PATH = HERE / "outputs" / "step3_documents.jsonl"


def load_genre_names() -> dict[int, str]:
    data = json.loads(GENRES_PATH.read_text(encoding="utf-8"))
    return {g["id"]: g["name"] for g in data["genres"]}


def to_document(movie: dict, genre_names: dict[int, str]) -> Document:
    genres = [genre_names[i] for i in movie["genre_ids"]]
    page_content = f"제목: {movie['title']}\n장르: {', '.join(genres)}\n줄거리: {movie['overview']}"
    metadata = {
        "id": movie["id"],
        "title": movie["title"],
        "release_date": movie["release_date"],
        "release_month": int(movie["release_date"][5:7]),
        "genres": genres,
        "vote_average": float(movie["vote_average"]),
        "vote_count": movie["vote_count"],
    }
    return Document(page_content=page_content, metadata=metadata)


def build_documents() -> list[Document]:
    movies = json.loads(MOVIES_PATH.read_text(encoding="utf-8"))
    genre_names = load_genre_names()
    return [to_document(m, genre_names) for m in movies]


def save_jsonl(docs: list[Document], path: Path) -> None:
    with path.open("w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps({"page_content": d.page_content, "metadata": d.metadata}, ensure_ascii=False) + "\n")


def load_documents(path: Path = DOCUMENTS_PATH) -> list[Document]:
    with path.open(encoding="utf-8") as f:
        return [Document(**json.loads(line)) for line in f]


def type_name(value) -> str:
    if isinstance(value, list):
        return f"list[{'/'.join(sorted({type(v).__name__ for v in value}))}]"
    return type(value).__name__


def main() -> None:
    movies = json.loads(MOVIES_PATH.read_text(encoding="utf-8"))
    docs = build_documents()
    save_jsonl(docs, DOCUMENTS_PATH)

    print("첫 Document:")
    print(docs[0].page_content)
    print(docs[0].metadata)
    print(f"\nDocument {len(docs)}개 = 영화 {len(movies)}편: {len(docs) == len(movies)}")
    for key in docs[0].metadata:
        print(f"  {key}: {dict(Counter(type_name(d.metadata[key]) for d in docs))}")
    print(f"저장: {DOCUMENTS_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
