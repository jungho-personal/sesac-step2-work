"""Streamlit 대화 화면 기본 예시: Solar 가 미니 비서로 대화합니다. 5단계에서 답을 만드는 자리에 4단계 그래프를 연결하고, 승인과 거절 버튼을 둡니다.

이 폴더에서 실행합니다: uv run python -m streamlit run streamlit_app.py
"""

import asyncio
import os
import uuid
from pathlib import Path

import aiosqlite
import streamlit as st
from dotenv import dotenv_values
from langchain.mcp import MCPAdapter
from langchain_core.messages import HumanMessage
from langchain_upstage import ChatUpstage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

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

SYSTEM_PROMPT = "너는 스터디 디스코드 서버와 내 할 일을 돕는 미니 비서다. 한국어 두세 문장으로 답한다."


@st.cache_resource  # 앱이 켜져 있는 동안 한 번만 실행해 모델을 다시 만들지 않습니다
def load_llm():
    """대화에 쓸 Solar 모델을 만듭니다."""
    return ChatUpstage(model="solar-mini-4-5",                # 답을 만들 채팅 모델 이름
                       base_url="https://api.upstage.ai/v1")  # 수업에서 쓰는 주소


CHECKPOINT_DB = HERE / "checkpoint.db"  # 체크포인터가 대화와 멈춘 상태를 저장하는 파일. 화면을 다시 그려도 여기서 이어 갑니다


async def run_graph(graph_input, thread_id):
    """MCP 서버 둘과 체크포인터를 열어 그래프를 한 번 실행하고, 마지막 답 글과 승인을 기다리는 도구 요청 목록을 돌려줍니다."""
    from graph import RECURSION_LIMIT, build_graph  # .env 를 읽은 뒤에 가져옵니다(가져올 때 키를 씁니다)
    from mcp_group import make_group

    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}  # thread_id 가 같으면 앞 대화에 이어집니다
    async with aiosqlite.connect(CHECKPOINT_DB) as conn, MCPAdapter(make_group()) as adapter:
        graph = build_graph(await adapter.list_tools(), AsyncSqliteSaver(conn))
        result = await graph.ainvoke(graph_input, config)
    waiting = [request for item in result.get("__interrupt__", []) for request in item.value["action_requests"]]  # 멈췄으면 도구 이름과 인자
    return result["messages"][-1].content, waiting


def make_reply(graph_input):
    """새 말({"messages": [...]}) 또는 승인 결정(Command)을 그래프에 넣어 비서의 답과 승인을 기다리는 도구 요청을 돌려줍니다."""
    return asyncio.run(run_graph(graph_input, st.session_state.thread_id))  # 비동기 그래프를 한 번 실행하고 끝날 때까지 기다립니다


def show_reply(reply, waiting):
    """그래프가 멈췄으면 기다리는 요청을 기억해 두고, 끝났으면 답을 대화 기록에 더한 뒤 화면을 다시 그립니다."""
    st.session_state.pending = waiting
    if not waiting:
        st.session_state.messages.append({"role": "assistant", "content": reply})
    st.rerun()


st.set_page_config(page_title="디스코드 미니 비서",          # 브라우저 탭에 보이는 제목
                   page_icon=":material/forum:")          # 브라우저 탭에 보이는 아이콘
st.title("디스코드 미니 비서")  # 화면 맨 위 제목
st.caption("Hacker News 글을 찾아 읽을거리로 정리하고, 오늘 읽을 글을 알림 채널로 보내고, 원문을 번역해 요약합니다.")

if not os.getenv("UPSTAGE_API_KEY"):  # 값을 화면에 보이지 않고 있는지만 확인합니다
    st.warning("저장소 맨 위 .env 에 UPSTAGE_API_KEY 를 적고 앱을 다시 켭니다.")
    st.stop()
later = [name for name in ("TIMELY_API_KEY", "DATA_GO_KR_KEY", "YOUTUBE_API_KEY", "DISCORD_TOKEN", "DISCORD_ALERT_CHANNEL_ID") if not os.getenv(name)]  # 그래프와 MCP 서버를 연결하면 쓰는 키
if later:
    st.info(f"저장소 맨 위 .env 에 아직 {', '.join(later)} 가 없습니다. 준비 절과 2단계를 마치면 적습니다.")

if "messages" not in st.session_state:  # 처음 열 때만 빈 대화 기록을 만듭니다
    st.session_state.messages = []  # 대화 기록. role 은 user 또는 assistant 입니다
    st.session_state.thread_id = uuid.uuid4().hex[:8]  # 이 대화의 id. 그래프가 이 id 로 앞 대화와 멈춘 상태를 찾습니다
    st.session_state.pending = []  # 승인을 기다리는 도구 요청(도구 이름과 인자)

with st.sidebar:
    if st.button("새 대화", icon=":material/add:"):  # 새 thread_id 로 바꿔 앞 대화와 끊습니다
        st.session_state.messages = []
        st.session_state.thread_id = uuid.uuid4().hex[:8]
        st.session_state.pending = []
        st.rerun()
    st.caption(f"대화 id: {st.session_state.thread_id}")

with st.chat_message("assistant"):  # 말풍선을 쓰는 쪽. assistant 는 비서, user 는 나입니다
    st.markdown("Hacker News 글 찾기와 저장, 오늘 읽을 글 추천, 글 요약, 디스코드 채널에 대해 말로 부탁합니다.")

for message in st.session_state.messages:  # 화면이 다시 그려질 때 지난 대화를 다시 보입니다
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if st.session_state.pending:  # 그래프가 승인 후 실행 도구 앞에서 멈춰 있습니다
    from graph import approve, reject

    count = len(st.session_state.pending)
    with st.chat_message("assistant"):
        st.markdown("실행 전에 승인이 필요한 요청입니다.")
        for request in st.session_state.pending:
            st.markdown(f"**도구:** `{request['name']}`")  # 도구 이름
            st.json(request["args"])  # 모델이 보낸 인자
        left, right = st.columns(2)
        decision = None
        if left.button("승인", type="primary", icon=":material/check:", width="stretch"):
            decision = approve(count)
        if right.button("거절", icon=":material/close:", width="stretch"):
            decision = reject(count)
        if decision:
            with st.spinner("이어서 실행하고 있습니다"):
                reply, waiting = make_reply(decision)  # 누른 결정으로 멈춘 곳에서 이어 갑니다
            show_reply(reply, waiting)

question = st.chat_input("예: 오늘 읽을 글 추천해서 알림 채널에 보내 줘", disabled=bool(st.session_state.pending))  # 승인을 기다리는 동안은 입력을 막습니다
if question:
    st.session_state.messages.append({"role": "user", "content": question})  # 내 말을 대화 기록에 더합니다
    with st.chat_message("user"):
        st.markdown(question)  # 내 말 말풍선
    with st.chat_message("assistant"):
        with st.spinner("답을 만들고 있습니다"):  # 답을 기다리는 동안 도는 표시
            reply, waiting = make_reply({"messages": [HumanMessage(question)]})  # 이번 말만 넣습니다. 앞 대화는 체크포인터에 있습니다
    show_reply(reply, waiting)  # 답을 기록에 더하거나, 멈췄으면 승인 버튼을 보입니다
