"""2단계: 영화 Document 를 Supabase 에 적재하고 의미 검색합니다.

이 폴더에서 실행합니다: uv run python step2_store.py
"""

import asyncio
import json
import os
import sys
import uuid
from functools import lru_cache

import asyncpg
from dotenv import dotenv_values
from langchain_core.documents import Document
from langchain_postgres import Column, PGEngine, PGVectorStore
from langchain_upstage import UpstageEmbeddings

from step1_documents import HERE, build_documents

TABLE = "movies_2026"  # 이 과제 전용 테이블. 수업 테이블 chunks, drug_docs 는 건드리지 않습니다
VECTOR_SIZE = 1024  # solar-embedding-2 벡터 길이
COLUMNS = {  # 6단계 필터를 걸 열. 나머지 metadata 는 JSON 열 하나에 들어갑니다
    "release_month": "INTEGER",
    "original_language": "TEXT",
    "vote_average": "DOUBLE PRECISION",
    "genres_key": "TEXT",
    "directors_key": "TEXT",
    "cast_key": "TEXT",
}
RESULT_PATH = HERE / "outputs" / "step2_search.json"


def load_env():
    """저장소 맨 위, 내작업, 9일차 폴더의 .env 를 차례로 읽습니다. 같은 키는 가까운 폴더의 값이 남습니다."""
    for folder in (HERE.parents[2], HERE.parents[1], HERE.parent):
        if (folder / ".env").exists():
            for key, value in dotenv_values(folder / ".env").items():
                if value:
                    os.environ[key] = value


def get_db_url():
    """DB 접속 주소를 postgresql:// 로 시작하는 꼴로 돌려줍니다. 비밀번호가 들어 있어 출력하지 않습니다."""
    load_env()
    url = os.environ["SUPABASE_DB_URL"].split("?")[0]  # 끝의 ?sslmode 같은 옵션은 asyncpg 가 받지 않습니다
    return "postgresql://" + url.split("://", 1)[1]


def get_embeddings():
    """임베딩 모델을 만듭니다."""
    load_env()
    return UpstageEmbeddings(model="solar-embedding-2")


def movie_uuid(doc):
    """TMDB id 로 uuid 를 만듭니다. 같은 영화는 늘 같은 uuid 라 다시 적재하면 덮어씁니다."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"tmdb:{doc.metadata['id']}"))


def to_key(values):
    """리스트를 |SF|액션| 꼴의 글로 바꿉니다. $like "%|SF|%" 로 값 하나를 정확히 찾습니다."""
    return "|" + "|".join(values) + "|"


def to_row(doc):
    """1단계 Document 에 필터용 글 3개를 더합니다. 원래 리스트는 그대로 둡니다."""
    keys = {f"{name}_key": to_key(doc.metadata[name]) for name in ("genres", "directors", "cast")}
    return Document(page_content=doc.page_content, metadata={**doc.metadata, **keys})


def query_value(sql, *values):
    """SQL 한 줄을 보내 첫 행 첫 열의 값을 돌려줍니다."""
    async def ask():
        connection = await asyncpg.connect(get_db_url())
        try:
            return await connection.fetchval(sql, *values)
        finally:
            await connection.close()
    return asyncio.run(ask())


def count_rows():
    """테이블의 영화 수를 셉니다."""
    return query_value(f"SELECT count(*) FROM {TABLE}")


@lru_cache(maxsize=1)  # 한 번 연결한 저장소를 다시 씁니다
def get_store():
    """movies_2026 테이블에 연결합니다. 테이블이 없으면 만듭니다."""
    engine = PGEngine.from_connection_string(get_db_url().replace("postgresql://", "postgresql+asyncpg://", 1))
    if query_value("SELECT to_regclass($1)::text", f"public.{TABLE}") is None:
        engine.init_vectorstore_table(table_name=TABLE, vector_size=VECTOR_SIZE,
                                      metadata_columns=[Column(name, kind) for name, kind in COLUMNS.items()])
    return PGVectorStore.create_sync(engine=engine, embedding_service=get_embeddings(),
                                     table_name=TABLE, metadata_columns=list(COLUMNS))


def store_documents():
    """영화 전체를 적재합니다. 같은 id 는 덮어씁니다."""
    documents = build_documents()
    get_store().add_documents([to_row(doc) for doc in documents], ids=[movie_uuid(doc) for doc in documents])
    return len(documents)


def search(question, k=3, filter=None):
    """질문과 가까운 영화 k편을 (Document, 유사도) 목록으로 돌려줍니다. 유사도는 1에 가까울수록 비슷합니다."""
    found = get_store().similarity_search_with_score(question, k=k, filter=filter)
    return [(doc, 1 - distance) for doc, distance in found]  # 저장소가 주는 값은 cosine 거리라 1에서 뺍니다


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for turn in (1, 2):
        count = store_documents()
        rows = count_rows()
        print(f"[적재 {turn}번째] Document {count}개, 테이블 {rows}행, 같은가: {count == rows}")

    question = "섬마을 여자아이가 저주를 풀려고 영웅과 배를 타고 떠나는 이야기"
    results = search(question)
    print(f"\n질문: {question}")
    for rank, (doc, score) in enumerate(results, 1):
        print(f"  {rank}위 유사도 {score:.3f} | {doc.metadata['title']} | {', '.join(doc.metadata['genres'])}")

    saved = {"question": question,
             "results": [{"rank": rank, "score": round(score, 4), "id": doc.metadata["id"], "title": doc.metadata["title"]}
                         for rank, (doc, score) in enumerate(results, 1)]}
    RESULT_PATH.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {RESULT_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
