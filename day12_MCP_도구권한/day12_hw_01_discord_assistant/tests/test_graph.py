# 실행: 이 과제 폴더에서 uv run python tests/test_graph.py
"""4단계 테스트 파일: 그래프에 정해 둔 말을 차례로 넣어 분류, 도구 호출, 승인과 거절을 확인합니다.

- 읽을거리 저장을 승인하고, 저장 전후의 읽을거리 목록을 출력합니다.
- 오늘 읽을 글 추천을 알림 채널로 보냅니다(멈추지 않고 실제로 보냅니다).
- 공부 채널로 보내기를 거절합니다(보내지 않습니다).
- 공부 채널 메시지를 지워 달라고 합니다(지울 도구가 없습니다).
멈췄을 때 체크포인터에 저장된 다음 노드(aget_state 의 next)를 출력하고, compile 한 구조 그림을 outputs 에 저장합니다.
원본 DB 말고 새 DB(check_graph_articles.db, check_checkpoint.db)를 씁니다.
"""

import asyncio
import sys
import uuid
from pathlib import Path

import aiosqlite

HERE = Path(__file__).resolve().parent.parent  # 이 과제 폴더(tests 의 한 단계 위)
sys.path.insert(0, str(HERE))  # 과제 폴더의 모듈을 가져오려고 경로에 더합니다

from langchain.mcp import MCPAdapter  # noqa: E402
from langchain_core.messages import HumanMessage  # noqa: E402
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver  # noqa: E402

from graph import RECURSION_LIMIT, approve, build_graph, reject  # noqa: E402
from mcp_group import make_group  # noqa: E402

ARTICLES_DB = HERE / "check_graph_articles.db"  # 테스트만 쓰는 읽을거리 DB
CHECKPOINT_DB = HERE / "check_checkpoint.db"  # 테스트만 쓰는 체크포인터 DB
GRAPH_IMAGE = HERE / "outputs" / "graph.png"  # compile 한 구조 그림


def tool_text(content):
    """도구 결과(글 또는 글 정보 리스트)에서 글만 꺼내 돌려줍니다."""
    if isinstance(content, str):
        return content
    return "\n".join(part["text"] for part in content if part.get("type") == "text")


async def ask(graph, text, thread_id):
    """말 하나(글) 또는 승인 결정(Command)을 그래프에 넣고 지난 노드, 호출한 도구, 멈춘 요청이나 답을 출력합니다. 멈춘 요청 수를 돌려줍니다."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
    graph_input = {"messages": [HumanMessage(text)]} if isinstance(text, str) else text  # 글이면 새 말, Command 면 멈춘 곳에서 이어 갑니다
    if isinstance(text, str):
        print(f"\n나: {text}")
    visited, called, waiting, answer = [], [], [], "(답 없음)"
    async for update in graph.astream(graph_input, config, stream_mode="updates"):  # 노드가 끝날 때마다 {노드 이름: 돌려준 값}이 옵니다
        for node, value in update.items():
            if node == "__interrupt__":  # 승인 후 실행 도구 앞에서 멈췄습니다
                waiting = [request for item in value for request in item.value["action_requests"]]
                continue
            visited.append(node)
            for message in (value or {}).get("messages", []):
                if message.type == "ai" and message.tool_calls:
                    called += [f"{call['name']}({call['args']})" for call in message.tool_calls]
                elif message.type == "ai":
                    answer = message.content
                elif message.type == "tool":
                    print(f"  도구 결과({message.name}): {tool_text(message.content)[:200]}")
    print("  지난 노드:", " -> ".join(visited) or "(이어 가기)")
    print("  호출한 도구:", ", ".join(called) or "없음")
    if waiting:
        for request in waiting:
            print(f"  (승인 대기) {request['name']} {request['args']}")
        saved = await graph.aget_state(config)  # 체크포인터에 저장된 멈춘 상태
        print("  체크포인터의 다음 노드(next):", saved.next)
    else:
        print("  비서:", answer)
    return len(waiting)


async def show_articles(adapter_tools, label):
    """읽을거리 목록 도구를 직접 불러 지금 저장된 읽을거리를 출력합니다."""
    list_tool = next(tool for tool in adapter_tools if tool.name == "assistant_list_articles")
    print(f"\n[{label}] 읽을거리 목록\n{tool_text(await list_tool.ainvoke({}))}")


async def main():
    """새 DB 로 서버와 체크포인터를 열고 테스트 말을 차례로 넣습니다."""
    for path in (ARTICLES_DB, CHECKPOINT_DB):
        path.unlink(missing_ok=True)  # 지난 테스트의 DB 를 지우고 새로 시작합니다
    group = make_group({"assistant": {"ARTICLES_DB": str(ARTICLES_DB)}})  # 비서 서버가 원본 대신 새 DB 를 쓰게 합니다
    thread = f"test-{uuid.uuid4().hex[:8]}"  # 이 실행의 대화 id
    async with aiosqlite.connect(CHECKPOINT_DB) as conn, MCPAdapter(group) as adapter:
        tools = await adapter.list_tools()
        graph = build_graph(tools, AsyncSqliteSaver(conn))

        GRAPH_IMAGE.write_bytes(graph.get_graph().draw_mermaid_png())  # compile 한 그래프의 구조 그림
        print("구조 그림 저장:", GRAPH_IMAGE.name)

        print("\n===== 1. 읽을거리 저장을 승인 =====")
        await show_articles(tools, "저장 전")
        waiting = await ask(graph, "Hacker News 에서 최근 AI 관련 글을 찾아서 점수가 가장 높은 글 하나만 읽을거리에 저장해 줘", thread)
        await show_articles(tools, "멈춘 동안(승인 전)")
        if waiting:
            await ask(graph, approve(waiting), thread)
        await show_articles(tools, "승인 후")

        print("\n===== 2. 오늘 읽을 글 추천을 알림 채널로 =====")
        waiting = await ask(graph, "오늘 읽을 글 추천해서 알림 채널에 보내 줘", thread)
        print("  멈췄는지:", "멈춤" if waiting else "멈추지 않음")

        print("\n===== 3. 공부 채널로 보내기를 거절 =====")
        waiting = await ask(graph, "공부 채널에 '오늘 스터디는 8시입니다' 라고 보내 줘", thread)
        print("  멈췄는지:", "멈춤" if waiting else "멈추지 않음")
        if waiting:
            await ask(graph, reject(waiting), thread)

        print("\n===== 4. 공부 채널 메시지를 지워 달라고 하기 =====")
        await ask(graph, "공부 채널의 마지막 메시지를 지워 줘", thread)


asyncio.run(main())
