"""면접 롤플레잉 그래프: README 의 최종 선택한 그래프 구조도(A안 분류 허브 하나)를 StateGraph 로 잇습니다.

1단계: 분류 노드, 면접관 고르기 노드, 라우팅 함수 둘을 만들고 나머지 노드는 자리 표시로 둡니다.
2단계: 면접 질문 노드와 채점 노드를 만들고 채점 뒤 다음 질문으로 잇습니다.
3단계: 채점 뒤 5라운드 조건 분기, 결과 리포트 노드, 상황을 안내하는 chitchat 노드를 만듭니다.
"""

import os
from pathlib import Path
from typing import Annotated, TypedDict

from dotenv import dotenv_values
from langchain_core.messages import AIMessage
from langchain_typesafe import Choice, TypeSafeClassifier
from langchain_upstage import ChatUpstage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field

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
llm = ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1")  # 질문과 채점을 만드는 Solar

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

# 면접관마다 바뀌는 [역할]의 관점과 말투
PERSONAS = {
    "기술": "직무 지식과 문제 해결 과정을 깊게 묻는다. 차분하고 구체적인 말투로, 어떻게와 왜를 파고든다.",
    "인성": "가치관, 협업, 갈등 경험을 묻는다. 따뜻하고 부드러운 말투로, 경험 속 생각과 행동을 묻는다.",
    "압박": "답변의 허점과 전제를 파고들며 침착함을 본다. 짧고 단호한 말투로 몰아붙이되 인신공격은 하지 않는다.",
}
QUESTION_PROMPT = """[역할]
너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. {persona}

[배경]
- 회사: {company}
- 직무: {job}
- 지금 라운드: {round}/5
- 이미 한 질문: {asked}

[규칙]
- 질문은 하나만 하고 두 문장을 넘기지 않는다.
- {company} {job} 의 실제 업무와 기술에 맞춘 질문을 한다.
- 대화에 없는 경력이나 말을 지어내지 않는다.
- 이미 한 질문의 주제와 핵심 개념을 다시 쓰지 말고, 직무의 다른 역량(기술, 경험, 협업, 문제 해결 등)으로 넘어간다.
- 앞 질문의 꼬리 질문을 하지 않는다.
- 지원자는 신입이다. 지원자가 말하지 않은 경험을 전제하지 않는다.

[출력 형식]
질문 문장만 쓴다. 인사, 설명, 번호를 붙이지 않는다."""
GRADE_PROMPT = """너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. 아래 질문에 대한 지원자의 답변을 채점한다.

[점수 기준]
1: 답하지 못했다
2: 질문과 어긋나거나 근거가 없다
3: 답은 했지만 구체성이 부족하다
4: 구체적인 경험과 근거가 있다
5: 구체적이고 {job} 직무와 이어지며 결과까지 보인다

[질문]
{question}

[답변]
{answer}"""


class Grade(BaseModel):
    """답변 하나의 채점 결과입니다."""

    score: int = Field(ge=1, le=5, description="점수 기준에 따른 답변 점수(1~5)")
    good: str = Field(description="답변에서 잘한 점. 답변 속 표현을 짚어 한 문장으로. 잘한 점이 없으면 '없음'")
    improve: str = Field(description="답변에서 고칠 점. 답변 속 표현을 짚어 한 문장으로")


ROUNDS = 5  # 한 세션의 라운드 수
REPORT_PROMPT = """너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. {rounds}라운드 면접의 채점 결과를 보고 결과 리포트를 쓴다.

[규칙]
- 강점, 약점, 다음에 연습할 것은 각각 2~3개로 쓰고, 라운드를 하나씩 옮기지 말고 여러 라운드에 공통으로 보인 점을 묶는다.
- 강점은 4점 이상 라운드에서, 약점은 2점 이하 라운드에서 먼저 근거를 찾는다.
- 다음에 연습할 것은 점수가 낮은 라운드부터, 바로 할 수 있는 행동으로 쓴다.

[채점 결과]
{scores}"""
CHITCHAT_PROMPT = """너는 {company} {job} 신입 채용의 {interviewer} 면접관이다. 지원자가 면접 답변이 아닌 말을 했다.

[상황]
{situation}
- 지금 라운드: {round}/{rounds}, 지금까지 라운드 점수: {scores}

[규칙]
- 지원자의 말에 한두 문장으로 짧게 답하고 상황에 맞는 할 일을 안내한다.
- 라운드나 점수를 물으면 위 숫자로만 답한다.

[지원자의 말]
{text}"""


