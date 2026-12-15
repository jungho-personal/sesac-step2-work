"""5단계: 골든셋에 RAG 로 답하게 하고 RAGAS 6지표를 판사 모델과 Jev 로 재서 저장합니다.

이 폴더에서 실행합니다: uv run python step5_evaluate.py
"""

import asyncio
import contextlib
import io
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

from solar_judge import MAX_CONCURRENT, SolarJudge  # DeepEval 보다 먼저 불러와 사용 통계 전송을 끕니다

from deepeval import evaluate
from deepeval.evaluate import AsyncConfig, CacheConfig, DisplayConfig, ErrorConfig
from deepeval.metrics import (AnswerRelevancyMetric, ContextualPrecisionMetric, ContextualRecallMetric,
                              ContextualRelevancyMetric, FaithfulnessMetric, GEval, JevEval)
from deepeval.metrics.answer_relevancy.answer_relevancy import AnswerRelevancyTemplate
from deepeval.metrics.contextual_precision.contextual_precision import ContextualPrecisionTemplate
from deepeval.metrics.contextual_recall.contextual_recall import ContextualRecallTemplate
from deepeval.metrics.contextual_relevancy.contextual_relevancy import ContextualRelevancyTemplate
from deepeval.metrics.faithfulness.faithfulness import FaithfulnessTemplate
from deepeval.metrics.jev_eval import Noul
from deepeval.models import TypeSafeModel
from deepeval.test_case import LLMTestCase, SingleTurnParams

from step1_documents import HERE
from step2_store import load_env
from step3_answer import get_llm, rag
from step4_golden import OUTSIDE, load_golden

OUTPUTS = HERE / "outputs"
CORRECTNESS = "Answer Correctness"
METRIC_NAMES = ["Faithfulness", "Answer Relevancy", CORRECTNESS,        # 생성 지표
                "Context Precision", "Context Recall", "Context Relevancy"]  # 검색 지표

VERDICT_NOTE = ("\n\nIMPORTANT: Give one verdict per item in the given order. Always write a 'reason' in Korean for every "
                "verdict, including 'yes'. Call retrieval context nodes '1번 문서', '2번 문서' in the given order. "
                "Keep JSON keys and verdict values in English.")
TRUTHS_NOTE = ("\n\nIMPORTANT: Do not summarize. For the plot part (줄거리), write every sentence of the text as separate "
               "truths, keeping all names, actions, causes and details in Korean.")
REASON_NOTE = "\n\nIMPORTANT: Write the 'reason' value in Korean. Keep JSON keys in English."

CORRECTNESS_STEPS = [
    "actual_output 의 사실이 expected_output 의 사실과 맞는지 비교한다.",
    "expected_output 의 핵심 사실(이름, 날짜, 숫자, 제목)이 빠졌거나 다르면 크게 감점한다.",
    "expected_output 에 없는 정보를 더 말한 것은 틀린 사실이 아니면 감점하지 않는다.",
    "사람 이름은 한글과 영어 표기가 달라도 같은 사람이면 같은 것으로 본다.",
    "expected_output 이 확인할 수 없다는 문장이면, actual_output 도 확인할 수 없다고 했을 때만 높은 점수를 준다.",
    "판정 이유(reason)는 한국어로 쓴다.",
]


def korean(template):
    """DeepEval 템플릿에 판정마다 한국어 이유를 쓰라는 지시를 더합니다. 점수 계산은 그대로입니다."""
    class KoreanTemplate(template):
        @staticmethod
        def generate_verdicts(**kwargs):
            return template.generate_verdicts(**kwargs) + VERDICT_NOTE

        @staticmethod
        def generate_reason(**kwargs):
            return template.generate_reason(**kwargs) + REASON_NOTE
    return KoreanTemplate


