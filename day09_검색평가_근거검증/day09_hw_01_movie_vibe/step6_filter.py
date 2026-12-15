"""6단계: 질문에서 조건을 뽑아 메타데이터 필터를 만들고, 거른 영화 안에서 의미 검색합니다.

이 폴더에서 실행합니다: uv run python step6_filter.py
"""

import json
import sys
from typing import Literal

from pydantic import BaseModel, Field

from step1_documents import HERE, build_documents
from step2_store import get_store, search
from step3_answer import get_llm
from step4_golden import load_golden

MOVIES = [doc.metadata for doc in build_documents()]
GENRES = sorted({genre for movie in MOVIES for genre in movie["genres"]})
LANGUAGES = {movie["original_language"] for movie in MOVIES}
DIRECTORS = sorted({name for movie in MOVIES for name in movie["directors"]})
CAST = sorted({name for movie in MOVIES for name in movie["cast"]})
RESULT_PATH = HERE / "outputs" / "step6_filter.json"

CONDITION_PROMPT = """질문에서 영화를 거를 조건만 뽑는다.
- 질문에 글자로 적힌 조건만 뽑고 짐작하지 않는다. 줄거리 내용으로 장르를 짐작하지 않는다.
- 영화 제목, 줄거리 속 인물 이름, 알려 달라고 묻는 항목(감독, 장르, 평점 등)은 조건이 아니다.
- 2026년은 모든 영화에 해당하므로 조건이 아니다.
- 사람 이름은 질문에 적힌 그대로 적는다.
- 고를 수 있는 장르에 없는 장르는 비슷한 장르로 바꾸지 말고 뽑지 않는다."""

NAME_PROMPT = """질문의 이름과 같은 사람을 목록에서 찾는다. 목록의 이름은 한글, 영어, 원어로 섞여 있으니 소리를 비교한다.
[목록]
"""


class Genre(BaseModel):
    """질문이 말한 장르 하나."""
    text: str = Field(description="장르를 말한 질문 속 표현 그대로")
    value: Literal[tuple(GENRES)]


class Conditions(BaseModel):
    """질문에 적힌 조건. *_text 는 코드가 질문에 정말 있는 말인지 확인할 때 씁니다."""
    genres: list[Genre] = Field(description="질문이 조건으로 건 장르. 없으면 빈 목록")
    directors: list[str] = Field(description="조건으로 건 감독 이름. 질문에 적힌 그대로. 없으면 빈 목록")
    cast: list[str] = Field(description="조건으로 건 배우 이름. 질문에 적힌 그대로. 없으면 빈 목록")
    months_text: str | None = Field(description="개봉 시기를 말한 질문 속 표현 그대로. 없으면 null")
    months_role: Literal["개봉 시기", "줄거리 속 시기"] | None = Field(
        description="그 시기에 개봉하거나 볼 영화를 찾으면 개봉 시기, 그 시기에 사건이 벌어지는 이야기를 찾으면 줄거리 속 시기. 없으면 null")
    months: list[int] = Field(description="그 시기의 월. 봄 3,4,5 여름 6,7,8 가을 9,10,11 겨울 12,1,2 "
                                          "상반기 1,2,3,4,5,6 하반기 7,8,9,10,11,12. 없으면 빈 목록")
    language_text: str | None = Field(description="나라나 언어를 말한 질문 속 표현 그대로(예: 한국 영화, 프랑스어). 없으면 null")
    language: str | None = Field(description="그 나라나 언어의 ISO 639-1 코드 두 글자(한국 ko, 독일 de). "
                                             "language_text 가 null 이면 null")
    vote_text: str | None = Field(description="평점 기준 숫자를 말한 질문 속 표현 그대로. 없으면 null")
    vote_min: float | None = Field(description="평점 하한. 없으면 null")
    vote_max: float | None = Field(description="평점 상한. 없으면 null")


class NameMatch(BaseModel):
    """목록에서 찾은 이름."""
    name: str | None = Field(description="목록에서 소리가 가장 비슷한 이름. 목록의 표기 그대로. 없으면 null")
    reading: str = Field(description="고른 이름을 한글로 읽은 소리. 없으면 빈 글")
    same_person: bool = Field(description="질문의 이름과 성과 이름이 모두 같은 소리면 true. 성이나 이름 하나만 비슷하거나, "
                                          "질문의 말이 사람의 성과 이름이 아니면 false")


def match_name(name, names):
    """질문의 이름과 소리가 같은 이름을 저장된 표기로 돌려줍니다. 없으면 None 입니다."""
    result = get_llm().with_structured_output(NameMatch).invoke(
        [("system", NAME_PROMPT + "\n".join(names)), ("human", name)])
    return result.name if result.same_person and result.name in names else None


