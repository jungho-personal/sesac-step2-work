import json
from datetime import date

import requests

from step1_genres import HERE, TMDB_BASE, get_headers

MOVIES_PATH = HERE / "outputs" / "step2_movies.json"
MIN_MOVIES = 30
PAGES = 3
TODAY = date.today().isoformat()


def fetch_page(page: int) -> list[dict]:
    params = {
        "primary_release_date.gte": "2026-01-01",
        "primary_release_date.lte": TODAY,
        "language": "ko-KR",
        "sort_by": "popularity.desc",
        "page": page,
    }
    response = requests.get(f"{TMDB_BASE}/discover/movie", headers=get_headers(), params=params, timeout=10)
    response.raise_for_status()
    return response.json()["results"]


def collect_movies() -> tuple[list[dict], dict]:
    by_id: dict[int, dict] = {}
    received = 0
    page = 0
    while page < PAGES or sum(1 for m in by_id.values() if m["overview"].strip()) < MIN_MOVIES:
        page += 1
        results = fetch_page(page)
        received += len(results)
        for movie in results:
            by_id.setdefault(movie["id"], movie)
    movies = [m for m in by_id.values() if m["overview"].strip()]
    stats = {"pages": page, "received": received, "unique": len(by_id), "empty_overview": len(by_id) - len(movies)}
    return movies, stats


def main() -> None:
    movies, stats = collect_movies()
    MOVIES_PATH.write_text(json.dumps(movies, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"호출한 쪽 {stats['pages']}개, 받은 영화 {stats['received']}편")
    print(f"중복 제거 후 {stats['unique']}편, 줄거리 빈 영화로 뺀 {stats['empty_overview']}편 -> 최종 {len(movies)}편")
    first = movies[0]
    print(f"첫 영화: {first['title']} ({first['release_date']}) 평점 {first['vote_average']} 장르 {first['genre_ids']}")
    print(f"  줄거리: {first['overview'][:80]}...")
    dates = [m["release_date"] for m in movies]
    print(f"개봉일 범위: {min(dates)} ~ {max(dates)}")
    print(f"개봉일 모두 2026년이고 오늘({TODAY})까지: {all(d.startswith('2026') and d <= TODAY for d in dates)}")
    print(f"줄거리 빈 영화: {sum(not m['overview'].strip() for m in movies)}")
    print(f"저장: {MOVIES_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
