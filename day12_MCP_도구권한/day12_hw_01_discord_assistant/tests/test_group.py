# 실행: 이 과제 폴더에서 uv run python tests/test_group.py
"""2단계 테스트 파일: 모델 없이 mcp.json 의 두 서버(assistant, discord)를 ClientGroup 으로 묶어 도구 목록과 표시를 보고, 읽기 도구만 직접 불러 봅니다.

디스코드에 쓰는 도구(보내기, 반응)는 부르지 않습니다. 텍스트 채널 이름과 id 를 출력하고 공부 채널의 최근 메시지를 읽습니다.
"""

import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent  # 이 과제 폴더(tests 의 한 단계 위)
sys.path.insert(0, str(HERE))  # 과제 폴더의 mcp_group.py 를 가져오려고 경로에 더합니다

from mcp_group import LOG_FILE, make_group  # noqa: E402

STUDY_CHANNEL = "공부"  # 메시지를 읽어 볼 채널 이름
TEXT_CHANNEL = 0  # 디스코드의 채널 종류 번호. 0 이 텍스트 채널입니다


async def call_json(group, name, **args):
    """name 도구를 직접 부르고 결과 글을 JSON 으로 읽어 돌려줍니다. JSON 이 아니면 글 그대로 돌려줍니다."""
    result = await group.call_tool(name, args, raise_on_error=False)  # 도구가 오류를 내도 멈추지 않고 오류 글을 받습니다
    text = result.content[0].text
    try:
        return json.loads(text)
    except ValueError:
        return text


def walk(data):
    """JSON 안의 딕셔너리를 깊이에 관계없이 모두 꺼냅니다(채널이 카테고리 안에 묶여 와도 찾으려고)."""
    if isinstance(data, dict):
        yield data
        for value in data.values():
            yield from walk(value)
    elif isinstance(data, list):
        for item in data:
            yield from walk(item)


async def check(group):
    """도구 목록과 표시, 텍스트 채널 이름과 id, 공부 채널의 최근 메시지를 출력합니다."""
    tools = await group.list_tools()  # 이름이 "서버이름_도구이름" 으로 바뀐 도구 목록
    print("묶은 도구", len(tools), "개")
    for tool in tools:
        hints = tool.annotations
        print(f"- {tool.name} (읽기 전용 표시: {hints.read_only_hint if hints else None}, 파괴 표시: {hints.destructive_hint if hints else None})")
    servers = ("assistant_", "discord_")
    print("모든 도구 이름이 서버 이름으로 시작:", all(tool.name.startswith(servers) for tool in tools), "\n")

    guilds = await call_json(group, "discord_discord_list_guilds")
    if isinstance(guilds, str):  # 로그인에 실패하면 JSON 대신 오류 글이 옵니다(봇의 intent 를 켜지 않았을 때 등)
        print("디스코드 서버 목록을 받지 못했습니다:", guilds)
        return
    guild = guilds["guilds"][0]  # 봇이 들어가 있는 서버는 연습 서버 하나입니다
    print(f"서버: {guild['name']} (id {guild['id']})")

    channels = await call_json(group, "discord_discord_list_channels", guild_id=guild["id"])
    texts = {item["name"]: item["id"] for item in walk(channels)
             if item.get("type") in (TEXT_CHANNEL, "text", "GuildText") and "name" in item and "id" in item}
    if not texts:  # 종류 값의 꼴이 예상과 다르면 결과를 그대로 보입니다
        print("텍스트 채널을 가려내지 못했습니다. 받은 결과:", json.dumps(channels, ensure_ascii=False)[:800])
        return
    print("텍스트 채널")
    for name, channel_id in texts.items():
        print(f"- {name}: {channel_id}")

    messages = await call_json(group, "discord_discord_read_messages", channel_id=texts[STUDY_CHANNEL], limit=10)
    print(f"\n{STUDY_CHANNEL} 채널의 최근 메시지 10개")
    print(json.dumps(messages, ensure_ascii=False, indent=2) if not isinstance(messages, str) else messages)


async def main():
    """두 서버를 묶어 띄우고 확인합니다. 서버가 멈추면 서버 기록의 끝부분을 보여 줍니다."""
    try:
        async with make_group() as group:  # 처음에는 디스코드 서버를 내려받느라 시간이 걸립니다
            await check(group)
    except Exception as error:
        print(f"서버가 멈췄습니다({type(error).__name__}: {error}). 진짜 원인은 서버 기록 {LOG_FILE.name} 의 끝부분입니다.")
        if LOG_FILE.exists():
            print("\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]))


asyncio.run(main())