def extract_conditions(question):
    """질문에 적힌 조건만 dict 로 돌려줍니다. 근거 표현이 질문에 없는 조건은 버립니다."""
    found = get_llm().with_structured_output(Conditions).invoke([("system", CONDITION_PROMPT), ("human", question)])
    conditions = {
        "genres": [genre.value for genre in found.genres if genre.text in question],
        "directors": [match_name(name, DIRECTORS) for name in found.directors if name in question],
        "cast": [match_name(name, CAST) for name in found.cast if name in question],
    }
    conditions = {key: [value for value in values if value] for key, values in conditions.items()}
    if found.months_text and found.months_text in question and found.months_role == "개봉 시기":
        conditions["months"] = found.months
    if found.language_text and found.language_text in question and found.language in LANGUAGES:
        conditions["language"] = found.language
    if found.vote_text and found.vote_text in question:
        conditions["vote_min"], conditions["vote_max"] = found.vote_min, found.vote_max
    return {key: value for key, value in conditions.items() if value}


def to_filter(conditions):
    """조건을 PGVectorStore 필터로 바꿉니다. 조건이 여러 개면 모두 맞아야 합니다."""
    parts = [{f"{key}_key": {"$like": f"%|{value}|%"}}
             for key in ("genres", "directors", "cast") for value in conditions.get(key, [])]
    for key, column, operator in (("months", "release_month", "$in"), ("language", "original_language", "$eq"),
                                  ("vote_min", "vote_average", "$gte"), ("vote_max", "vote_average", "$lte")):
        if key in conditions:
            parts.append({column: {operator: conditions[key]}})
    return {"$and": parts} if parts else None


def make_filter(question):
    """(조건, 필터)를 돌려줍니다. 조건이 없거나 맞는 영화가 없으면 필터는 None 입니다."""
    conditions = extract_conditions(question)
    movie_filter = to_filter(conditions)
    if movie_filter and not get_store().get(where=movie_filter, limit=1)["ids"]:
        movie_filter = None
    return conditions, movie_filter


def filtered_search(question, k=3):
    """필터로 거른 영화 안에서 의미 검색합니다."""
    return search(question, k=k, filter=make_filter(question)[1])


def show(question):
    """질문 하나의 조건, 필터, 찾은 영화를 출력하고 돌려줍니다."""
    conditions, movie_filter = make_filter(question)
    movies = [doc.metadata for doc, _ in search(question, filter=movie_filter)]
    print(f"\n질문: {question}\n  조건: {conditions}\n  필터: {movie_filter}")
    for movie in movies:
        print(f"  - {movie['title']} | {movie['release_month']}월 | {', '.join(movie['genres'])} | "
              f"{movie['original_language']} | {movie['vote_average']:.1f}점 | 감독 {', '.join(movie['directors'])}")
    return {"question": question, "conditions": conditions, "filter": movie_filter,
            "found": [movie["title"] for movie in movies]}


def compare_golden():
    """골든셋에서 근거 영화가 상위 3편에 든 비율을 필터 전후로 견줍니다."""
    rows = []
    for golden in load_golden():
        if not golden["movie_ids"]:  # 문서 밖 질문은 근거 영화가 없습니다
            continue
        question, answers = golden["input"], set(golden["movie_ids"])
        conditions, movie_filter = make_filter(question)
        hits = [len(answers & {doc.metadata["id"] for doc, _ in search(question, filter=f)}) / len(answers)
                for f in (None, movie_filter)]
        rows.append({"id": golden["id"], "kind": golden["kind"], "question": question, "conditions": conditions,
                     "filter": movie_filter, "before": hits[0], "after": hits[1]})
    return rows


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print("[조건이 있는 질문]")
    examples = [show(question) for question in (
        "제이크 시맨스키 감독이 만든 영화 알려 줘",
        "여름에 개봉하는 공포 영화 알려 줘",
        "평점 7점 이상인 한국 영화 알려 줘")]
    print("\n[거르지 않아야 하는 질문]")
    no_filter = [show(question) for question in (
        "봉준호 감독이 만든 영화 알려 줘", "독일 영화 알려 줘", "서부극 있어?")]

    rows = compare_golden()
    print("\n[골든셋] 근거 영화가 상위 3편에 든 비율")
    for kind in [*dict.fromkeys(row["kind"] for row in rows), "전체"]:
        group = [row for row in rows if kind in (row["kind"], "전체")]
        before, after = (sum(row[key] for row in group) / len(group) for key in ("before", "after"))
        print(f"  {kind}: 필터 전 {before:.2f} → 필터 후 {after:.2f}")
    print("  필터 때문에 근거 영화가 빠진 문항:", [row["id"] for row in rows if row["after"] < row["before"]] or "없음")

    RESULT_PATH.write_text(json.dumps({"examples": examples, "no_filter": no_filter, "golden": rows},
                                      ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {RESULT_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
