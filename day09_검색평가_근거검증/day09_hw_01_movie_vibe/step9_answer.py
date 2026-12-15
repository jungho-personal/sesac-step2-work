"""9단계: 고른 검색 설정으로 영화를 찾아 근거 번호를 붙여 답합니다. 설정 비교는 step9_compare.py 에서 합니다.

이 폴더에서 실행합니다: uv run python step9_answer.py
"""

import sys

from step2_store import search
from step3_answer import answer_with_docs
from step6_filter import make_filter
from step7_hybrid import hybrid_search

TOP_K = 3  # 답에 넘길 영화 수
CANDIDATES = 10  # 리랭킹할 후보 수
SETTINGS = {  # 설정 이름: (검색 함수, 리랭킹 여부)
    "기법 없음": (search, False),
    "하이브리드만": (hybrid_search, False),
    "리랭킹만": (search, True),
    "둘 다": (hybrid_search, True),
}
CHOSEN = "하이브리드만"  # 네 설정의 점수가 비슷해 근거 영화 순위와 속도로 골랐습니다


def search_by_setting(setting, question, movie_filter):
    """6단계 필터로 거른 영화 안에서 설정대로 찾아 상위 3편의 Document 를 돌려줍니다."""
    search_fn, use_reranker = SETTINGS[setting]
    found = search_fn(question, k=CANDIDATES if use_reranker else TOP_K, filter=movie_filter)
    docs = [doc for doc, _ in found]
    if use_reranker:
        from step8_rerank import rerank  # 무거운 리랭커는 쓰는 설정에서만 불러옵니다
        docs = [doc for doc, _ in rerank(question, docs, k=TOP_K)]
    return docs


def answer(question):
    """답 함수. 질문에서 필터를 만들고 고른 설정으로 찾은 영화만 근거로 답합니다. 10단계 화면이 부릅니다."""
    movie_filter = make_filter(question)[1]
    return answer_with_docs(question, search_by_setting(CHOSEN, question, movie_filter))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    for question in ("제이크 시맨스키 감독이 만든 영화 알려 줘", "여름에 개봉하는 공포 영화 알려 줘", "타이타닉의 감독이 누구야?"):
        result = answer(question)
        print(f"\n질문: {question}\n답: {result['answer']}")
        print("근거:", [result["docs"][number - 1].metadata["title"] for number in result["sources"]] or "없음")


if __name__ == "__main__":
    main()
