"""FastMCP 로 만든 비서 MCP 서버입니다. mcp.json 의 명령(uv run python assistant_server.py)으로 띄워 stdio 로 연결합니다.

도구 여섯을 제공합니다.
- search_stories: Hacker News 검색 API 에서 글 목록을 받습니다.
- read_article: 글 번호로 원문 글자를 읽습니다. 번역과 요약은 도구가 아니라 모델이 합니다.
- add_article, list_articles, update_article, delete_article: 읽을거리를 SQLite(articles.db)에 저장, 조회, 수정, 삭제합니다.

저장과 원문 읽기는 주소나 제목이 아니라 글 번호만 받습니다. 모델이 제목이나 주소를 지어내 저장하거나 아무 주소나 열 수 없습니다.
"""

import os
import sqlite3
import time
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from fastmcp import FastMCP

HERE = Path(__file__).resolve().parent  # 이 과제 폴더. 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다
ARTICLES_DB = os.getenv("ARTICLES_DB") or str(HERE / "articles.db")  # 읽을거리 DB. 테스트는 ARTICLES_DB 로 새 DB 를 넘깁니다
SEARCH_URL = "https://hn.algolia.com/api/v1/search"  # Hacker News 검색 API(글 목록)
ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{story_id}.json"  # Hacker News 공식 API(글 하나의 정보)
TALK_URL = "https://news.ycombinator.com/item?id={story_id}"  # Hacker News 토론 페이지
HEADERS = {"User-Agent": "personal-reading-assistant/0.1"}  # 요청에 붙이는 프로그램 이름
TIMEOUT = 10  # 10초 안에 답이 없으면 멈춥니다
MIN_CHARS = 500  # 뽑힌 글자가 이보다 적으면 원문을 읽지 못한 것으로 봅니다
MAX_CHARS = 100_000  # 사고 방지용 상한. 비정상적으로 큰 페이지가 그대로 모델에 넘어가지 않게 합니다
HARD_TO_READ = "원문 확인이 힘들어요. 직접 링크를 확인해 보시겠어요?"  # 원문을 읽지 못했을 때의 안내

mcp = FastMCP("assistant")  # 서버 이름입니다. 묶은 뒤 도구 이름은 assistant_도구이름 이 됩니다


def _connect():
    """DB 파일을 열고, 읽을거리 테이블이 없으면 만듭니다."""
    conn = sqlite3.connect(ARTICLES_DB)
    conn.execute("CREATE TABLE IF NOT EXISTS articles (story_id INTEGER PRIMARY KEY, title TEXT, url TEXT, "
                 "points INTEGER, saved_date TEXT, status TEXT, note TEXT)")  # 글 번호, 제목, 원문 주소, 점수, 저장한 날, 읽음 여부, 메모
    return conn


def _fetch_item(story_id):
    """공식 API 에서 글 하나의 정보를 받습니다. 없는 번호이거나 받지 못하면 None 입니다."""
    try:
        response = requests.get(ITEM_URL.format(story_id=story_id), headers=HEADERS, timeout=TIMEOUT)
        return response.json()  # 없는 번호는 null 이 와서 None 이 됩니다
    except (requests.RequestException, ValueError):
        return None


def _links(story_id, url):
    """원문 링크와 토론 링크 줄을 만듭니다. 원문 주소가 없는 글(Ask HN 등)은 토론 링크만 있습니다."""
    talk = TALK_URL.format(story_id=story_id)
    return f"원문 링크: {url}\n토론 링크: {talk}" if url else f"토론 링크: {talk}"


