# 실행: 이 과제 폴더에서 uv run python tests/test_policy.py
"""3단계 테스트 파일: 모델 없이 권한 정책표대로 넘길 도구와 승인할 도구를 출력하고, 메시지 보내기가 알림 채널과 다른 채널에서 멈추는지 봅니다.

디스코드에 실제로 보내지 않습니다. 멈출지는 승인 미들웨어의 interrupt_on 설정과 when 함수에 도구 요청을 넣어 확인합니다.
"""

import asyncio
import os
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent.parent  # 이 과제 폴더(tests 의 한 단계 위)
sys.path.insert(0, str(HERE))  # 과제 폴더의 모듈을 가져오려고 경로에 더합니다

from langchain.mcp import MCPAdapter  # noqa: E402

from mcp_group import make_group  # noqa: E402
from policy import BLOCKED_NAMES, POLICY, SEND_TOOL, approval_middleware, check_policy_names, pick_tools  # noqa: E402

STUDY_CHANNEL_ID = "1584474208270950500"  # 2단계 테스트 출력에서 본 공부 채널 id(알림 채널이 아닌 채널의 예)


def stops(middleware, name, args):
    """승인 미들웨어가 이 도구 요청 앞에서 멈출지를 미들웨어와 같은 차례로 판단해 돌려줍니다."""
    config = middleware.interrupt_on.get(name)  # 미들웨어는 요청한 도구 이름으로 설정을 찾습니다
    if config is None:  # interrupt_on 에 없는 이름이면 멈추지 않습니다
        return False
    when = config.get("when")
    if when is None:  # 조건이 없으면 부를 때마다 멈춥니다
        return True
    request = SimpleNamespace(tool_call={"name": name, "args": args})  # when 함수가 받는 요청(모델이 보낸 도구 이름과 인자)
    return when(request)  # 조건이 있으면 그 결과를 따릅니다


async def main():
    """두 서버를 묶어 도구를 받고, 정책표대로 고른 결과를 출력합니다."""
    async with MCPAdapter(make_group()) as adapter:
        all_tools = await adapter.list_tools()  # 두 서버의 도구를 서버 이름이 붙은 LangChain 도구로 받습니다
    check_policy_names([tool.name for tool in all_tools])  # 정책표의 이름이 실제 도구에 모두 있는지 먼저 확인합니다
    tools = pick_tools(all_tools)
    names = [tool.name for tool in tools]

    print("권한 정책표")
    for row in POLICY:
        print(f"- {row['도구']} | {row['종류']} | {row['정책']} | {row['조건']}")

    print(f"\n서버가 내놓은 도구 {len(all_tools)}개 가운데 넘길 도구 {len(names)}개")
    for name in names:
        print("-", name)
    print("금지 도구가 넘길 도구에 없음:", not any(name in names for name in BLOCKED_NAMES))
    print("넘기지 않는 도구 수(금지와 표에 없는 도구):", len(all_tools) - len(names))

    middleware = approval_middleware(names)
    print("\n승인할 도구(interrupt_on)")
    for name, config in middleware.interrupt_on.items():
        print(f"- {name}: {'조건(when)이 참일 때만 멈춤' if config.get('when') else '부를 때마다 멈춤'}")

    alert_channel = os.environ["DISCORD_ALERT_CHANNEL_ID"]
    print("\n멈추는지 확인")
    cases = [("알림 채널로 보내기", SEND_TOOL, {"channel_id": alert_channel, "content": "오늘 읽을 글"}),
             ("공부 채널로 보내기", SEND_TOOL, {"channel_id": STUDY_CHANNEL_ID, "content": "오늘 읽을 글"}),
             ("읽을거리 저장", "assistant_add_article", {"story_id": 1}),
             ("읽을거리 삭제", "assistant_delete_article", {"story_id": 1}),
             ("읽음 표시", "assistant_update_article", {"story_id": 1, "status": "읽음"}),
             ("반응 달기", "discord_discord_add_reaction", {"channel_id": alert_channel, "message_id": "1", "emoji": "👀"})]
    for label, name, args in cases:
        print(f"- {label}({name}): {'멈춤(승인 후 실행)' if stops(middleware, name, args) else '바로 실행'}")

    print("\n이름 확인: interrupt_on 에 서버 이름이 빠진 이름을 넣으면")
    print("- 미들웨어가 add_article 로 설정을 찾은 결과:", middleware.interrupt_on.get("add_article"), "(없어서 멈추지 않고 그대로 실행됩니다)")
    try:
        check_policy_names([tool.name.removeprefix("assistant_") for tool in all_tools])  # 서버 이름이 빠진 도구 목록으로 검사해 봅니다
    except ValueError as error:
        print("- 내 코드의 이름 검사:", error)


asyncio.run(main())