class DetailedFaithfulnessTemplate(korean(FaithfulnessTemplate)):
    """줄거리를 요약하지 않고 문장마다 사실로 뽑게 합니다. 요약하면 글에 있는 내용도 확인 안 됨으로 깎입니다."""

    @staticmethod
    def generate_truths(**kwargs):
        return FaithfulnessTemplate.generate_truths(**kwargs) + TRUTHS_NOTE


def judge_metrics():
    """판사 모델 solar-pro-4 로 재는 6지표를 만듭니다."""
    judge = SolarJudge()
    return [
        FaithfulnessMetric(model=judge, evaluation_template=DetailedFaithfulnessTemplate,
                           penalize_ambiguous_claims=True),  # 검색된 글로 확인되지 않는 말도 감점합니다(기본값은 모순만 감점)
        AnswerRelevancyMetric(model=judge, evaluation_template=korean(AnswerRelevancyTemplate)),
        GEval(name=CORRECTNESS, model=judge, evaluation_steps=CORRECTNESS_STEPS,
              evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.EXPECTED_OUTPUT]),
        ContextualPrecisionMetric(model=judge, evaluation_template=korean(ContextualPrecisionTemplate)),
        ContextualRecallMetric(model=judge, evaluation_template=korean(ContextualRecallTemplate)),
        ContextualRelevancyMetric(model=judge, evaluation_template=korean(ContextualRelevancyTemplate)),
    ]


class LimitedJev(TypeSafeModel):
    """동시에 5개까지만 부르는 Jev."""

    def __init__(self):
        load_env()
        super().__init__(model="jev", api_key=os.environ["TIMELY_API_KEY"], base_url="https://api.timelyrouter.ai")
        self.limit = asyncio.Semaphore(MAX_CONCURRENT)

    async def a_decide(self, *args, **kwargs):
        async with self.limit:
            return await super().a_decide(*args, **kwargs)


def jev_metrics():
    """Jev 로 재는 6지표를 만듭니다."""
    jev = LimitedJev()
    options = {"eval_mode": "system_one", "system_one_model": jev}
    return [
        FaithfulnessMetric(**options),
        AnswerRelevancyMetric(**options),
        JevEval(name=CORRECTNESS, questions=[Noul("actual_output 은 expected_output 과 같은 사실을 말한다.")],
                system_one_model=jev,
                evaluation_params=[SingleTurnParams.ACTUAL_OUTPUT, SingleTurnParams.EXPECTED_OUTPUT]),
        ContextualPrecisionMetric(**options),
        ContextualRecallMetric(**options),
        ContextualRelevancyMetric(**options),
    ]


def answer_golden(answer_fn):
    """골든셋 전체에 answer_fn 으로 답하게 하고, 답과 검색된 영화, 근거 영화의 순위를 모읍니다."""
    golden = load_golden()
    get_llm()  # 여러 스레드가 같은 모델을 쓰도록 먼저 만들어 둡니다
    answer_fn(golden[0]["input"])
    with ThreadPoolExecutor(MAX_CONCURRENT) as pool:
        results = list(pool.map(lambda item: answer_fn(item["input"]), golden))
    records = []
    for item, result in zip(golden, results):
        found = [doc.metadata["id"] for doc in result["docs"]]
        records.append({
            "id": item["id"], "kind": item["kind"], "input": item["input"], "expected_output": item["expected_output"],
            "answer": result["answer"], "answerable": result["answerable"],
            "golden_titles": item["titles"],
            "golden_ranks": [found.index(movie_id) + 1 if movie_id in found else None for movie_id in item["movie_ids"]],
            "found_titles": [doc.metadata["title"] for doc in result["docs"]],
            "retrieval_context": [doc.page_content for doc in result["docs"]],
        })
    return records


def clean_name(name):
    """DeepEval 의 지표 이름을 RAGAS 이름으로 바꿉니다."""
    return re.sub(r" \[(GEval|JevEval)\]$", "", name).replace("Contextual", "Context")


