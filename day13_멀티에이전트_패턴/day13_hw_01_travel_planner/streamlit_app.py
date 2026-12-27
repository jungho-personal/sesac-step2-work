"""Streamlit 대화 화면 기본 예시: Solar 가 여행 계획 도우미로 대화합니다. 5단계에서 답을 만드는 자리에 3단계 수퍼바이저를 연결합니다.

이 폴더에서 실행합니다: uv run python -m streamlit run streamlit_app.py
"""

import os
import sqlite3
import uuid
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values
from langchain_upstage import ChatUpstage
from langgraph.checkpoint.sqlite import SqliteSaver

HERE = Path(__file__).resolve().parent  # 이 과제 폴더. 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다


def load_env():
    """이 폴더에서 위로 올라가며 .env 와 pyproject.toml 이 함께 있는 저장소 맨 위 폴더를 찾아 그 .env 를 환경 변수로 둡니다. 없으면 가장 가까운 위쪽 .env 를 읽습니다."""
    folders = [HERE, *HERE.parents]  # 이 폴더부터 맨 위 폴더까지
    tops = [folder for folder in folders if (folder / ".env").is_file() and (folder / "pyproject.toml").is_file()]  # 저장소 맨 위
    nearest = [folder for folder in folders if (folder / ".env").is_file()]  # 맨 위를 못 찾으면 가장 가까운 위쪽 .env
    for folder in (tops or nearest)[:1]:  # 찾은 폴더 하나의 .env 만 읽습니다
        for key, value in dotenv_values(folder / ".env").items():  # 키 이름과 값(UPSTAGE_API_KEY 등)
            if value:  # 빈 값은 쓰지 않습니다
                os.environ[key] = value


load_env()

SYSTEM_PROMPT = "너는 여행 계획 도우미다. 한국어 두세 문장으로 답한다."


@st.cache_resource  # 앱이 켜져 있는 동안 한 번만 실행해 모델을 다시 만들지 않습니다
def load_llm():
    """대화에 쓸 Solar 모델을 만듭니다."""
    return ChatUpstage(model="solar-mini-4-5",                # 답을 만들 채팅 모델 이름
                       base_url="https://api.upstage.ai/v1",  # 수업에서 쓰는 주소
                       api_key=os.getenv("UPSTAGE_API_KEY"),  # 저장소 맨 위 .env 에서 읽은 키
                       temperature=0)                         # 같은 질문에 되도록 같은 답을 냅니다


SPECIALIST_NAMES = {"ask_weather_specialist": "날씨", "ask_budget_specialist": "환율과 예산",
                    "ask_place_specialist": "여행지", "ask_itinerary_specialist": "일정표"}  # 화면에 보일 이름


@st.cache_resource
def load_checkpointer():
    """대화를 checkpoint.db 에 저장하는 체크포인터를 만듭니다."""
    return SqliteSaver(sqlite3.connect(HERE / "checkpoint.db", check_same_thread=False))  # 화면을 다시 그리는 스레드에서도 씁니다


def make_reply(question):
    """새로 들어온 말을 수퍼바이저에 보내고 (답, 이번에 부른 스페셜리스트 목록)을 돌려줍니다. 앞 대화는 thread_id 로 이어집니다."""
    from supervisor import RECURSION_LIMIT, make_supervisor  # 키가 있는지 확인한 다음에 모델을 만듭니다

    config = {"configurable": {"thread_id": st.session_state.thread_id}, "recursion_limit": RECURSION_LIMIT}
    messages = make_supervisor(load_checkpointer()).invoke({"messages": [("user", question)]}, config)["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")  # 이번 질문부터 봅니다
    answers = {m.tool_call_id: m.content for m in messages[start:] if m.type == "tool"}
    steps = [{"name": SPECIALIST_NAMES[call["name"]], "args": call["args"], "answer": answers[call["id"]]}
             for m in messages[start:] if m.type == "ai" for call in m.tool_calls]
    return messages[-1].content, steps


def show_text(text):
    """마크다운에서도 줄바꿈이 그대로 보이고, 물결표(~) 두 개가 취소선이 되지 않게 해서 보여 줍니다."""
    st.markdown(text.replace("~", "\\~").replace("\n", "  \n"))


def show_steps(steps):
    """답 아래에 이번에 부른 스페셜리스트를 순서대로 접어 둡니다."""
    order = " → ".join(step["name"] for step in steps) or "없음"
    with st.expander(f"부른 스페셜리스트: {order}"):
        for number, step in enumerate(steps, 1):
            st.markdown(f"**{number}. {step['name']}**")
            st.caption("맡긴 값")
            st.json(step["args"], expanded=False)
            st.caption("받은 답")
            st.text(step["answer"])


st.set_page_config(page_title="여행 계획 도우미",          # 브라우저 탭에 보이는 제목
                   page_icon=":material/travel_explore:")  # 브라우저 탭에 보이는 아이콘
st.title("여행 계획 도우미")  # 화면 맨 위 제목
st.caption("날씨 예보, 환율, 여행 안내를 확인해 일정을 짭니다. 만든 일정은 이어서 고칠 수 있습니다. 영업일과 실제 요금은 따로 확인합니다.")

if not os.getenv("UPSTAGE_API_KEY"):  # 값을 화면에 보이지 않고 있는지만 확인합니다
    st.warning("저장소 맨 위 .env 에 UPSTAGE_API_KEY 를 적고 앱을 다시 켭니다.")
    st.stop()

if st.sidebar.button("새 대화") or "thread_id" not in st.session_state:  # 처음 열 때도 새 대화로 시작합니다
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.messages = []

if "messages" not in st.session_state:  # 처음 열 때만 빈 대화 기록을 만듭니다
    st.session_state.messages = []  # 대화 기록. role 은 user 또는 assistant 입니다

with st.chat_message("assistant"):  # 말풍선을 쓰는 쪽. assistant 는 도우미, user 는 나입니다
    st.markdown("여행할 도시, 날짜, 예산을 말하면 일정을 짜 드립니다.")

for message in st.session_state.messages:  # 화면이 다시 그려질 때 지난 대화를 다시 보입니다
    with st.chat_message(message["role"]):
        show_text(message["content"])
        if message["role"] == "assistant":
            show_steps(message["steps"])

question = st.chat_input("예: 이번 주 금요일부터 2박 3일 도쿄 여행 일정 짜 줘")  # 입력 칸에 흐리게 보이는 안내 글
if question:
    st.session_state.messages.append({"role": "user", "content": question})  # 내 말을 대화 기록에 더합니다
    with st.chat_message("user"):
        st.markdown(question)  # 내 말 말풍선
    with st.chat_message("assistant"):
        with st.spinner("답을 만들고 있습니다"):  # 답을 기다리는 동안 도는 표시
            reply, steps = make_reply(question)
        show_text(reply)  # 답 말풍선
        show_steps(steps)
    st.session_state.messages.append({"role": "assistant", "content": reply, "steps": steps})  # 답도 기록에 더해 다음 화면에 다시 보입니다
