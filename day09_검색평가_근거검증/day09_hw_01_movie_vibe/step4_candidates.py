"""4단계(1): 질문 유형마다 골든셋 후보 8개를 DeepEval Synthesizer 로 만듭니다.

이 폴더에서 실행합니다: uv run python step4_candidates.py
"""

import asyncio
import json
import random
import re
import sys
from collections import Counter

from solar_judge import SolarJudge  # DeepEval 보다 먼저 불러와 사용 통계 전송을 끕니다

from deepeval.synthesizer import Synthesizer
from deepeval.synthesizer.config import EvolutionConfig, FiltrationConfig, StylingConfig

from step1_documents import HERE, build_documents

CANDIDATES_PATH = HERE / "outputs" / "step4_candidates.json"
PER_KIND = 8  # 유형마다 만들 후보 수
SEED = 2026
SEASONS = {"봄": [3, 4, 5], "여름": [6, 7, 8], "가을": [9, 10, 11], "겨울": [12, 1, 2]}
LANGUAGES = {"ko": "한국어", "ja": "일본어", "es": "스페인어", "fr": "프랑스어", "zh": "중국어", "th": "태국어", "hi": "힌디어"}

KINDS = {  # 유형 이름: 질문의 꼴. {target} 에는 코드가 고른 사람이나 조건이 들어갑니다
    "영화 정보": "영화 제목을 넣어 감독, 출연, 개봉일, 장르, 상영 시간, 평점 가운데 한두 가지를 묻는 짧은 한국어 질문 한 문장",
    "줄거리 질문": "영화 제목을 넣어 줄거리에 나오는 사건이나 까닭을 묻는 짧은 한국어 질문 한 문장",
    "줄거리로 찾기": "영화 제목과 등장인물 이름을 쓰지 않고, 줄거리를 일상적인 다른 말로 짧게 설명하며 어떤 영화인지 묻는 한국어 질문 한 문장",
    "사람 이름으로 찾기": "{target} 의 영화가 무엇인지 묻는 짧은 한국어 질문 한 문장. 사람 이름은 반드시 한글로 소리 나는 대로 쓰고, 영화 제목은 쓰지 않는다",
    "조건으로 찾기": "'{target}' 조건에 맞는 영화를 찾아 달라는 짧은 한국어 질문 한 문장. 이 조건을 모두 쓰고 다른 조건과 영화 제목은 쓰지 않는다",
}


def pick_people(docs, rng):
    """영어로만 저장된 이름 6개(감독 4, 출연 2)와 한글 이름 감독 2개를 골라, 그 사람의 영화를 모두 근거로 묶습니다."""
    def choose(field, role, latin, count):
        names = sorted({name for doc in docs for name in doc.metadata[field]
                        if (bool(re.search("[A-Za-z]", name)) and not re.search("[가-힣]", name)) == latin
                        and (latin or re.search("[가-힣]", name))})
        return [(f"{role} {name}", [doc for doc in docs if name in doc.metadata[field]]) for name in rng.sample(names, count)]
    return (choose("directors", "감독", True, 4) + choose("cast", "배우", True, 2) + choose("directors", "감독", False, 2))


def pick_conditions(docs, rng):
    """맞는 영화가 1~3편인 조건을 종류마다 두 개씩 고릅니다. 답할 때 상위 3편만 보기 때문입니다."""
    genres = sorted({genre for doc in docs for genre in doc.metadata["genres"]})
    def season(name): return lambda m: m["release_month"] in SEASONS[name]
    def genre(name): return lambda m: name in m["genres"]
    def rating(value): return lambda m: m["vote_average"] >= value
    def language(code): return lambda m: m["original_language"] == code
    pools = [
        [(f"{s}에 개봉, {g} 장르", [season(s), genre(g)]) for s in SEASONS for g in genres],
        [(f"{s}에 개봉, {g} 장르, 평점 {r}점 이상", [season(s), genre(g), rating(r)]) for s in SEASONS for g in genres for r in (7, 8)],
        [(f"{g} 장르, 평점 {r}점 이상", [genre(g), rating(r)]) for g in genres for r in (7, 8)],
        [(f"원어가 {name}, 평점 {r}점 이상", [language(code), rating(r)]) for code, name in LANGUAGES.items() for r in (6, 7)],
    ]
    picked = []
    for pool in pools:
        matched = [(text, [doc for doc in docs if all(test(doc.metadata) for test in tests)]) for text, tests in pool]
        picked += rng.sample([(text, found) for text, found in matched if 1 <= len(found) <= 3], 2)
    return picked


