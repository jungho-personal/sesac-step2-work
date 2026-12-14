import json

from langchain_chroma import Chroma
from langchain_core.documents import Document

from step1_parse import HERE
from step4_store import get_vectorstore

TOP_K = 3
SEARCH_PATH = HERE / "outputs" / "step5_search.jsonl"

# README 01절 평가 문항의 질문과, 문항마다 내가 고른 절 이름
EVAL_QUESTIONS = [
    ("국민취업지원제도 Ⅰ유형에서 부양가족이 없는 참여자가 받는 구직촉진수당은 한 달에 얼마입니까?", "고용지원"),
    ("국민내일배움카드로 훈련을 받을 때 근로장려금 수급자는 훈련비를 최대 몇 퍼센트까지 지원받습니까?", "고용지원"),
    ("창업기숙사 서울센터의 정원은 몇 명입니까?", "고용지원"),
    ("해외일경험지원사업(WELL)으로 호주에 가면 국가별 지원금은 얼마입니까?", "고용지원"),
    ("청년월세 지원으로 받을 수 있는 임대료 지원 한도는 모두 얼마입니까?", "주거대출"),
]


def search(
    question: str, section: str | None = None, k: int = TOP_K, vectorstore: Chroma | None = None
) -> list[tuple[Document, float]]:
    vectorstore = vectorstore or get_vectorstore()
    filter_ = {"section": section} if section else None
    return vectorstore.similarity_search_with_relevance_scores(question, k=k, filter=filter_)


def to_hits(results: list[tuple[Document, float]]) -> list[dict]:
    return [{"page": d.metadata["page"], "section": d.metadata["section"], "score": round(s, 4)} for d, s in results]


def main() -> None:
    vectorstore = get_vectorstore()
    records = []
    for no, (question, section) in enumerate(EVAL_QUESTIONS, 1):
        for filter_section in (None, section):
            hits = to_hits(search(question, filter_section, vectorstore=vectorstore))
            records.append({"no": no, "question": question, "filter_section": filter_section, "hits": hits})

    with SEARCH_PATH.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    for r in records:
        label = f"필터 {r['filter_section']}" if r["filter_section"] else "필터 없음"
        hits = ", ".join(f"{h['page']}쪽 {h['section']} {h['score']:.3f}" for h in r["hits"])
        print(f"{r['no']}번 {label:8} | {hits}")

    no_filter, with_filter = records[0], records[1]
    print(f"\n1번 문항: {no_filter['question']}")
    print(f"{'순위':<4}{'필터 없음':<22}필터 {with_filter['filter_section']}")
    for i, (a, b) in enumerate(zip(no_filter["hits"], with_filter["hits"]), 1):
        print(f"{i:<4}{a['page']}쪽 {a['score']:.3f} ({a['section']})    {b['page']}쪽 {b['score']:.3f} ({b['section']})")
    all_match = all(h["section"] == r["filter_section"] for r in records if r["filter_section"] for h in r["hits"])
    print(f"필터 결과가 모두 고른 절인가: {all_match}")
    print(f"저장: {SEARCH_PATH.relative_to(HERE)} ({len(records)}줄)")


if __name__ == "__main__":
    main()
