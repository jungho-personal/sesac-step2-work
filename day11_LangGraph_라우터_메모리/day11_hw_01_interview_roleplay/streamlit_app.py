"""Streamlit 대화 화면: 4단계의 체크포인터를 단 면접 그래프와 세션 목록을 부릅니다.

사이드바에서 회사와 직무로 새 세션을 열거나 목록에서 골라 이어 하고, 대화는 체크포인터에 저장된 메시지로 다시 그립니다.
이 폴더에서 실행합니다: uv run python -m streamlit run streamlit_app.py
"""

import os
from pathlib import Path

import streamlit as st
from dotenv import dotenv_values

HERE = Path(__file__).resolve().parent  # 이 과제 폴더. 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다
ROUNDS = 5  # 한 세션의 라운드 수


def load_env():
    """이 폴더에서 위로 올라가며 저장소 맨 위(.env 와 pyproject.toml 이 함께 있는 폴더)의 .env 를 읽어 환경 변수로 둡니다."""
    folders = [HERE, *HERE.parents]  # 이 폴더부터 맨 위 폴더까지
    tops = [folder for folder in folders if (folder / ".env").is_file() and (folder / "pyproject.toml").is_file()]  # 저장소 맨 위
    nearest = [folder for folder in folders if (folder / ".env").is_file()]  # 맨 위를 못 찾으면 가장 가까운 위쪽 .env
    for folder in (tops or nearest)[:1]:  # 찾은 폴더 하나의 .env 만 읽습니다
        for key, value in dotenv_values(folder / ".env").items():
            if value:  # 빈 값은 쓰지 않습니다
                os.environ[key] = value


load_env()

st.set_page_config(page_title="면접 롤플레잉",      # 브라우저 탭에 보이는 제목
                   page_icon=":material/record_voice_over:")  # 브라우저 탭에 보이는 아이콘
st.title("면접 롤플레잉")  # 화면 맨 위 제목
st.caption("세션마다 회사, 직무, 면접관이 하나씩 정해지고, 5라운드 동안 답변마다 채점한 뒤 결과 리포트를 줍니다. 대화는 checkpoint.db 에 저장됩니다.")

missing = [name for name in ("UPSTAGE_API_KEY", "TIMELY_API_KEY") if not os.getenv(name)]  # 값을 화면에 보이지 않고 있는지만 확인합니다
if missing:
    st.warning(f"저장소 맨 위 .env 에 {', '.join(missing)} 를 적고 앱을 다시 켭니다.")
    st.stop()

from interview_sessions import create_session, list_sessions, load_graph, load_messages, open_db, send_message  # noqa: E402  키를 확인한 뒤 불러옵니다


@st.cache_resource  # 앱이 켜져 있는 동안 연결과 그래프를 한 번만 만듭니다
def load_store():
    """checkpoint.db 연결과 체크포인터를 단 면접 그래프를 만듭니다."""
    conn = open_db()
    return conn, load_graph(conn)


def label(session):
    """세션 목록 이름표: 회사 · 직무 · 만든 때. st.radio 는 고른 값을 이름표 글자로 기억하므로 바뀌지 않는 값만 둡니다."""
    return " · ".join([session["company"], session["job"], session["created_at"][5:]])


def caption(session):
    """이름표 아래 작은 글자: 면접관 · 라운드 n/5(답한 라운드 수). 끝났으면 완료와 총점."""
    answered = len(session["scores"])
    progress = f"완료 · 총점 {sum(session['scores'])}/{ROUNDS * 5}" if answered >= ROUNDS else f"라운드 {answered}/{ROUNDS}"
    return f"{session['interviewer'] or '면접관 미정'} · {progress}"


conn, graph = load_store()

with st.sidebar:
    st.header("새 세션")
    company = st.text_input("회사", placeholder="예: 업스테이지")
    job = st.text_input("직무", placeholder="예: 데이터 엔지니어")
    if st.button("새 세션", icon=":material/add:", use_container_width=True):
        if company.strip() and job.strip():
            st.session_state.thread_id = create_session(conn, graph, company.strip(), job.strip())
            st.rerun()
        st.warning("회사와 직무를 적어 주세요.")

    sessions = list_sessions(conn, graph)
    by_id = {session["thread_id"]: session for session in sessions}
    if sessions and st.session_state.get("thread_id") not in by_id:  # 처음 열면 가장 최근 세션을 고릅니다
        st.session_state.thread_id = sessions[0]["thread_id"]
    st.header("세션 목록")
    if sessions:
        st.radio("세션 목록", list(by_id), key="thread_id", format_func=lambda thread_id: label(by_id[thread_id]),
                 captions=[caption(session) for session in sessions], label_visibility="collapsed")
    else:
        st.caption("아직 세션이 없습니다.")

thread_id = st.session_state.get("thread_id")
if not thread_id:
    st.info("사이드바에서 회사와 직무를 적고 새 세션을 열어 주세요.")
    st.chat_input("세션을 먼저 열어 주세요", disabled=True)
    st.stop()

session = by_id[thread_id]
scores = session["scores"]
st.caption(f"{session['company']} · {session['job']} · {session['interviewer'] or '면접관 미정'} · "
           f"답한 라운드 {len(scores)}/{ROUNDS} · 점수 {'·'.join(map(str, scores)) or '없음'} (합 {sum(scores)})")
st.progress(min(len(scores), ROUNDS) / ROUNDS)

messages = load_messages(graph, thread_id)  # 고른 세션의 대화를 체크포인터에서 읽습니다
if not messages:
    with st.chat_message("assistant"):
        st.markdown("기술, 인성, 압박 면접관 가운데 하나를 골라 말하면 면접을 시작합니다.")
for message in messages:
    with st.chat_message("user" if message.type == "human" else "assistant"):  # 말풍선을 쓰는 쪽. assistant 는 면접관, user 는 나입니다
        st.markdown(message.content)

text = st.chat_input("예: 압박 면접으로 할래 / 질문에 대한 답변")  # 입력 칸에 흐리게 보이는 안내 글
if text:
    with st.chat_message("user"):
        st.markdown(text)  # 내 말 말풍선을 먼저 보입니다
    with st.chat_message("assistant"):
        with st.spinner("면접관이 답을 만들고 있습니다"):  # 답을 기다리는 동안 도는 표시
            send_message(conn, graph, thread_id, text)
    st.rerun()  # 저장된 대화, 목록 이름표, 라운드와 점수를 다시 그립니다
