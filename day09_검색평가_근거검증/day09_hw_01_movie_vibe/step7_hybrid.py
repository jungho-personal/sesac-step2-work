"""7단계: 키워드 검색과 의미 검색의 순위를 합쳐 찾습니다(하이브리드 검색).

이 폴더에서 실행합니다: uv run python step7_hybrid.py
"""

import json
import sys
from collections import Counter
from functools import lru_cache

from kiwipiepy import Kiwi
from langchain_postgres.v2.hybrid_search_config import HybridSearchConfig, reciprocal_rank_fusion

from step1_documents import HERE, build_documents
from step2_store import TABLE, get_store, movie_uuid, query_value, search
from step4_golden import load_golden
from step6_filter import make_filter

NOUN_COLUMN = "content_nouns"  # 영화 글의 명사를 담는 열. 키워드 검색은 이 열에서 찾습니다
TSV_LANG = "pg_catalog.simple"  # 이미 Kiwi 로 나눈 명사라 Postgres 는 공백으로 나누기만 합니다
CANDIDATES = 10  # 순위를 합치기 전에 검색마다 가져올 편수
RESULT_PATH = HERE / "outputs" / "step7_hybrid.json"


@lru_cache(maxsize=1)  # 한 번 만든 형태소 분석기를 다시 씁니다
def get_kiwi():
    return Kiwi()


def nouns(text):
    """글에서 일반 명사, 고유 명사, 영어 낱말만 뽑습니다."""
    return [token.form.lower() for token in get_kiwi().tokenize(text) if token.tag in ("NNG", "NNP", "SL")]


def add_noun_column():
    """테이블에 명사 열을 더하고 영화마다 명사를 채웁니다. 다시 실행하면 값만 덮어씁니다. 채운 행 수를 돌려줍니다."""
    documents = build_documents()
    query_value(f"ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS {NOUN_COLUMN} tsvector")
    return query_value(
        f"""WITH updated AS (
                UPDATE {TABLE} SET {NOUN_COLUMN} = to_tsvector('{TSV_LANG}', movie.nouns)
                FROM unnest($1::uuid[], $2::text[]) AS movie(id, nouns)
                WHERE langchain_id = movie.id RETURNING 1)
            SELECT count(*) FROM updated""",
        [movie_uuid(doc) for doc in documents], [" ".join(nouns(doc.page_content)) for doc in documents])


@lru_cache(maxsize=1)
def noun_counts():
    """명사마다 그 명사가 나오는 영화 수를 셉니다."""
    return Counter(noun for doc in build_documents() for noun in set(nouns(doc.page_content)))


def rarest_noun(question):
    """질문의 명사 가운데 가장 적은 영화에 나오는 하나를 고릅니다. 영화 글에 있는 명사가 없으면 빈 글입니다.

    Postgres 키워드 검색은 검색어의 낱말이 모두 있는 글만 찾으므로 낱말 하나만 넘깁니다.
    """
    counts = noun_counts()
    return min((noun for noun in nouns(question) if noun in counts), key=counts.get, default="")


def keyword_only(semantic_rows, keyword_rows, fetch_top_k, **_):
    """합치지 않고 키워드 검색 순위만 남깁니다."""
    return [dict(row) for row in keyword_rows][:fetch_top_k]


def search_with_keyword(question, keyword, k, filter, fusion):
    """의미 검색과 키워드 검색을 하고 fusion 함수로 순위를 정해 (Document, 점수) 목록을 돌려줍니다."""
    config = HybridSearchConfig(tsv_column=NOUN_COLUMN, tsv_lang=TSV_LANG, fts_query=keyword, fusion_function=fusion,
                                primary_top_k=CANDIDATES, secondary_top_k=CANDIDATES)
    return get_store().similarity_search_with_score(question, k=k, filter=filter, hybrid_search_config=config)


def keyword_search(question, k=3, filter=None):
    """키워드 검색만 합니다. 쓸 명사가 없으면 빈 목록입니다."""
    keyword = rarest_noun(question)
    return search_with_keyword(question, keyword, k, filter, keyword_only) if keyword else []


def hybrid_search(question, k=3, filter=None):
    """의미 검색과 키워드 검색의 순위를 RRF 로 합쳐 상위 k편을 돌려줍니다. 쓸 명사가 없으면 의미 검색만 합니다."""
    keyword = rarest_noun(question)
    if not keyword:
        return search(question, k=k, filter=filter)
    return search_with_keyword(question, keyword, k, filter, reciprocal_rank_fusion)


SEARCHES = {"의미 검색": search, "키워드 검색": keyword_search, "하이브리드 검색": hybrid_search}


def compare(golden, movie_filter):
    """질문 하나를 세 방법으로 찾아 상위 3편과 근거 영화의 순위(10위까지)를 돌려줍니다."""
    result = {}
    for name, search_fn in SEARCHES.items():
        movies = [doc.metadata for doc, _ in search_fn(golden["input"], k=CANDIDATES, filter=movie_filter)]
        ids = [movie["id"] for movie in movies]
        result[name] = {"top3": [movie["title"] for movie in movies[:3]],
                        "ranks": [ids.index(i) + 1 if i in ids else None for i in golden["movie_ids"]]}
    return result


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"[명사 열] {add_noun_column()}행을 채웠습니다")

    rows = []
    for golden in load_golden():
        if not golden["movie_ids"]:  # 문서 밖 질문은 근거 영화가 없습니다
            continue
        movie_filter = make_filter(golden["input"])[1]
        rows.append({"id": golden["id"], "kind": golden["kind"], "question": golden["input"], "titles": golden["titles"],
                     "keyword": rarest_noun(golden["input"]), "filter": movie_filter,
                     "필터 없음": compare(golden, None), "6단계 필터": compare(golden, movie_filter)})

    for row in rows:
        if row["id"] not in (20, 30, 32):
            continue
        print(f"\n질문 {row['id']}: {row['question']}\n  근거 영화: {', '.join(row['titles'])} | 키워드: {row['keyword']}")
        for setting in ("필터 없음", "6단계 필터"):
            for name, result in row[setting].items():
                print(f"  {setting} | {name} | 근거 영화 {result['ranks']}위 | {' / '.join(result['top3'])}")

    def hits(row, setting, name):
        return sum(rank is not None and rank <= 3 for rank in row[setting][name]["ranks"])

    print(f"\n[골든셋 {len(rows)}문항]")
    for setting in ("필터 없음", "6단계 필터"):
        for name in SEARCHES:
            found = sum(hits(row, setting, name) > 0 for row in rows)
            first = sum(1 in row[setting][name]["ranks"] for row in rows)
            print(f"  {setting} | {name} | 근거 영화가 상위 3편에 {found}문항, 1위 {first}문항")
        for label, sign in (("좋아진", 1), ("나빠진", -1)):
            changed = [row["id"] for row in rows
                       if sign * (hits(row, setting, "하이브리드 검색") - hits(row, setting, "의미 검색")) > 0]
            print(f"    하이브리드로 상위 3편의 근거 영화 수가 {label} 문항: {changed or '없음'}")

    RESULT_PATH.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {RESULT_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
