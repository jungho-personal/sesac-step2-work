"""Streamlit 대화 화면: 4단계 에이전트가 도구로 찾아 답하고, 찾은 영상과 사용한 도구를 함께 보입니다.

이 폴더에서 실행합니다: uv run python -m streamlit run streamlit_app.py
"""

import re

import streamlit as st

from agent import ask, build_agent


@st.cache_resource  # 앱이 켜져 있는 동안 한 번만 실행해 에이전트를 다시 만들지 않습니다
def load_agent():
    """4단계 에이전트를 만듭니다."""
    return build_agent()


def make_reply(question):
    """앞 대화와 질문을 에이전트에 넘기고, 화면에 보일 답, 영상 주소, 사용한 도구를 돌려줍니다."""
    history = st.session_state.history
    messages = ask(load_agent(), question, history)
    st.session_state.history = messages  # 도구 결과까지 든 메시지 전체를 다음 질문과 함께 넘깁니다
    new = messages[len(history):]  # 이번 질문에서 새로 생긴 메시지

    answer = new[-1].content
    results = {message.tool_call_id: message.content for message in new if message.type == "tool"}
    tools = [
        {"name": call["name"], "args": call["args"], "result": results.get(call["id"], "")}
        for message in new if message.type == "ai" for call in message.tool_calls
    ]
    # 답에 나온 영상 가운데 도구 결과에도 있는 것만 띄웁니다. 앞 질문에서 찾은 영상도 되므로 대화 전체의 도구 결과를 봅니다
    found = " ".join(message.content for message in messages if message.type == "tool")
    urls = dict.fromkeys(re.findall(r"https://www\.youtube\.com/watch\?v=[\w-]{11}", answer))  # 같은 주소는 한 번만
    return {"role": "assistant", "content": answer, "videos": [url for url in urls if url in found], "tools": tools}


def show_message(message):
    """말풍선 안에 글, 영상, 사용한 도구를 그립니다. 새 답과 지난 대화가 함께 씁니다."""
    st.markdown(message["content"])
    for url in message.get("videos", []):
        st.video(url)
    if message.get("tools"):
        with st.expander(f"사용한 도구 {len(message['tools'])}개"):
            for number, tool in enumerate(message["tools"], start=1):
                st.markdown(f"**{number}. `{tool['name']}`**")
                st.json(tool["args"])
                st.text(tool["result"])


st.set_page_config(page_title="내 일정과 공부 도우미",  # 브라우저 탭에 보이는 제목
                   page_icon=":material/event:")      # 브라우저 탭에 보이는 아이콘
st.title("내 일정과 공부 도우미")  # 화면 맨 위 제목
st.caption("공휴일과 기념일, 할 일, 유튜브 영상을 도구로 찾아 답합니다. 앞 대화를 이어서 물을 수 있습니다.")

if "messages" not in st.session_state:  # 처음 열 때만 빈 대화 기록을 만듭니다
    st.session_state.messages = []  # 화면에 다시 그릴 대화. role 은 user 또는 assistant 입니다
    st.session_state.history = []  # 에이전트에 넘길 메시지 목록

with st.chat_message("assistant"):  # 말풍선을 쓰는 쪽. assistant 는 답, user 는 질문입니다
    st.markdown("공휴일, 할 일, 공부할 영상을 물으면 답합니다.")

for message in st.session_state.messages:  # 화면이 다시 그려질 때 지난 대화를 다시 보입니다
    with st.chat_message(message["role"]):
        show_message(message)

question = st.chat_input("예: 이번 달 공휴일에 볼 면접 준비 영상 하나 찾아 줘")  # 입력 칸에 흐리게 보이는 안내 글
if question:
    st.session_state.messages.append({"role": "user", "content": question})  # 질문을 대화 기록에 더합니다
    with st.chat_message("user"):
        st.markdown(question)  # 질문 말풍선
    with st.chat_message("assistant"):
        with st.spinner("답을 만들고 있습니다"):  # 답을 기다리는 동안 도는 표시
            reply = make_reply(question)
        show_message(reply)  # 답 말풍선
    st.session_state.messages.append(reply)  # 답도 기록에 더해 다음 화면에 다시 보입니다