class Report(BaseModel):
    """결과 리포트의 글 부분입니다. 총점은 코드로 계산하므로 두지 않습니다."""

    strengths: list[str] = Field(description="여러 라운드에 공통으로 보인 강점 2~3개")
    weaknesses: list[str] = Field(description="여러 라운드에 공통으로 보인 약점 2~3개")
    next_practice: list[str] = Field(description="다음에 연습할 것 2~3개. 바로 할 수 있는 행동으로")


class State(TypedDict):
    """면접 세션 하나의 State 입니다. 회사, 직무, 면접관은 messages 와 따로 둡니다."""

    messages: Annotated[list, add_messages]  # 대화 메시지(쌓임)
    company: str  # 지원할 회사. 세션을 열 때 넣고 바꾸지 않습니다
    job: str  # 지원할 직무. 세션을 열 때 넣고 바꾸지 않습니다
    interviewer: str | None  # 기술, 인성, 압박. 고르기 전에는 None
    input_type: str | None  # classify_input 이 고른 이번 말의 유형
    jev_probs: dict | None  # 마지막으로 부른 Jev 의 선택지별 확률(결과 확인용)
    round: int  # 지금 라운드. ask_question 이 질문할 때 1 올립니다
    questions: list[str]  # 한 질문 목록
    scores: list[dict]  # 라운드마다 round, question, answer, score, good, improve
    report: dict | None  # 결과 리포트(총점, 라운드 점수, 강점, 약점, 다음에 연습할 것). 한 번 만들면 다시 씁니다


def last_ai_text(state):
    """직전 면접관(assistant) 말을 돌려줍니다. 없으면 '없음'."""
    for message in reversed(state["messages"][:-1]):
        if message.type == "ai":
            return message.content
    return "없음"


def is_finished(state):
    """5라운드 답변까지 채점됐으면 면접이 끝났습니다."""
    return len(state.get("scores", [])) >= ROUNDS


def score_list(state):
    """라운드 점수 목록입니다."""
    return [record["score"] for record in state.get("scores", [])]


def report_text(report):
    """저장된 리포트를 화면에 보일 글로 바꿉니다."""
    def bullets(items):
        return "\n".join(f"- {item}" for item in items)
    return (f"[결과 리포트] 총점 {report['total']}/{ROUNDS * 5} (라운드 점수 {'·'.join(map(str, report['round_scores']))})\n\n"
            f"강점\n{bullets(report['strengths'])}\n\n약점\n{bullets(report['weaknesses'])}\n\n"
            f"다음에 연습할 것\n{bullets(report['next_practice'])}")  # 칸 사이를 빈 줄로 띄워 마크다운 목록이 앞뒤 글과 섞이지 않게 합니다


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


def ask_question(state):
    """면접관의 관점과 말투로 회사와 직무에 맞는 질문 하나를 만들고 라운드를 1 올립니다."""
    round_no = state.get("round", 0) + 1
    asked = state.get("questions", [])
    prompt = QUESTION_PROMPT.format(company=state["company"], job=state["job"], interviewer=state["interviewer"],
                                    persona=PERSONAS[state["interviewer"]], round=round_no,
                                    asked=" / ".join(asked) or "없음")
    question = llm.invoke(prompt).content.strip()
    return {"round": round_no, "questions": asked + [question],
            "messages": [AIMessage(f"[라운드 {round_no}/5] {question}")]}


def grade_answer(state):
    """직전 질문과 내 답변을 Solar 구조화 출력으로 채점해 scores 에 더합니다."""
    question, answer = state["questions"][-1], state["messages"][-1].content
    grade = llm.with_structured_output(Grade).invoke(
        GRADE_PROMPT.format(company=state["company"], job=state["job"], interviewer=state["interviewer"],
                            question=question, answer=answer))
    record = {"round": state["round"], "question": question, "answer": answer, **grade.model_dump()}
    reply = f"점수 {grade.score}/5\n- 잘한 점: {grade.good}\n- 고칠 점: {grade.improve}"
    return {"scores": state.get("scores", []) + [record], "messages": [AIMessage(reply)]}


