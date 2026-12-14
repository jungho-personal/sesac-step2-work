import json

from langchain_chroma import Chroma
from langchain_core.documents import Document

from step1_genres import HERE
from step4_store import get_vectorstore

TOP_K = 5
MISSIONS_PATH = HERE / "outputs" / "step5_missions.json"
SEASON_MONTHS = {"봄": [3, 4, 5], "여름": [6, 7, 8], "가을": [9, 10, 11], "겨울": [12, 1, 2]}

SPRING_HIGH_RATED = {"$and": [{"release_month": {"$in": SEASON_MONTHS["봄"]}}, {"vote_average": {"$gte": 7.0}}]}
MISSIONS = [
    {"name": "A 뜻만", "query": "우주를 배경으로 한 영화", "filter": None},
    {"name": "B 조건 하나", "query": "가족이 함께 볼 영화", "filter": {"genres": {"$contains": "가족"}}},
    {"name": "C 조건 여러 개($and)", "query": "봄에 개봉한 평점 7점 이상 영화", "filter": SPRING_HIGH_RATED},
    {"name": "C 조건 여러 개($or)", "query": "SF나 애니메이션 영화",
     "filter": {"$or": [{"genres": {"$contains": "SF"}}, {"genres": {"$contains": "애니메이션"}}]}},
]


def search(
    query: str, filter: dict | None = None, k: int = TOP_K, vectorstore: Chroma | None = None
) -> list[tuple[Document, float]]:
    vectorstore = vectorstore or get_vectorstore()
    return vectorstore.similarity_search_with_relevance_scores(query, k=k, filter=filter)


def to_rows(results: list[tuple[Document, float]]) -> list[dict]:
    return [
        {
            "title": d.metadata["title"],
            "release_date": d.metadata["release_date"],
            "genres": d.metadata["genres"],
            "vote_average": d.metadata["vote_average"],
            "score": round(s, 4),
        }
        for d, s in results
    ]


def show(rows: list[dict]) -> str:
    return "\n".join(
        f"    {r['title']} | {r['release_date']} | {', '.join(r['genres'])} | 평점 {r['vote_average']} | 유사도 {r['score']:.3f}"
        for r in rows
    )


def main() -> None:
    vectorstore = get_vectorstore()
    records = []
    for m in MISSIONS:
        rows = to_rows(search(m["query"], m["filter"], vectorstore=vectorstore))
        records.append({**m, "results": rows})
        print(f"[{m['name']}] {m['query']} | 필터 {json.dumps(m['filter'], ensure_ascii=False)} | {len(rows)}편")
        print(show(rows))
    MISSIONS_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    query = MISSIONS[2]["query"]
    no_filter = search(query, vectorstore=vectorstore)
    with_filter = search(query, SPRING_HIGH_RATED, vectorstore=vectorstore)
    print(f"\n비교: {query}")
    print("  필터 없음:")
    print(show(to_rows(no_filter)))
    print("  필터 있음(봄 3~5월 AND 평점 7 이상):")
    print(show(to_rows(with_filter)))
    ok = all(d.metadata["release_month"] in SEASON_MONTHS["봄"] and d.metadata["vote_average"] >= 7.0 for d, _ in with_filter)
    print(f"필터 결과가 모두 조건에 맞는가: {ok}")
    print(f"저장: {MISSIONS_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