def _page_text(html):
    """HTML 에서 화면에 보이는 글자만 뽑습니다."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):  # 본문이 아닌 부분은 뺍니다
        tag.decompose()
    return soup.get_text(" ", strip=True)


@mcp.tool(annotations={"readOnlyHint": True})  # 읽기 전용 표시: 환경을 바꾸지 않는다는 힌트입니다
def search_stories(query: str = "", hours: int = 24, min_points: int = 0, limit: int = 10) -> str:
    """Hacker News 에서 최근 hours 시간 안에 올라온 글을 점수가 높은 순으로 찾아 번호, 점수, 댓글 수, 제목, 원문 주소를 돌려줍니다. query(영어 검색어, 예: AI)를 비우면 전체에서 찾습니다. 새 글이나 읽을 글을 찾을 때 씁니다."""
    since = int(time.time()) - hours * 3600  # 이 시각 뒤에 올라온 글만 받습니다
    params = {"query": query, "tags": "story",  # 댓글은 빼고 글만
              "numericFilters": f"created_at_i>{since},points>={min_points}",
              "hitsPerPage": max(1, min(limit, 30))}  # 한 번에 30개까지만 받습니다
    try:
        response = requests.get(SEARCH_URL, params=params, headers=HEADERS, timeout=TIMEOUT)
        hits = response.json()["hits"]
    except (requests.RequestException, ValueError, KeyError):
        return "Hacker News 글 목록을 받지 못했습니다. 잠시 뒤 다시 시도가 필요합니다."
    if not hits:
        return f"최근 {hours}시간 안에 조건에 맞는 글이 없습니다."
    hits.sort(key=lambda hit: hit.get("points") or 0, reverse=True)  # 점수가 높은 순
    return "\n".join(f"{hit['objectID']}번 | {hit.get('points') or 0}점 | 댓글 {hit.get('num_comments') or 0}개 | "
                     f"{hit.get('title')} | {hit.get('url') or '원문 주소 없음'}" for hit in hits)


@mcp.tool(annotations={"readOnlyHint": True})
def read_article(story_id: int) -> str:
    """글 번호(story_id)로 Hacker News 글의 원문 글자를 읽어 제목, 점수와 댓글 수, 원문 링크, 토론 링크와 함께 돌려줍니다. 글을 번역하거나 요약하기 전에 씁니다. 원문을 읽기 어려우면 링크만 돌려줍니다."""
    item = _fetch_item(story_id)
    if not item or item.get("type") != "story":
        return f"{story_id}번 글이 없습니다. search_stories 로 번호 확인이 필요합니다."
    title, url = item.get("title", ""), item.get("url", "")
    head = f"제목: {title}\n점수: {item.get('score', 0)}점 / 댓글: {item.get('descendants', 0)}개\n{_links(story_id, url)}"
    if not url:  # 원문 주소가 없는 글은 Hacker News 글 자체의 본문을 읽습니다
        text = _page_text(item.get("text") or "")
        return f"{head}\n\n{text}" if text else f"{head}\n\n{HARD_TO_READ}"
    if url.lower().split("?")[0].endswith(".pdf"):  # PDF 는 뷰어 화면의 글자만 나와서 받지 않습니다
        return f"{head}\n\n{HARD_TO_READ}"
    try:
        response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException:
        return f"{head}\n\n{HARD_TO_READ}"
    if "html" not in response.headers.get("content-type", ""):  # PDF 같은 파일은 글자를 뽑지 않습니다
        return f"{head}\n\n{HARD_TO_READ}"
    text = _page_text(response.text)
    if len(text) < MIN_CHARS:  # X 처럼 스크립트로만 그리는 페이지나 막힌 기사는 글자가 거의 나오지 않습니다
        return f"{head}\n\n{HARD_TO_READ}"
    if len(text) > MAX_CHARS:
        return f"{head}\n\n(원문이 길어 앞 {MAX_CHARS}자만 가져왔습니다)\n{text[:MAX_CHARS]}"
    return f"{head}\n\n{text}"


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False})  # 쓰기 도구: 읽을거리를 하나 더합니다
def add_article(story_id: int, note: str = "") -> str:
    """글 번호(story_id)의 글을 읽을거리에 저장합니다. 제목과 원문 주소는 Hacker News 에서 직접 가져옵니다. note 에 메모를 남길 수 있습니다. 글을 저장하거나 나중에 읽겠다고 할 때 씁니다."""
    item = _fetch_item(story_id)
    if not item or item.get("type") != "story":
        return f"{story_id}번 글이 없습니다. search_stories 로 번호 확인이 필요합니다."
    conn = _connect()
    if conn.execute("SELECT 1 FROM articles WHERE story_id = ?", (story_id,)).fetchone():  # 같은 글은 다시 저장하지 않습니다
        conn.close()
        return f"{story_id}번 글은 이미 읽을거리에 있습니다."
    conn.execute("INSERT INTO articles VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (story_id, item.get("title", ""), item.get("url", ""), item.get("score", 0),
                  date.today().isoformat(), "안읽음", note))
    conn.commit()
    conn.close()
    return f"{story_id}번 글 '{item.get('title', '')}'을 읽을거리에 저장했습니다."


@mcp.tool(annotations={"readOnlyHint": True})
def list_articles(unread_only: bool = False) -> str:
    """저장한 읽을거리를 번호, 읽음 여부, 점수, 제목, 링크와 함께 저장한 날짜순으로 돌려줍니다. unread_only 가 참이면 안 읽은 글만 돌려줍니다. 읽을거리 목록을 묻거나 오늘 읽을 글을 고를 때 씁니다."""
    conn = _connect()
    where = "WHERE status = '안읽음'" if unread_only else ""
    rows = conn.execute(f"SELECT story_id, title, url, points, saved_date, status, note FROM articles {where} "
                        "ORDER BY saved_date, story_id").fetchall()
    conn.close()
    if not rows:
        return "저장된 읽을거리가 없습니다."
    lines = []
    for story_id, title, url, points, saved_date, status, note in rows:
        link = url or TALK_URL.format(story_id=story_id)  # 원문 주소가 없으면 토론 링크
        lines.append(f"{story_id}번 | {status} | {points}점 | {saved_date} | {title} | {link}" + (f" | 메모: {note}" if note else ""))
    return "\n".join(lines)


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False})
def update_article(story_id: int, status: str = "", note: str = "") -> str:
    """글 번호(story_id)로 읽을거리를 찾아 읽음 여부(status: 읽음 또는 안읽음)나 메모(note)를 바꿉니다. 비워 둔 것은 그대로 둡니다. 글을 읽었다고 표시하거나 메모를 고칠 때 씁니다."""
    if status and status not in ("읽음", "안읽음"):
        return "status 는 읽음 또는 안읽음 가운데 하나입니다."
    conn = _connect()
    row = conn.execute("SELECT status, note FROM articles WHERE story_id = ?", (story_id,)).fetchone()
    if row is None:  # 없는 번호는 예외 대신 안내 문장
        conn.close()
        return f"{story_id}번 글이 읽을거리에 없습니다. list_articles 로 번호 확인이 필요합니다."
    new_status, new_note = status or row[0], note or row[1]
    conn.execute("UPDATE articles SET status = ?, note = ? WHERE story_id = ?", (new_status, new_note, story_id))
    conn.commit()
    conn.close()
    return f"{story_id}번 글을 {new_status}" + (f", 메모 '{new_note}'" if new_note else "") + "(으)로 바꿨습니다."


@mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": True})  # 파괴 표시: 지운 읽을거리는 되돌릴 수 없습니다
def delete_article(story_id: int) -> str:
    """글 번호(story_id)의 글을 읽을거리에서 지웁니다. 읽을거리를 지우거나 빼 달라고 할 때 씁니다."""
    conn = _connect()
    deleted = conn.execute("DELETE FROM articles WHERE story_id = ?", (story_id,)).rowcount
    conn.commit()
    conn.close()
    if not deleted:
        return f"{story_id}번 글이 읽을거리에 없습니다. list_articles 로 번호 확인이 필요합니다."
    return f"{story_id}번 글을 읽을거리에서 지웠습니다."


if __name__ == "__main__":
    mcp.run()  # stdio 로 실행합니다(표준 입력으로 요청을 받고 표준 출력으로 답합니다)
