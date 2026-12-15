"""9단계: 검색 설정 4개로 골든셋에 답하게 하고 RAGAS 6지표를 Jev 로 재서 5단계 베이스라인과 견줍니다.

이 폴더에서 실행합니다: uv run python step9_compare.py
outputs/step9_answers.json 이 있으면 답은 다시 만들지 않고 점수만 잽니다. 답부터 다시 하려면 그 파일을 지웁니다.
"""

import json
import sys
import time

from step5_evaluate import (METRIC_NAMES, OUTPUTS, answer_golden, evaluate_answers, jev_metrics, print_summary,
                            save_json, summarize)

from step3_answer import REFUSAL, answer_with_docs
from step4_golden import OUTSIDE, load_golden
from step6_filter import make_filter
from step9_answer import SETTINGS, search_by_setting

BASELINE = "베이스라인"
ANSWERS_PATH = OUTPUTS / "step9_answers.json"
BIG_GAP = 0.25  # 문항 점수는 같은 설정에서도 0.23 까지 움직여, 이보다 크게 벌어진 문항만 봅니다


def collect_answers():
    """네 설정으로 찾아 답하게 합니다. 필터는 질문마다 한 번만 만들고, 찾은 영화와 순서가 같으면 같은 답을 씁니다."""
    results = {setting: {} for setting in SETTINGS}
    seconds = {setting: [] for setting in SETTINGS}
    answers = {}
    search_by_setting("둘 다", "영화", None)  # 모델을 불러오는 시간이 첫 질문에 섞이지 않게 먼저 한 번 찾습니다
    for item in load_golden():
        question = item["input"]
        movie_filter = make_filter(question)[1]
        for setting in SETTINGS:
            start = time.perf_counter()
            docs = search_by_setting(setting, question, movie_filter)
            seconds[setting].append(time.perf_counter() - start)
            key = (question, tuple(doc.metadata["id"] for doc in docs))
            if key not in answers:
                answers[key] = answer_with_docs(question, docs)
            results[setting][question] = answers[key]
    print(f"설정별 답 {len(SETTINGS) * len(results['둘 다'])}개 가운데 새로 만든 답 {len(answers)}개")
    return {"search_seconds": {setting: round(sum(values) / len(values), 2) for setting, values in seconds.items()},
            "records": {setting: answer_golden(by_question.get) for setting, by_question in results.items()}}


def score_with_jev(records):
    """Jev 로 6지표를 잽니다. 호출이 몰려 실패한 판정이 남으면 1분 쉬고 다시 잽니다(세 번까지)."""
    for _ in range(3):
        rows = evaluate_answers(records, jev_metrics)
        summary = summarize(rows)
        if summary["실패한 판정 수"] == 0:
            break
        time.sleep(60)
    return {"summary": summary, "rows": rows}


def print_by_kind(scores):
    """유형마다 설정별 평균을 출력합니다."""
    for kind in [key for key in scores[BASELINE]["summary"] if key not in ("전체", "실패한 판정 수")]:
        print(f"\n[{kind}] " + " | ".join(METRIC_NAMES))
        for name, score in scores.items():
            means = score["summary"][kind]
            print(f"  {name}: " + " | ".join("-" if means[m] is None else f"{means[m]:.2f}" for m in METRIC_NAMES))


def print_big_gaps(scores, records):
    """네 설정 사이에 점수가 크게 벌어진 문항의 점수, 찾은 영화, 답을 출력합니다."""
    values = {setting: {(row["id"], row["metric"]): row["score"] for row in scores[setting]["rows"]}
              for setting in SETTINGS}
    gaps = {}
    for number, metric in values["기법 없음"]:
        picked = [values[setting][number, metric] for setting in SETTINGS]
        if None not in picked and max(picked) - min(picked) > BIG_GAP:
            gaps.setdefault(number, {})[metric] = [round(score, 2) for score in picked]
    print(f"\n## 설정에 따라 점수가 {BIG_GAP} 넘게 벌어진 문항: {len(gaps)}개 (점수 순서: {', '.join(SETTINGS)})")
    for number, metrics in gaps.items():
        print(f"\n{number}번 {metrics}")
        for setting in SETTINGS:
            record = next(record for record in records[setting] if record["id"] == number)
            if setting == "기법 없음":
                print(f"  질문: {record['input']} | 근거 영화: {', '.join(record['golden_titles'])}")
            print(f"  {setting}: {' / '.join(record['found_titles'])}\n    답: {record['answer']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    if ANSWERS_PATH.exists():
        print(f"저장된 답을 씁니다: outputs/{ANSWERS_PATH.name}")
    else:
        save_json(ANSWERS_PATH.name, collect_answers())
    saved = json.loads(ANSWERS_PATH.read_text(encoding="utf-8"))
    records = saved["records"]

    scores = {BASELINE: json.loads((OUTPUTS / "step5_baseline_jev.json").read_text(encoding="utf-8"))}
    for setting in SETTINGS:
        scores[setting] = score_with_jev(records[setting])
        time.sleep(30)  # Jev 호출이 한꺼번에 몰리지 않게 쉽니다
    save_json("step9_jev.json", {setting: scores[setting] for setting in SETTINGS})

    print_summary("Jev 전체 평균", {**{name: score["summary"]["전체"] for name, score in scores.items()},
                                 "실패한 판정 수": sum(score["summary"]["실패한 판정 수"] for score in scores.values())})
    print_by_kind(scores)
    print_big_gaps(scores, records)

    print("\n## 문서 밖 문항에 확인 불가 문장으로 답한 수, 평균 검색 시간")
    for setting in SETTINGS:
        outside = [record for record in records[setting] if record["kind"] == OUTSIDE]
        refused = sum(record["answer"] == REFUSAL for record in outside)
        print(f"  {setting}: {refused}/{len(outside)}, {saved['search_seconds'][setting]}초")


if __name__ == "__main__":
    main()
