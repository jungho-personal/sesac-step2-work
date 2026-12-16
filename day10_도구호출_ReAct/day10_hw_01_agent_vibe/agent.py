"""4단계: 1~3단계 도구와 Solar 를 create_agent 로 묶은 일정과 공부 도우미 에이전트입니다.

확인(할 일은 임시 DB 에 저장합니다): uv run python agent.py
"""

from datetime import date, timedelta

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, dynamic_prompt
from langchain_upstage import ChatUpstage

from day_tools import days_until, find_special_days
from settings import HERE, load_env
from todo_tools import add_todo, list_todos
from youtube_tools import get_video_details, search_videos

load_env()

SYSTEM_PROMPT = """[역할]
너는 취업 준비생의 일정과 공부를 돕는 도우미다.

[규칙]
- 날짜, 할 일, 영상은 도구로 확인한 것만 답한다. 도구 결과에 없는 날짜, 숫자, 영상, 주소는 지어내지 않는다.
- 남은 날은 직접 계산하지 않고 days_until 로 센다.
- 사용자가 날짜를 말하지 않은 할 일은 날짜를 추측하지 않고 언제 할지 묻는다.
- 할 일의 내용과 날짜를 알면 되묻지 않고 등록한다. 내용에는 "등록해 줘" 같은 부탁하는 말을 넣지 않는다.
- 도구가 찾지 못했다고 하면 그대로 알리고, 같은 요청을 되풀이하지 않는다.
- 일정, 할 일, 영상과 관계없는 인사나 질문에는 도구를 쓰지 않는다.

[출력 형식]
- 한국어로 두세 문장으로 짧게 답한다. 여러 건이면 목록으로 쓴다.
- 날짜는 YYYY-MM-DD 로, 영상은 제목과 주소를 함께 쓴다.
"""
WEEKDAYS = "월화수목금토일"


def make_calendar(today):
    """오늘 날짜와 이번 주부터 3주의 날짜와 요일을 글로 만듭니다."""
    monday = today - timedelta(days=today.weekday())
    lines = [f"오늘은 {today} {WEEKDAYS[today.weekday()]}요일이다."]
    for week, name in enumerate(("이번 주", "다음 주", "다다음 주")):
        days = [monday + timedelta(days=week * 7 + i) for i in range(7)]
        lines.append(f"{name}: " + ", ".join(f"{day}({WEEKDAYS[day.weekday()]})" for day in days))
    return "\n".join(lines)


@dynamic_prompt  # 모델을 부를 때마다 실행되어, 켜 둔 채 자정이 지나도 오늘 날짜가 맞습니다
def today_prompt(request):
    return f"{SYSTEM_PROMPT}\n[오늘]\n{make_calendar(date.today())}"


def build_agent(run_limit=10):
    """도구 6개를 쓰는 에이전트를 만듭니다. 질문 하나에 모델을 run_limit 번까지만 부릅니다."""
    return create_agent(
        ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1", temperature=0),
        [find_special_days, days_until, add_todo, list_todos, search_videos, get_video_details],
        middleware=[today_prompt, ModelCallLimitMiddleware(run_limit=run_limit)],
    )


def ask(agent, question, history=()):
    """앞 대화에 질문을 더해 에이전트에 넘기고, 돌아온 메시지 목록 전체를 돌려줍니다."""
    return agent.invoke({"messages": [*history, ("user", question)]})["messages"]


def show_messages(messages):
    """메시지를 하나씩 종류, 도구 이름과 인자, 내용으로 적은 글을 돌려줍니다."""
    lines = []
    for message in messages:
        if message.type == "human":
            lines.append(f"질문: {message.content}")
        elif message.type == "tool":
            lines.append(f"관찰({message.name}): {message.content}")
        elif message.tool_calls:
            lines += [f"도구 요청: {call['name']} {call['args']}" for call in message.tool_calls]
        else:
            lines.append(f"답: {message.content}")
    return "\n".join(lines)


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    import todo_tools

    holiday = "이번 달 공휴일이 언제고, 그날까지 며칠 남았어?"
    runs = [(holiday, 10)]
    for question in ("다음 주 화요일에 스터디 등록해 줘", "다음 주 금요일에 모의 면접 등록해 줘", "이력서 사진 찍기 할 일로 등록해 줘"):
        runs += [(question, 10)] * 2
    runs.append((holiday, 1))

    blocks = [make_calendar(date.today())]
    for question, limit in runs:
        with tempfile.TemporaryDirectory() as folder:  # 질문마다 빈 임시 DB 에서 시작합니다
            todo_tools.DB_PATH = Path(folder) / "todos.db"
            messages = ask(build_agent(limit), question)
        blocks.append(f"(모델 호출 한도 {limit})\n{show_messages(messages)}")
    result = "\n\n".join(blocks)
    print(result)
    (HERE / "outputs" / "step4_agent.txt").write_text(result, encoding="utf-8")
