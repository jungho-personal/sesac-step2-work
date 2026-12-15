"""1단계: 영화 하나를 Document 하나로 만듭니다.

이 폴더에서 실행합니다: uv run python step1_documents.py
"""

import json
import re
import sys
from pathlib import Path

from langchain_core.documents import Document

HERE = Path(__file__).resolve().parent  # 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다
MOVIES_PATH = HERE / "data" / "movies_2026.jsonl"
DOCUMENTS_PATH = HERE / "outputs" / "step1_documents.jsonl"


def load_movies():
    """영화 데이터를 읽어 영화 dict 목록을 돌려줍니다."""
    with MOVIES_PATH.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def to_document(movie):
    """영화 하나를 Document 하나로 바꿉니다. 답의 근거가 될 사실은 모두 page_content 에 적습니다."""
    page_content = "\n".join([
        f"제목: {movie['title']}",
        f"원제: {movie['original_title']}",
        f"개봉일: {movie['release_date']}",
        f"장르: {', '.join(movie['genres'])}",
        f"상영 시간: {movie['runtime']}분",
        f"평점: {movie['vote_average']:.1f}",
        f"감독: {', '.join(movie['directors'])}",
        f"출연: {', '.join(movie['cast'])}",
        f"줄거리: {movie['overview']}",
    ])
    metadata = {
        "id": movie["id"],
        "title": movie["title"],
        "release_date": movie["release_date"],
        "release_month": int(movie["release_date"][5:7]),  # "2026-12-15" 에서 12
        "genres": movie["genres"],
        "directors": movie["directors"],  # 이름은 저장된 표기 그대로 둡니다
        "cast": movie["cast"],
        "original_language": movie["original_language"],
        "vote_average": movie["vote_average"],
        "poster_path": movie["poster_path"],
    }
    return Document(page_content=page_content, metadata=metadata)


def build_documents():
    """영화 전체를 Document 목록으로 만듭니다."""
    return [to_document(movie) for movie in load_movies()]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    movies = load_movies()
    documents = build_documents()

    with DOCUMENTS_PATH.open("w", encoding="utf-8") as file:
        for doc in documents:
            file.write(json.dumps({"page_content": doc.page_content, "metadata": doc.metadata}, ensure_ascii=False) + "\n")

    # 한글이 하나도 없는 감독 이름이 있는 첫 영화를 골라 그대로 보입니다
    example = next(doc for doc in documents
                   if any(not re.search("[가-힣]", name) for name in doc.metadata["directors"]))
    print("[한글 표기가 없는 이름이 있는 Document 하나]")
    print(example.page_content)
    print("metadata:", json.dumps(example.metadata, ensure_ascii=False, indent=2))

    lengths = [len(doc.page_content) for doc in documents]
    print(f"\n영화 수 {len(movies)}, Document 수 {len(documents)}, 같은가: {len(movies) == len(documents)}")
    print(f"page_content 길이: {min(lengths)}~{max(lengths)}자")
    print(f"저장: {DOCUMENTS_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
