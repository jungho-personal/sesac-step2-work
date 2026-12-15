"""9단계: 고른 검색 설정의 답을 판사 모델로 재서 5단계 베이스라인과 견줍니다(최종 비교).

step9_compare.py 를 먼저 실행해 답을 저장한 뒤, 이 폴더에서 실행합니다: uv run python step9_final.py
"""

import json
import sys

from step5_evaluate import OUTPUTS, evaluate_answers, judge_metrics, print_summary, save_json, summarize

from step9_answer import CHOSEN


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    baseline = json.loads((OUTPUTS / "step5_baseline_judge.json").read_text(encoding="utf-8"))["summary"]
    records = json.loads((OUTPUTS / "step9_answers.json").read_text(encoding="utf-8"))["records"][CHOSEN]
    rows = evaluate_answers(records, judge_metrics)
    summary = summarize(rows)
    save_json("step9_final_judge.json", {"setting": CHOSEN, "summary": summary, "rows": rows})

    print_summary("판사 모델 최종 비교: 전체 평균", {"베이스라인": baseline["전체"], CHOSEN: summary["전체"],
                                            "실패한 판정 수": summary["실패한 판정 수"]})
    by_kind = {f"{kind} {name}": means[kind] for kind in baseline if kind not in ("전체", "실패한 판정 수")
               for name, means in (("베이스라인", baseline), (CHOSEN, summary))}
    print_summary("질문 유형별 평균", {**by_kind, "실패한 판정 수": summary["실패한 판정 수"]})


if __name__ == "__main__":
    main()
