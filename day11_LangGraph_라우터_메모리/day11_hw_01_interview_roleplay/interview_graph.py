"""면접 롤플레잉 그래프: README 의 최종 선택한 그래프 구조도(A안 분류 허브 하나)를 StateGraph 로 잇습니다.

1단계: 분류 노드, 면접관 고르기 노드, 라우팅 함수 둘을 만들고 나머지 노드는 자리 표시로 둡니다.
"""

import os
from pathlib import Path
from typing import Annotated, TypedDict

from dotenv import dotenv_values
from langchain_core.messages import AIMessage
from langchain_typesafe import Choice, TypeSafeClassifier
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

HERE = Path(__file__).resolve().parent  # 이 과제 폴더. 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다


def load_env():
    """이 폴더에서 위로 올라가며 저장소 맨 위(.env 와 pyproject.toml 이 함께 있는 폴더)의 .env 를 읽어 환경 변수로 둡니다."""
    folders = [HERE, *HERE.parents]
    tops = [folder for folder in folders if (folder / ".env").is_file() and (folder / "pyproject.toml").is_file()]
    nearest = [folder for folder in folders if (folder / ".env").is_file()]
    for folder in (tops or nearest)[:1]:
        for key, value in dotenv_values(folder / ".env").items():
            if value:
                os.environ[key] = value


load_env()
jev = TypeSafeClassifier(model="jev", api_key=os.getenv("TIMELY_API_KEY"), base_url="https://api.timelyrouter.ai")

# README 의 1단계 유형 목록(유형 이름: 정의)
INPUT_TYPES = {
    "면접관 고르기": "기술, 인성, 압박 가운데 어떤 면접관과 면접할지 고르거나, 원하는 질문 성격이나 말투(기술 위주로, 세게 등)를 말하거나, 면접을 시작하자는 말",
    "답변": "면접관의 질문에 대한 대답. '잘 모르겠습니다'처럼 짧거나 모른다고 하는 대답도 포함",
    "결과 요청": "점수, 총점, 결과 리포트, 지금까지의 평가를 보여 달라는 말",
    "잡담·기타": "면접과 관계없는 말이나 위 세 유형에 들지 않는 말",
}
NOT_CHOSEN = "정하지 않음"
INTERVIEWERS = {
    "기술": "직무 지식과 문제 해결 경험을 깊게 묻는 기술 면접관",
    "인성": "가치관, 협업, 갈등 경험을 묻는 인성 면접관",
    "압박": "답변의 허점을 몰아붙이며 침착함을 보는 압박 면접관",
    NOT_CHOSEN: "기술, 인성, 압박 가운데 어느 면접관인지 말하지 않았거나 알 수 없는 말",
}
INPUT_TYPE_CHOICE = Choice(instructions="면접 롤플레잉 앱에서 지원자가 한 이번 말은 어떤 유형인가?", criteria=INPUT_TYPES)
INTERVIEWER_CHOICE = Choice(instructions="지원자가 이번 말로 고른 면접관은 누구인가?", criteria=INTERVIEWERS)


class State(TypedDict):
    """면접 세션 하나의 State 입니다. 회사, 직무, 면접관은 messages 와 따로 둡니다."""

    messages: Annotated[list, add_messages]  # 대화 메시지(쌓임)
    company: str  # 지원할 회사. 세션을 열 때 넣고 바꾸지 않습니다
    job: str  # 지원할 직무. 세션을 열 때 넣고 바꾸지 않습니다
    interviewer: str | None  # 기술, 인성, 압박. 고르기 전에는 None
    input_type: str | None  # classify_input 이 고른 이번 말의 유형
    jev_probs: dict | None  # 마지막으로 부른 Jev 의 선택지별 확률(결과 확인용)


def last_ai_text(state):
    """직전 면접관(assistant) 말을 돌려줍니다. 없으면 '없음'."""
    for message in reversed(state["messages"][:-1]):
        if message.type == "ai":
            return message.content
    return "없음"


# ── 노드 ──────────────────────────────────────────────
def classify_input(state):
    """직전 면접관 말과 이번 말을 Jev 에 넘겨 이번 말의 유형을 고릅니다."""
    text = f"직전 면접관 말: {last_ai_text(state)}\n이번 말: {state['messages'][-1].content}"
    answer = jev.invoke({"state": text, "questions": {"input_type": INPUT_TYPE_CHOICE}}).choices["input_type"]
    return {"input_type": answer.choice, "jev_probs": answer.probabilities}


def select_interviewer(state):
    """이번 말에서 면접관을 Jev 로 고릅니다. 정하지 않았으면 고르라고 안내하고 면접관은 비워 둡니다."""
    answer = jev.invoke({"state": state["messages"][-1].content,
                         "questions": {"interviewer": INTERVIEWER_CHOICE}}).choices["interviewer"]
    if answer.choice == NOT_CHOSEN:
        reply = "기술, 인성, 압박 면접관 가운데 누구와 면접할지 골라 주세요."
        return {"jev_probs": answer.probabilities, "messages": [AIMessage(reply)]}
    reply = f"{answer.choice} 면접관으로 {state['company']} {state['job']} 면접을 시작합니다."
    return {"interviewer": answer.choice, "jev_probs": answer.probabilities, "messages": [AIMessage(reply)]}


def placeholder(name):
    """아직 만들지 않은 노드 자리에 둘 노드를 만듭니다. 노드 이름만 메시지로 남깁니다."""
    def node(state):
        return {"messages": [AIMessage(f"(자리 표시) {name}")]}
    return node


# ── 라우팅 함수 ──────────────────────────────────────
def route_by_type(state):
    """고른 유형과 면접관이 있는지를 함께 보고 갈 노드를 정합니다. 5라운드 확인은 3단계에서 더합니다."""
    kind = state["input_type"]
    if not state.get("interviewer"):
        return "select_interviewer" if kind == "면접관 고르기" else "chitchat"
    return {"면접관 고르기": "chitchat",  # 세션 안에서 면접관을 바꾸지 않으므로 안내로 보냅니다
            "답변": "grade_answer",
            "결과 요청": "make_report",
            "잡담·기타": "chitchat"}[kind]


def route_after_select(state):
    """면접관을 골랐으면 첫 질문으로, 정하지 않았으면 이번 실행을 끝냅니다."""
    return "ask_question" if state.get("interviewer") else END


# ── 그래프 ────────────────────────────────────────────
def build_graph():
    """README 의 최종 선택한 그래프 구조도대로 노드와 엣지를 이어 compile 한 그래프를 돌려줍니다."""
    graph = StateGraph(State)
    graph.add_node("classify_input", classify_input)
    graph.add_node("select_interviewer", select_interviewer)
    for name in ("ask_question", "grade_answer", "make_report", "chitchat"):
        graph.add_node(name, placeholder(name))

    graph.add_edge(START, "classify_input")
    graph.add_conditional_edges("classify_input", route_by_type,
                                ["select_interviewer", "grade_answer", "make_report", "chitchat"])
    graph.add_conditional_edges("select_interviewer", route_after_select, ["ask_question", END])
    for name in ("ask_question", "grade_answer", "make_report", "chitchat"):  # 2, 3단계에서 grade_answer 뒤 분기를 더합니다
        graph.add_edge(name, END)
    return graph.compile()