def pick_contexts():
    """유형마다 (대상, 근거 영화 목록) 8묶음을 고릅니다. 앞의 세 유형은 영화가 서로 겹치지 않습니다."""
    docs = build_documents()
    rng = random.Random(SEED)
    long_docs = [doc for doc in docs if len(doc.page_content.split("줄거리: ", 1)[1]) >= 200]
    plots = rng.sample(long_docs, PER_KIND * 2)  # 줄거리를 묻는 두 유형은 줄거리가 200자 이상인 영화에서 고릅니다
    used = {doc.metadata["id"] for doc in plots}
    facts = rng.sample([doc for doc in docs if doc.metadata["id"] not in used], PER_KIND)
    return {
        "영화 정보": [("", [doc]) for doc in facts],
        "줄거리 질문": [("", [doc]) for doc in plots[:PER_KIND]],
        "줄거리로 찾기": [("", [doc]) for doc in plots[PER_KIND:]],
        "사람 이름으로 찾기": pick_people(docs, rng),
        "조건으로 찾기": pick_conditions(docs, rng),
    }


async def make_candidate(judge, limit, kind, target, docs):
    """근거 영화 한 묶음으로 질문과 정답 답변을 하나 만듭니다."""
    synthesizer = Synthesizer(
        model=judge,
        max_concurrent=1,
        styling_config=StylingConfig(
            scenario="2026년 개봉 영화를 찾는 사람이 영화 안내 도우미에게 한국어로 묻는다.",
            task="2026년 개봉 영화의 정보와 줄거리를 안내하는 도우미",
            input_format=KINDS[kind].format(target=target),
            expected_output_format="근거에 적힌 내용만으로 질문에 바로 답하는 한국어 한두 문장. "
                                   "영화를 찾는 질문이면 근거에 있는 영화 제목을 빠짐없이 쓴다"),
        evolution_config=EvolutionConfig(num_evolutions=0),  # 질문을 다시 쓰면 정한 유형에서 벗어날 수 있어 쓰지 않습니다
        filtration_config=FiltrationConfig(critic_model=judge, max_quality_retries=1))
    async with limit:
        goldens = await synthesizer.a_generate_goldens_from_contexts(
            contexts=[[doc.page_content for doc in docs]], max_goldens_per_context=1)
    golden = goldens[0]
    return {"kind": kind, "target": target, "input": golden.input, "expected_output": golden.expected_output,
            "titles": [doc.metadata["title"] for doc in docs], "movie_ids": [doc.metadata["id"] for doc in docs],
            "context": golden.context}


async def make_candidates():
    """모든 유형의 후보를 만듭니다. 동시에 5개까지만 부릅니다."""
    judge, limit = SolarJudge(), asyncio.Semaphore(5)
    jobs = [make_candidate(judge, limit, kind, target, docs)
            for kind, groups in pick_contexts().items() for target, docs in groups]
    return [{"id": number, **item} for number, item in enumerate(await asyncio.gather(*jobs), 1)]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    candidates = asyncio.run(make_candidates())
    CANDIDATES_PATH.write_text(json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    for item in candidates:
        print(f"\n[{item['id']}] {item['kind']} | 근거: {', '.join(item['titles'])} | 대상: {item['target'] or '-'}")
        print(f"  질문: {item['input']}\n  정답: {item['expected_output']}")
    print(f"\n후보 {len(candidates)}개", dict(Counter(item["kind"] for item in candidates)))
    print(f"저장: {CANDIDATES_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
