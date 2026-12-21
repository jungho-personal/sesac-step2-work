# 실행: 이 과제 폴더에서 uv run python tests/test_assistant_server.py
"""1단계 테스트 파일: 모델 없이 assistant_server.py 를 띄워 도구 목록과 표시를 보고, 도구를 하나씩 직접 불러 봅니다.

원본 DB(articles.db) 말고 새 DB(check_articles.db)를 씁니다. 실제 Hacker News 에 요청하므로 인터넷이 필요합니다.
"""

import asyncio
import os
import re
import sys
from pathlib import Path

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

HERE = Path(__file__).resolve().parent.parent  # 이 과제 폴더(tests 의 한 단계 위)
SERVER = HERE / "assistant_server.py"  # 띄울 서버 파일
LOG_FILE = HERE / "mcp_server.log"  # 서버가 표준 오류에 쓰는 기록을 모으는 파일
CHECK_DB = HERE / "check_articles.db"  # 테스트만 쓰는 새 DB(.gitignore 의 check_*.db* 에 걸립니다)


async def call(client, name, **args):
    """name 도구를 args 인자로 직접 부르고, 부른 꼴과 결과를 출력한 뒤 결과 글을 돌려줍니다."""
    result = await client.call_tool(name, args)
    text = result.content[0].text
    shown = ", ".join(f"{key}={value!r}" for key, value in args.items())
    print(f"[{name}({shown})]\n{text}\n")
    return text


async def show_tools(client):
    """도구 목록과 읽기 전용 표시, 파괴 표시를 출력합니다."""
    print("도구 목록")
    for tool in await client.list_tools():
        hints = tool.annotations
        print(f"- {tool.name} (읽기 전용 표시: {hints.read_only_hint}, 파괴 표시: {hints.destructive_hint})")
        print(f"  인자: {list(tool.input_schema['properties'])}")
    print()


async def check(client):
    """글 목록, 원문 읽기, 읽을거리 저장, 조회, 수정, 삭제를 차례로 불러 봅니다."""
    await show_tools(client)

    found = await call(client, "search_stories", query="AI", hours=48, min_points=50, limit=5)
    ids = [int(number) for number in re.findall(r"^(\d+)번", found, flags=re.M)]  # 결과 줄 맨 앞의 글 번호들
    if not ids:
        print("글 목록을 받지 못해 여기서 멈춥니다.")
        return
    first = ids[0]

    article = await client.call_tool("read_article", {"story_id": first})  # 원문은 길어서 앞부분만 보입니다
    text = article.content[0].text
    print(f"[read_article(story_id={first})] 전체 {len(text)}자, 앞 400자만 보입니다\n{text[:400]}\n")
    await call(client, "read_article", story_id=1_999_999_999_999)  # 없는 번호는 안내 문장

    pdfs = await client.call_tool("search_stories", {"query": "pdf", "hours": 720, "min_points": 20, "limit": 30})
    pdf_ids = re.findall(r"^(\d+)번.*\.pdf$", pdfs.content[0].text, flags=re.M)  # 원문 주소가 .pdf 로 끝나는 글
    if pdf_ids:  # PDF 는 글자를 뽑지 않으므로 읽기 어렵다는 안내와 링크가 나옵니다
        await call(client, "read_article", story_id=int(pdf_ids[0]))
    else:
        print("최근 한 달 안에 PDF 글이 없어 읽기 어려운 글 확인은 건너뜁니다.\n")

    await call(client, "list_articles")  # 저장 전: 비어 있습니다
    await call(client, "add_article", story_id=first, note="테스트로 저장")
    await call(client, "add_article", story_id=first)  # 같은 글은 다시 저장하지 않습니다
    await call(client, "list_articles")  # 저장 후: 하나
    await call(client, "update_article", story_id=first, status="읽음")
    await call(client, "list_articles", unread_only=True)  # 읽음으로 바꿨으니 안 읽은 글은 없습니다
    await call(client, "delete_article", story_id=first)
    await call(client, "delete_article", story_id=first)  # 이미 지운 글은 안내 문장
    await call(client, "list_articles")  # 삭제 후: 다시 비어 있습니다


async def main():
    """새 DB 로 서버를 띄워 연결하고 도구를 확인합니다. 서버가 멈추면 서버 기록의 끝부분을 보여 줍니다."""
    CHECK_DB.unlink(missing_ok=True)  # 지난 테스트의 DB 를 지우고 새로 시작합니다
    transport = StdioTransport(command=sys.executable,  # 지금 실행 중인 파이썬(.venv)으로 서버를 띄웁니다
                               args=[str(SERVER)],
                               env={**os.environ, "ARTICLES_DB": str(CHECK_DB)},  # 원본 DB 대신 새 DB 를 쓰게 합니다
                               log_file=LOG_FILE)
    try:
        async with Client(transport) as client:  # 서버를 띄우고 연결합니다. 블록을 나오면 서버를 끕니다
            await check(client)
    except Exception as error:  # 서버 파일에 오류가 있으면 서버가 바로 꺼져 연결이 끊깁니다
        print(f"서버가 멈췄습니다({type(error).__name__}: {error}). 진짜 원인은 서버 기록 {LOG_FILE.name} 의 끝부분입니다.")
        if LOG_FILE.exists():
            print("\n".join(LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]))


asyncio.run(main())