def run_once(records, metrics):
    """DeepEval evaluate 를 한 번 부릅니다."""
    cases = [LLMTestCase(name=str(record["id"]), input=record["input"],
                         actual_output=re.sub(r"\s*\[\d+\]", "", record["answer"]),  # 근거 번호는 빼고 채점합니다
                         expected_output=record["expected_output"],
                         retrieval_context=record["retrieval_context"]) for record in records]
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):  # 안내 글은 숨깁니다
        result = evaluate(test_cases=cases, metrics=metrics,
                          async_config=AsyncConfig(max_concurrent=MAX_CONCURRENT),
                          cache_config=CacheConfig(write_cache=False),  # Windows 에서 캐시 파일 잠금 오류로 멈추는 것을 막습니다
                          display_config=DisplayConfig(print_results=False, show_indicator=False),
                          error_config=ErrorConfig(ignore_errors=True))  # 판정 하나가 실패해도 나머지는 받습니다
    return {(int(test.name), clean_name(data.name)): {"score": data.score, "reason": data.reason, "error": data.error,
                                                      "verdicts": data.verbose_logs}
            for test in result.test_results for data in test.metrics_data}


def evaluate_answers(records, make_metrics):
    """문항마다 6지표를 잽니다. 문서 밖 문항은 Answer Correctness 만 재고, 실패한 판정은 두 번까지 다시 잽니다."""
    todo = {(record["id"], name) for record in records for name in METRIC_NAMES
            if record["kind"] != OUTSIDE or name == CORRECTNESS}
    scores = {}
    for _ in range(3):
        for names in ([CORRECTNESS], [name for name in METRIC_NAMES if name != CORRECTNESS]):
            picked = [record for record in records if any((record["id"], name) in todo for name in names)]
            needed = [name for name in names if any((record["id"], name) in todo for record in picked)]
            if picked:
                metrics = [metric for metric in make_metrics() if clean_name(metric.__name__) in needed]
                for key, value in run_once(picked, metrics).items():
                    if key in todo:
                        scores[key] = value
        todo = {key for key in todo if scores.get(key, {}).get("score") is None}
        if not todo:
            break
    kinds = {record["id"]: record["kind"] for record in records}
    return [{"id": number, "kind": kinds[number], "metric": name, **scores[number, name]}
            for number, name in sorted(scores, key=lambda key: (key[0], METRIC_NAMES.index(key[1])))]


def summarize(rows):
    """지표별 평균을 전체와 유형별로 냅니다. 점수가 빈 판정은 빼고, 몇 개인지 함께 적습니다."""
    def means(picked):
        result = {}
        for name in METRIC_NAMES:
            values = [row["score"] for row in picked if row["metric"] == name and row["score"] is not None]
            result[name] = round(sum(values) / len(values), 3) if values else None
        return result
    kinds = list(dict.fromkeys(row["kind"] for row in rows))
    return {"전체": means(rows), **{kind: means([row for row in rows if row["kind"] == kind]) for kind in kinds},
            "실패한 판정 수": sum(row["score"] is None for row in rows)}


def print_summary(title, summary):
    """평균을 표로 출력합니다."""
    print(f"\n## {title}\n" + " | ".join(["유형"] + METRIC_NAMES))
    for kind, means in summary.items():
        if isinstance(means, dict):
            print(" | ".join([kind] + ["-" if means[name] is None else f"{means[name]:.2f}" for name in METRIC_NAMES]))
    print("실패한 판정 수:", summary["실패한 판정 수"])


def save_json(name, value):
    (OUTPUTS / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: outputs/{name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    records = answer_golden(rag)
    save_json("step5_answers.json", records)
    for title, make_metrics, name in (("판사 모델 solar-pro-4", judge_metrics, "step5_baseline_judge.json"),
                                      ("Jev", jev_metrics, "step5_baseline_jev.json")):
        rows = evaluate_answers(records, make_metrics)
        summary = summarize(rows)
        print_summary(title, summary)
        save_json(name, {"summary": summary, "rows": rows})


if __name__ == "__main__":
    main()
