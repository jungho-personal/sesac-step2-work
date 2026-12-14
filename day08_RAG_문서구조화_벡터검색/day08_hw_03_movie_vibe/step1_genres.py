import json
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

HERE = Path(__file__).parent
TMDB_BASE = "https://api.themoviedb.org/3"
GENRES_PATH = HERE / "outputs" / "step1_genres.json"


def get_headers() -> dict:
    load_dotenv()
    token = os.getenv("TMDB_ACCESS_TOKEN")
    return {"Authorization": f"Bearer {token}", "accept": "application/json"}


def fetch_genres(language: str = "ko") -> requests.Response:
    return requests.get(f"{TMDB_BASE}/genre/movie/list", headers=get_headers(), params={"language": language}, timeout=10)


def main() -> None:
    load_dotenv()
    print(f"토큰 있음: {bool(os.getenv('TMDB_ACCESS_TOKEN'))}")
    response = fetch_genres()
    print(f"상태 코드: {response.status_code}")
    if response.status_code != 200:
        return
    data = response.json()
    GENRES_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"장르 {len(data['genres'])}개: {[g['name'] for g in data['genres']]}")
    print(f"저장: {GENRES_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
