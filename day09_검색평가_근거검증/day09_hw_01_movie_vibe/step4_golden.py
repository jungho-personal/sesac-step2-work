"""4단계(2): 검수 결과를 후보에 반영하고 문서 밖 질문을 더해 골든셋을 저장합니다.

이 폴더에서 실행합니다: uv run python step4_golden.py
"""

import json
import sys
from collections import Counter

from step1_documents import HERE
from step2_store import TABLE, query_value
from step3_answer import REFUSAL
from step4_candidates import CANDIDATES_PATH

REVIEW_PATH = HERE / "outputs" / "step4_review.json"  # 내가 정한 검수 결과. 여기 없는 번호는 그대로 남긴 문항입니다
GOLDEN_PATH = HERE / "outputs" / "step4_golden.json"
OUTSIDE = "문서 밖"


def build_golden():
    """버린 후보를 빼고, 고친 질문과 정답으로 바꾸고, 문서 밖 질문을 더합니다."""
    candidates = json.loads(CANDIDATES_PATH.read_text(encoding="utf-8"))
    review = json.loads(REVIEW_PATH.read_text(encoding="utf-8"))
    golden = []
    for item in candidates:
        number = str(item["id"])
        if number not in review["버림"]:
            golden.append({**item, **review["고침"].get(number, {}), "candidate_id": item["id"]})
    for question in review[OUTSIDE]:
        golden.append({"kind": OUTSIDE, "target": "", "input": question, "expected_output": REFUSAL,
                       "titles": [], "movie_ids": [], "context": [], "candidate_id": None})
    return [{**item, "id": number} for number, item in enumerate(golden, 1)]


def load_golden():
    """저장한 골든셋을 읽습니다. 5단계부터 이 함수를 씁니다."""
    return json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    golden = build_golden()
    GOLDEN_PATH.write_text(json.dumps(golden, ensure_ascii=False, indent=2), encoding="utf-8")

    for item in golden:
        print(f"[{item['id']}] {item['kind']} | {item['input']}\n     정답: {item['expected_output']}")
    movie_ids = sorted({movie_id for item in golden for movie_id in item["movie_ids"]})
    stored = query_value(f"SELECT count(*) FROM {TABLE} WHERE (langchain_metadata->>'id')::int = ANY($1::int[])", movie_ids)
    print(f"\n문항 수: {len(golden)}")
    print(f"유형별 문항 수: {dict(Counter(item['kind'] for item in golden))}")
    print(f"근거 영화 수: {len(movie_ids)}, 벡터 DB 에 있는 근거 영화 수: {stored}, 모두 있는가: {stored == len(movie_ids)}")
    print(f"저장: {GOLDEN_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
