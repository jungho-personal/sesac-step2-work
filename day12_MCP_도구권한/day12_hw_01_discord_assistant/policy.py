"""권한 정책표와, 그 표대로 넘길 도구와 승인할 도구를 뽑는 함수입니다. README 의 "3단계 권한 정책표"와 같은 행을 적습니다.

- 금지 도구와 표에 없는 도구는 에이전트에 넘기지 않습니다(pick_tools).
- 승인 후 실행 도구는 승인 미들웨어의 interrupt_on 에 넣어 사람이 승인한 뒤에만 실행합니다(make_interrupt_on).
- 조건이 있는 도구(디스코드 메시지 보내기)는 interrupt_on 에 when 함수와 함께 넣어, 알림 채널이 아닐 때만 멈춥니다.
도구 이름은 ClientGroup 으로 묶은 뒤의 이름(서버 이름_도구 이름)입니다.
"""

import os

from langchain.agents.middleware import HumanInTheLoopMiddleware

POLICY = [  # 행마다 도구, 종류, 정책, 조건(인자에 따라 정책이 달라질 때만, 없으면 "")
    {"도구": "assistant_search_stories", "종류": "조회", "정책": "바로 실행", "조건": ""},
    {"도구": "assistant_read_article", "종류": "조회", "정책": "바로 실행", "조건": ""},
    {"도구": "assistant_list_articles", "종류": "조회", "정책": "바로 실행", "조건": ""},
    {"도구": "assistant_add_article", "종류": "쓰기", "정책": "승인 후 실행", "조건": ""},
    {"도구": "assistant_update_article", "종류": "쓰기", "정책": "바로 실행", "조건": ""},
    {"도구": "assistant_delete_article", "종류": "쓰기", "정책": "승인 후 실행", "조건": ""},
    {"도구": "discord_discord_list_guilds", "종류": "조회", "정책": "바로 실행", "조건": ""},
    {"도구": "discord_discord_list_channels", "종류": "조회", "정책": "바로 실행", "조건": ""},
    {"도구": "discord_discord_read_messages", "종류": "조회", "정책": "바로 실행", "조건": ""},
    {"도구": "discord_discord_send_message", "종류": "쓰기", "정책": "바로 실행", "조건": "알림 채널만. 다른 채널이면 승인 후 실행"},
    {"도구": "discord_discord_add_reaction", "종류": "쓰기", "정책": "바로 실행", "조건": ""},
    {"도구": "discord_discord_delete_message", "종류": "쓰기", "정책": "금지", "조건": ""},
    {"도구": "discord_discord_bulk_delete_messages", "종류": "쓰기", "정책": "금지", "조건": ""},
    {"도구": "discord_discord_remove_reactions", "종류": "쓰기", "정책": "금지", "조건": ""},
    {"도구": "discord_discord_edit_embed", "종류": "쓰기", "정책": "금지", "조건": ""},
]
SEND_TOOL = "discord_discord_send_message"  # 조건이 있는 도구: 알림 채널만 바로 실행합니다
DECISIONS = {"allowed_decisions": ["approve", "reject"]}  # 멈춘 도구에 고를 수 있는 결정(승인, 거절)
APPROVAL_NOTE = "권한 정책표에서 승인 후 실행인 요청이라 실행 전에 승인이 필요합니다"  # 멈출 때 사람에게 보여 주는 안내의 앞 문장
REJECTED = "사용자가 승인하지 않아 실행하지 않았습니다."  # 거절할 때 도구 결과 자리에 넣는 문장

ALLOWED_NAMES = [row["도구"] for row in POLICY if row["정책"] != "금지"]  # 에이전트에 넘길 도구 이름
APPROVAL_NAMES = [row["도구"] for row in POLICY if row["정책"] == "승인 후 실행"]  # 부를 때마다 멈출 도구 이름
BLOCKED_NAMES = [row["도구"] for row in POLICY if row["정책"] == "금지"]  # 넘기지 않을 도구 이름


def pick_tools(all_tools):
    """묶은 도구 가운데 정책표에서 금지가 아닌 도구만 돌려줍니다. 표에 없는 도구도 넘기지 않습니다."""
    return [tool for tool in all_tools if tool.name in ALLOWED_NAMES]


def outside_alert_channel(request):
    """메시지 보내기 요청이 알림 채널이 아닌 곳으로 가는지 봅니다. 참이면 멈추고, 거짓(알림 채널)이면 바로 실행합니다."""
    alert_channel = os.environ["DISCORD_ALERT_CHANNEL_ID"]  # 저장소 맨 위 .env 에 적은 알림 채널 id
    return str(request.tool_call["args"].get("channel_id")) != alert_channel  # 모델이 보낸 인자의 채널 id 와 비교합니다


def check_policy_names(all_tool_names):
    """정책표에서 쓰기로 한 도구 이름이 서버가 내놓은 도구에 모두 있는지 확인합니다.

    interrupt_on 의 이름이 실제 도구 이름과 한 글자라도 다르면(서버 이름을 빼먹는 등) 승인 미들웨어는 오류 없이 그 줄을 무시해
    승인 없이 실행합니다. 그래서 그래프를 만들기 전에 이름부터 확인합니다.
    """
    missing = [name for name in ALLOWED_NAMES if name not in all_tool_names]
    if missing:
        raise ValueError(f"정책표의 도구 이름이 서버가 내놓은 도구에 없습니다: {missing}")


def make_interrupt_on(tool_names):
    """승인 미들웨어에 넘길 interrupt_on 을 만듭니다. tool_names(그 에이전트에 넘긴 도구 이름들)에 있는 도구만 담습니다."""
    interrupt_on = {name: dict(DECISIONS) for name in APPROVAL_NAMES}  # 부를 때마다 멈춥니다
    interrupt_on[SEND_TOOL] = {**DECISIONS, "when": outside_alert_channel}  # when 이 참일 때만 멈춥니다
    return {name: config for name, config in interrupt_on.items() if name in tool_names}


def approval_middleware(tool_names):
    """정책표대로 멈추는 승인 미들웨어를 만듭니다."""
    return HumanInTheLoopMiddleware(interrupt_on=make_interrupt_on(tool_names), description_prefix=APPROVAL_NOTE)