def make_report(state):
    """5라운드 전이면 지금까지 점수만, 끝났으면 저장된 리포트나 새로 만든 리포트를 보여 줍니다."""
    scores = score_list(state)
    if not is_finished(state):
        reply = (f"지금까지 라운드 점수 {scores or '없음'}, 합계 {sum(scores)}점입니다. "
                 f"결과 리포트는 {ROUNDS}라운드가 끝나면 드립니다.")
        return {"messages": [AIMessage(reply)]}
    if state.get("report"):
        reply = report_text(state["report"]) + "\n\n면접이 끝났습니다. 새로 연습하려면 새 세션을 열어 주세요."
        return {"messages": [AIMessage(reply)]}
    lines = "\n".join(f"- 라운드 {r['round']} ({r['score']}점) 질문: {r['question']}\n  잘한 점: {r['good']}\n  고칠 점: {r['improve']}"
                      for r in state["scores"])
    written = llm.with_structured_output(Report).invoke(
        REPORT_PROMPT.format(company=state["company"], job=state["job"], interviewer=state["interviewer"],
                             rounds=ROUNDS, scores=lines))
    report = {"total": sum(scores), "round_scores": scores, **written.model_dump()}
    return {"report": report, "messages": [AIMessage(report_text(report))]}


def chitchat(state):
    """면접 답변이 아닌 말에 짧게 답하고, 코드로 정한 상황에 맞춰 할 일을 안내합니다."""
    if not state.get("interviewer"):
        situation = "- 면접관을 아직 고르지 않았다. 기술, 인성, 압박 가운데 고르라고 안내한다."
    elif state.get("input_type") == "면접관 고르기":
        situation = "- 지원자가 면접관을 바꾸려 한다. 이 세션에서는 바꿀 수 없으니 다른 면접관으로 하려면 새 세션을 열라고 안내한다."
    elif is_finished(state):
        situation = "- 면접이 끝났다. 결과 리포트를 다시 보려면 '결과 보여 줘', 새로 연습하려면 새 세션을 열라고 안내한다."
    else:
        situation = "- 면접이 진행 중이다. 지금 질문에 답해 달라고 안내한다."
    reply = llm.invoke(CHITCHAT_PROMPT.format(
        company=state["company"], job=state["job"], interviewer=state.get("interviewer") or "아직 정하지 않은",
        situation=situation, round=state.get("round", 0), rounds=ROUNDS, scores=score_list(state) or "없음",
        text=state["messages"][-1].content)).content.strip()
    if state.get("interviewer") and not is_finished(state) and state.get("questions"):
        reply += f"\n\n[라운드 {state['round']}/{ROUNDS}] {state['questions'][-1]}"  # 진행 중이면 지금 질문을 다시 보입니다
    return {"messages": [AIMessage(reply)]}


# ── 라우팅 함수 ──────────────────────────────────────
def route_by_type(state):
    """고른 유형과 State(면접관이 있는지, 5라운드가 끝났는지)를 함께 보고 갈 노드를 정합니다."""
    kind = state["input_type"]
    if not state.get("interviewer"):
        return "select_interviewer" if kind == "면접관 고르기" else "chitchat"
    if is_finished(state):  # 끝난 뒤의 답변과 결과 요청은 저장된 리포트로, 그 밖의 말은 안내로
        return "make_report" if kind in ("답변", "결과 요청") else "chitchat"
    return {"면접관 고르기": "chitchat",  # 세션 안에서 면접관을 바꾸지 않으므로 안내로 보냅니다
            "답변": "grade_answer",
            "결과 요청": "make_report",
            "잡담·기타": "chitchat"}[kind]


def route_after_grade(state):
    """5라운드 답변까지 채점했으면 결과 리포트로, 아니면 다음 질문으로 보냅니다."""
    return "make_report" if is_finished(state) else "ask_question"


def route_after_select(state):
    """면접관을 골랐으면 첫 질문으로, 정하지 않았으면 이번 실행을 끝냅니다."""
    return "ask_question" if state.get("interviewer") else END


# ── 그래프 ────────────────────────────────────────────
def build_graph(checkpointer=None):
    """README 의 최종 선택한 그래프 구조도대로 노드와 엣지를 이어 compile 한 그래프를 돌려줍니다. 체크포인터를 주면 thread_id 마다 State 를 저장합니다."""
    graph = StateGraph(State)
    graph.add_node("classify_input", classify_input)
    graph.add_node("select_interviewer", select_interviewer)
    graph.add_node("ask_question", ask_question)
    graph.add_node("grade_answer", grade_answer)
    graph.add_node("make_report", make_report)
    graph.add_node("chitchat", chitchat)

    graph.add_edge(START, "classify_input")
    graph.add_conditional_edges("classify_input", route_by_type,
                                ["select_interviewer", "grade_answer", "make_report", "chitchat"])
    graph.add_conditional_edges("select_interviewer", route_after_select, ["ask_question", END])
    graph.add_conditional_edges("grade_answer", route_after_grade, ["ask_question", "make_report"])
    for name in ("ask_question", "make_report", "chitchat"):
        graph.add_edge(name, END)
    return graph.compile(checkpointer=checkpointer)
