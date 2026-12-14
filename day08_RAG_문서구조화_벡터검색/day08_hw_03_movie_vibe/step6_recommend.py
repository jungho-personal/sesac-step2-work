import json
from typing import Literal

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field

from step1_genres import HERE
from step3_documents import load_genre_names
from step4_store import get_vectorstore
from step5_search import SEASON_MONTHS, search

RECOMMEND_PATH = HERE / "outputs" / "step6_recommendations.json"
NOT_FOUND = "조건에 맞는 영화를 찾지 못했습니다."

# 대화 화면에서 물을 내 질문 3개
QUESTIONS = [
    "가족이랑 같이 볼 애니메이션 추천해 줘",
    "가을에 개봉한 무서운 공포 영화 뭐 있어?",
    "여름에 나온 평점 7점 넘는 웃긴 코미디 영화 알려 줘",
]


class MovieQuery(BaseModel):
    query: str = Field(description="장르, 시기, 평점 같은 조건을 뺀 뜻 검색어. 조건만 있는 질문이면 질문 그대로")
    genres: list[str] = Field(default_factory=list, description="질문에 나온 장르 이름. 주어진 장르 이름 중에서만 고른다")
    season: Literal["봄", "여름", "가을", "겨울"] | None = Field(default=None, description="개봉 계절")
    month: int | None = Field(default=None, description="개봉 달(1~12). 달을 콕 집어 말한 경우만")
    min_rating: float | None = Field(default=None, description="최소 평점. '7점 넘는'은 7. 숫자를 말한 경우만")


class Recommendation(BaseModel):
    answer: str = Field(description="영화 목록만 근거로 쓴 한국어 추천 답. 추천하는 영화의 제목을 쓴다")
    titles: list[str] = Field(description="추천한 영화 제목")


EXTRACT_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "너는 영화 검색 조건을 뽑는 도우미다. 질문에서 장르, 개봉 계절이나 달, 최소 평점을 뽑고,\n"
     "그 조건을 뺀 나머지 뜻(분위기, 내용)을 query 로 쓴다. query 에는 계절, 달, 평점, 개봉 같은 조건 말을 넣지 않는다.\n"
     "장르는 다음 이름 중에서만 고른다: {genre_names}\n"
     "month 는 '6월'처럼 달 숫자를 직접 말했을 때만 채운다. 계절만 말했으면 season 만 채우고 month 는 비운다.\n"
     "질문에 없는 조건은 비워 둔다."),
    ("human", "{question}"),
])

ANSWER_PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "너는 2026년 개봉 영화를 추천하는 도우미다.\n"
     "- 아래 영화 목록만 근거로 한국어로 서너 문장 추천한다.\n"
     "- 추천하는 영화는 제목을 그대로 쓰고, 목록에 없는 영화나 목록에 없는 정보는 지어내지 않는다."),
    ("human", "영화 목록:\n{context}\n\n질문: {question}"),
])


def get_llm() -> ChatUpstage:
    load_dotenv()
    return ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1")


def extract_conditions(question: str, llm: ChatUpstage, genre_names: list[str]) -> MovieQuery:
    chain = EXTRACT_PROMPT | llm.with_structured_output(MovieQuery)
    return chain.invoke({"question": question, "genre_names": ", ".join(genre_names)})


def to_filter(cond: MovieQuery, genre_names: list[str]) -> dict | None:
    clauses = [{"genres": {"$contains": g}} for g in cond.genres if g in genre_names]
    if cond.season:
        clauses.append({"release_month": {"$in": SEASON_MONTHS[cond.season]}})
    if cond.month:
        clauses.append({"release_month": {"$eq": cond.month}})
    if cond.min_rating is not None:
        clauses.append({"vote_average": {"$gte": cond.min_rating}})
    if not clauses:
        return None
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def format_context(results: list[tuple[Document, float]]) -> str:
    lines = []
    for i, (d, _) in enumerate(results, 1):
        m = d.metadata
        overview = d.page_content.split("줄거리: ", 1)[-1]
        lines.append(f"[영화 {i}] {m['title']} | {m['release_date']} | {', '.join(m['genres'])} | 평점 {m['vote_average']}\n줄거리: {overview}")
    return "\n\n".join(lines)


def recommend(question: str, vectorstore: Chroma | None = None, llm: ChatUpstage | None = None) -> dict:
    llm = llm or get_llm()
    genre_names = list(load_genre_names().values())
    cond = extract_conditions(question, llm, genre_names)
    filter_ = to_filter(cond, genre_names)
    results = search(cond.query, filter_, vectorstore=vectorstore)
    movies = [
        {**d.metadata, "overview": d.page_content.split("줄거리: ", 1)[-1], "score": round(s, 4)}
        for d, s in results
    ]
    if not results:
        answer, titles = NOT_FOUND, []
    else:
        chain = ANSWER_PROMPT | llm.with_structured_output(Recommendation)
        out = chain.invoke({"context": format_context(results), "question": question})
        found = {m["title"] for m in movies}
        answer, titles = out.answer, [t for t in out.titles if t in found]
    return {
        "question": question,
        "conditions": cond.model_dump(),
        "query": cond.query,
        "filter": filter_,
        "movies": movies,
        "answer": answer,
        "titles": titles,
    }


def matches(movie: dict, cond: dict) -> bool:
    ok = all(g in movie["genres"] for g in cond["genres"])
    if cond["season"]:
        ok = ok and movie["release_month"] in SEASON_MONTHS[cond["season"]]
    if cond["month"]:
        ok = ok and movie["release_month"] == cond["month"]
    if cond["min_rating"] is not None:
        ok = ok and movie["vote_average"] >= cond["min_rating"]
    return ok


def main() -> None:
    vectorstore, llm = get_vectorstore(), get_llm()
    records = [recommend(q, vectorstore=vectorstore, llm=llm) for q in QUESTIONS]
    RECOMMEND_PATH.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    print("질문 1번 반환값:")
    print(json.dumps(records[0], ensure_ascii=False, indent=1))
    for i, r in enumerate(records, 1):
        print(f"\n[질문 {i}] {r['question']}")
        print(f"  검색어: {r['query']}")
        print(f"  필터: {json.dumps(r['filter'], ensure_ascii=False)}")
        for m in r["movies"]:
            print(f"    {m['title']} | {m['release_date']} | {', '.join(m['genres'])} | 평점 {m['vote_average']} | 유사도 {m['score']:.3f}")
        print(f"  추천 답: {r['answer']}")
        print(f"  추천 제목: {r['titles']}")
        print(f"  찾은 영화가 모두 필터 조건에 맞는가: {all(matches(m, r['conditions']) for m in r['movies'])}")
    print(f"\n저장: {RECOMMEND_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
