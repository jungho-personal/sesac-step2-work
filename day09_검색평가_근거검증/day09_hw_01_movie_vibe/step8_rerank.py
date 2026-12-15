"""8단계: 리랭커로 질문과 후보 영화를 한 편씩 짝지어 점수를 매기고 상위 k편을 고릅니다(리랭킹).

이 폴더에서 실행합니다: uv run python step8_rerank.py
"""

import json
import sys
from functools import lru_cache

from sentence_transformers import CrossEncoder

from step1_documents import HERE
from step2_store import search
from step4_golden import load_golden

RERANK_MODEL = "dragonkue/bge-reranker-v2-m3-ko"
CANDIDATES = 10  # 리랭킹할 후보 편수
RESULT_PATH = HERE / "outputs" / "step8_rerank.json"


@lru_cache(maxsize=1)  # 모델은 처음 부를 때 한 번만 불러옵니다
def get_reranker():
    """리랭커 모델을 불러옵니다. 질문과 영화 글을 합쳐 512토큰까지 읽습니다."""
    return CrossEncoder(RERANK_MODEL, max_length=512)


def rerank(question, docs, k=3):
    """후보 Document 를 질문과의 관련도로 다시 정렬해 상위 k편을 (Document, 점수) 로 돌려줍니다. 점수는 0~1 입니다."""
    if not docs:
        return []
    scores = get_reranker().predict([(question, doc.page_content) for doc in docs])
    ranked = sorted(zip(docs, scores), key=lambda pair: pair[1], reverse=True)
    return [(doc, float(score)) for doc, score in ranked[:k]]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    saved = []
    for golden in load_golden():
        if golden["id"] not in (20, 24, 35):
            continue
        question = golden["input"]
        candidates = [doc for doc, _ in search(question, k=CANDIDATES)]
        before = [doc.metadata["title"] for doc in candidates]
        after = [(doc.metadata["title"], round(score, 4)) for doc, score in rerank(question, candidates)]

        print(f"\n질문 {golden['id']}: {question}\n  근거 영화: {', '.join(golden['titles'])}\n  리랭킹 전 후보 {len(before)}편")
        for rank, title in enumerate(before, 1):
            print(f"    {rank}위 {title}{' ← 근거 영화' if title in golden['titles'] else ''}")
        print("  리랭킹 뒤 상위 3편")
        for rank, (title, score) in enumerate(after, 1):
            print(f"    {rank}위 {score:.4f} {title}{' ← 근거 영화' if title in golden['titles'] else ''}")
        saved.append({"id": golden["id"], "question": question, "titles": golden["titles"], "before": before,
                      "after": [{"title": title, "score": score} for title, score in after]})

    RESULT_PATH.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {RESULT_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
