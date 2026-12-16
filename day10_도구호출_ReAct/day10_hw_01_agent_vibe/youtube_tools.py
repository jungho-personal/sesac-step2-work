"""3단계: 유튜브 영상을 검색하는 도구와 영상의 조회수, 좋아요, 길이를 보는 도구입니다.

확인(실행할 때마다 하루 100번인 검색을 1번 씁니다): uv run python youtube_tools.py
"""

import os
import re

import requests
from langchain_core.tools import tool

from settings import HERE, load_env

load_env()

API_URL = "https://www.googleapis.com/youtube/v3"
WATCH_URL = "https://www.youtube.com/watch?v="


def call_youtube(operation, params):
    """YouTube Data API 를 불러 (항목 목록, 안내 문장)을 돌려줍니다. 성공하면 안내 문장이 None 입니다."""
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        return [], "유튜브 API 키(YOUTUBE_API_KEY)가 없어 찾지 못했습니다. .env 를 확인해 주세요."
    try:
        response = requests.get(f"{API_URL}/{operation}", params={"key": key, **params}, timeout=10)
    except requests.ConnectionError:
        return [], "유튜브 API 에 연결하지 못했습니다. 인터넷 연결을 확인하고 잠시 뒤 다시 시도해 주세요."
    except requests.Timeout:
        return [], "유튜브 API 의 응답이 늦어 찾지 못했습니다. 잠시 뒤 다시 시도해 주세요."
    if response.ok:
        return response.json()["items"], None
    if "quotaExceeded" in response.text:
        return [], "오늘 쓸 수 있는 유튜브 API 할당량을 다 썼습니다. 오늘은 다시 부르지 말고 사용자에게 내일 다시 찾아 달라고 알려 주세요."
    if "API_KEY_INVALID" in response.text:
        return [], "유튜브 API 키가 맞지 않아 찾지 못했습니다. .env 의 YOUTUBE_API_KEY 를 확인해 주세요."
    return [], f"유튜브 API 가 요청을 거절했습니다(HTTP {response.status_code})."


def read_duration(text):
    """PT15M43S 같은 길이를 15분 43초로 바꿉니다. 길이가 없거나 0(실시간 방송)이면 정보 없음입니다."""
    numbers = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text or "")
    parts = zip(numbers.groups(), ("일", "시간", "분", "초")) if numbers else []
    return " ".join(f"{int(number)}{unit}" for number, unit in parts if number and int(number)) or "정보 없음"


@tool
def search_videos(query: str) -> str:
    """유튜브에서 영상을 검색해 5개의 제목, 채널, 영상 id, 주소를 돌려줍니다. 조회수, 좋아요, 길이는 나오지 않습니다."""
    if not query.strip():
        return "검색어가 비어 있습니다. 무엇을 찾을지 검색어를 넣어 주세요."
    videos, problem = call_youtube("search", {
        "part": "snippet",
        "q": query,
        "type": "video",
        "videoEmbeddable": "true",  # 대화 화면에서 바로 볼 수 있는 영상만 찾습니다
        "maxResults": 5,
        "regionCode": "KR",
        "relevanceLanguage": "ko",
    })
    if problem:
        return problem
    if not videos:
        return f"'{query}'(으)로 찾은 영상이 없습니다. 다른 검색어로 찾아 주세요."
    lines = []
    for video in videos:
        video_id, snippet = video["id"]["videoId"], video["snippet"]
        lines.append(f"제목: {snippet['title']} / 채널: {snippet['channelTitle']} / id: {video_id} / 주소: {WATCH_URL}{video_id}")
    return "\n".join(lines)


@tool
def get_video_details(video_ids: list[str]) -> str:
    """영상 id 목록의 제목, 조회수, 좋아요, 길이를 한 번에 봅니다. id 는 검색 결과나 유튜브 주소의 v= 뒤에서 가져옵니다."""
    if not 1 <= len(video_ids) <= 50:
        return "영상 id 는 1개부터 50개까지 넣을 수 있습니다. id 를 모르면 먼저 영상을 검색해 주세요."
    videos, problem = call_youtube("videos", {"part": "snippet,statistics,contentDetails", "id": ",".join(video_ids)})
    if problem:
        return problem
    found = {video["id"]: video for video in videos}
    lines = []
    for video_id in video_ids:
        if video_id not in found:  # 없는 id 는 오류 없이 응답에서 빠집니다
            lines.append(f"id {video_id}: 영상을 찾지 못했습니다. 없거나 비공개인 영상입니다.")
            continue
        video = found[video_id]
        views, likes = (video["statistics"].get(name) for name in ("viewCount", "likeCount"))
        lines.append(
            f"제목: {video['snippet']['title']} / 조회수: {f'{int(views):,}회' if views else '비공개 또는 정보 없음'}"
            f" / 좋아요: {f'{int(likes):,}개' if likes else '비공개 또는 정보 없음'}"
            f" / 길이: {read_duration(video['contentDetails'].get('duration'))} / 주소: {WATCH_URL}{video_id}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    from unittest.mock import Mock, patch

    lines = []

    def check(tool_to_call, args, note=""):
        answer = tool_to_call.invoke(args)
        lines.append(f"[{tool_to_call.name}] {args} {note}\n{answer}\n")
        return answer

    found = re.findall(r"id: (\S+)", check(search_videos, {"query": "면접 준비"}))
    first = found[0] if found else "dHgfdbyQgHc"  # 검색이 안 되면 API 확인 때 찾은 영상으로 나머지를 봅니다
    check(get_video_details, {"video_ids": [first]})
    check(get_video_details, {"video_ids": [first, "aaaaaaaaaaa"]})
    check(get_video_details, {"video_ids": ["aaaaaaaaaaa"]})
    check(search_videos, {"query": " "})
    check(get_video_details, {"video_ids": []})

    one = {"video_ids": [first]}
    key = os.environ.pop("YOUTUBE_API_KEY")
    check(get_video_details, one, "(키가 없을 때)")
    os.environ["YOUTUBE_API_KEY"] = "wrong"
    check(get_video_details, one, "(키가 틀렸을 때)")
    os.environ["YOUTUBE_API_KEY"] = key
    quota = Mock(ok=False, status_code=403, text='{"error": {"errors": [{"reason": "quotaExceeded"}]}}')
    with patch("requests.get", return_value=quota):
        check(search_videos, {"query": "면접 준비"}, "(할당량 초과: 흉내 낸 응답)")
    API_URL = "https://no-such-host.invalid"
    check(get_video_details, one, "(연결이 안 될 때)")

    result = "\n".join(lines)
    print(result)
    (HERE / "outputs" / "step3_youtube_tools.txt").write_text(result, encoding="utf-8")
