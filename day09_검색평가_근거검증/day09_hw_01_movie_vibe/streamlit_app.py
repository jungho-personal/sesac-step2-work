"""10단계: 2026년 개봉 영화 대화 화면. 9단계 답 함수로 답하고, 근거로 쓴 영화를 카드로 보입니다.

이 폴더에서 실행합니다: uv run python -m streamlit run streamlit_app.py
"""

# 10단계에서 9단계 답 함수로 바꾸며 쓰지 않게 된 코드는 주석으로 남깁니다(.env 는 2단계 load_env 가 읽습니다)
# import os
# from pathlib import Path
import streamlit as st
# from dotenv import dotenv_values
# from langchain_upstage import ChatUpstage
#
# HERE = Path(__file__).resolve().parent  # 이 과제 폴더. 실행한 위치가 아니라 이 파일 위치를 기준으로 삼습니다
# for folder in (HERE.parents[2], HERE.parents[1], HERE.parent, HERE):  # 저장소 맨 위, 내작업, 9일차 폴더, 과제 폴더의 .env 를 차례로 읽습니다
#     if (folder / ".env").exists():
#         for key, value in dotenv_values(folder / ".env").items():
#             if value:  # 빈 값은 건너뛰어, 같은 키는 가까운 폴더의 값이 남습니다
#                 os.environ[key] = value

from step9_answer import CHOSEN, answer, search_by_setting

# SYSTEM_PROMPT = "너는 2026년 개봉 영화를 안내하는 도우미다. 한국어로 두세 문장으로 답한다."
NOTICE = "This product uses the TMDB API but is not endorsed or certified by TMDB."  # TMDB 이용약관이 요구하는 출처 고지
POSTER_URL = "https://image.tmdb.org/t/p/w500"  # 포스터 주소의 앞부분(data/README.md 안내)
GUIDE = "2026년 개봉 영화 87편의 제목, 줄거리, 감독, 출연, 장르, 개봉 시기, 평점으로 물어볼 수 있습니다."


# @st.cache_resource  # 앱이 켜져 있는 동안 한 번만 실행해 모델을 다시 만들지 않습니다
# def load_llm():
#     """대화에 쓸 Solar 모델을 만듭니다."""
#     return ChatUpstage(model="solar-mini-4-5",                # 답을 만들 채팅 모델 이름
#                        base_url="https://api.upstage.ai/v1")  # 수업에서 쓰는 주소
#
#
# def make_reply(messages):
#     """지난 대화와 마지막 질문을 받아 답 글을 돌려줍니다."""
#     # TODO 10단계: 아래 두 줄 대신 9단계 답 함수에 마지막 질문 messages[-1]["content"] 를 넘겨, 근거 번호가 붙은 답이나 확인 불가 문장을 돌려줍니다
#     # 카드와 안내를 보이려면 답 말풍선을 그리는 곳과 대화 기록 저장도 함께 고칩니다
#     history = [("system", SYSTEM_PROMPT)] + [(m["role"], m["content"]) for m in messages]  # 시스템 지시 뒤에 지난 대화를 잇습니다
#     return load_llm().invoke(history).content  # Solar 의 답 글


@st.cache_resource(show_spinner="영화 검색을 준비하고 있습니다")  # 앱이 켜져 있는 동안 한 번만 실행합니다
def prepare():
    """DB 연결, 임베딩 모델, 형태소 분석기를 미리 만들어 첫 질문에서 기다리지 않게 합니다."""
    search_by_setting(CHOSEN, "영화", None)


def make_reply(messages):
    """마지막 질문을 9단계 답 함수에 넘겨, 답 글과 근거로 쓴 영화를 대화 기록 한 칸으로 돌려줍니다."""
    result = answer(messages[-1]["content"])
    movies = [{"number": number, "text": result["docs"][number - 1].page_content, **result["docs"][number - 1].metadata}
              for number in result["sources"]]
    return {"role": "assistant", "content": result["answer"], "answerable": result["answerable"], "movies": movies}


def show_reply(message):
    """답과 근거 영화 카드를 보입니다. 확인할 수 없으면 카드 대신 안내를 보입니다."""
    if not message["answerable"]:
        st.info(f"{message['content']}\n\n{GUIDE}", icon=":material/info:")
        return
    st.markdown(message["content"])
    for movie in message["movies"]:
        with st.container(border=True):
            poster, detail = st.columns([1, 4])
            poster.image(POSTER_URL + movie["poster_path"], width=110)
            detail.markdown(f"**[{movie['number']}] {movie['title']}**")
            detail.caption(f"개봉일 {movie['release_date']} · 평점 {movie['vote_average']:.1f}  \n"
                           f"장르 {', '.join(movie['genres'])}  \n감독 {', '.join(movie['directors'])}")
            with detail.expander("근거 글 보기"):
                st.markdown(movie["text"].replace("\n", "  \n"))  # 줄바꿈을 그대로 보입니다


st.set_page_config(page_title="2026 영화 안내",    # 브라우저 탭에 보이는 제목
                   page_icon=":material/chat:")  # 브라우저 탭에 보이는 아이콘
st.title("2026 개봉 영화 안내")  # 화면 맨 위 제목
# st.caption("지금은 Solar 가 영화 데이터 없이 답합니다. 10단계에서 9단계 답 함수를 연결하면 근거 번호가 붙은 답을 줍니다.")
st.caption(f"{GUIDE} 앞 대화는 기억하지 못하니 영화 제목이나 조건을 함께 적어 주세요.")
try:
    prepare()
except Exception:  # 연결이 안 돼도 긴 오류 글을 화면에 보이지 않습니다
    st.warning("영화 검색에 연결하지 못했습니다. 인터넷 연결을 확인한 뒤 새로고침해 주세요.")

if "messages" not in st.session_state:  # 처음 열 때만 빈 대화 기록을 만듭니다
    st.session_state.messages = []  # 대화 기록. role 은 user 또는 assistant 입니다

with st.chat_message("assistant"):  # 말풍선을 쓰는 쪽. assistant 는 답, user 는 질문입니다
    st.markdown("2026년 개봉 영화에 관해 궁금한 것을 입력합니다.")

for message in st.session_state.messages:  # 화면이 다시 그려질 때 지난 대화를 다시 보입니다
    with st.chat_message(message["role"]):
        # st.markdown(message["content"])
        if message["role"] == "assistant":
            show_reply(message)
        else:
            st.markdown(message["content"])

question = st.chat_input("예: 크리스토퍼 놀란이 감독한 영화는 어떤 이야기야?")  # 입력 칸에 흐리게 보이는 안내 글
if question:
    st.session_state.messages.append({"role": "user", "content": question})  # 질문을 대화 기록에 더합니다
    with st.chat_message("user"):
        st.markdown(question)  # 질문 말풍선
    with st.chat_message("assistant"):
        with st.spinner("답을 만들고 있습니다"):  # 답을 기다리는 동안 도는 표시
            # reply = make_reply(st.session_state.messages)
            try:
                reply = make_reply(st.session_state.messages)
            except Exception:  # 오류 글에 접속 정보가 섞여 화면에 나오지 않게 짧은 안내만 보입니다
                reply = {"role": "assistant", "content": "답을 만들지 못했습니다. 잠시 뒤 다시 물어봐 주세요.",
                         "answerable": True, "movies": []}
        # st.markdown(reply)  # 답 말풍선
        show_reply(reply)
    # st.session_state.messages.append({"role": "assistant", "content": reply})
    st.session_state.messages.append(reply)  # 답과 근거 영화도 기록에 더해 다음 화면에 다시 보입니다

st.caption(NOTICE)  # 화면 아래 TMDB 고지(지우지 않음)
