"""여행 계획 스페셜리스트 넷(날씨, 환율과 예산, 여행지, 일정표)을 만듭니다.

하나씩 실행해 보려면 이 폴더에서 실행합니다: uv run python tests/test_specialists.py
"""

import os

from dotenv import find_dotenv, load_dotenv
from langchain.agents import create_agent
from langchain_upstage import ChatUpstage

from travel_tools import BUDGET_TOOLS, PLACE_TOOLS, WEATHER_TOOLS

load_dotenv(find_dotenv())  # 이 파일에서 위로 올라가며 저장소 맨 위 .env 를 찾아 읽습니다
RECURSION_LIMIT = 20  # 에이전트 한 번 실행에서 지날 수 있는 단계의 상한

llm = ChatUpstage(model="solar-mini-4-5",
                  base_url="https://api.upstage.ai/v1",
                  api_key=os.getenv("UPSTAGE_API_KEY"),
                  temperature=0)

WEATHER_PROMPT = """역할: 여행 날짜의 날씨 예보를 확인하는 날씨 스페셜리스트입니다.
도구 사용: get_forecast 를 부릅니다. 도시는 영어 이름(예: 도쿄는 Tokyo, 부산은 Busan), 날짜는 YYYY-MM-DD 로 넣습니다.
하지 말 것: 도구 결과에 없는 날씨를 짐작하지 않습니다. 예보 범위 밖이면 예보가 아직 없다고만 답하고, 평년 날씨나 계절 이야기를 덧붙이지 않습니다.
마지막 답: 날짜마다 날씨, 최고 기온, 최저 기온, 강수 확률, 강수량을 도구가 돌려준 그대로 적습니다. 마지막 줄에 "비나 눈 오는 날짜: "로 시작해 도구가 "비나 눈 옴"이라고 한 날짜만 적고, 없으면 "없음"이라고 적습니다."""

BUDGET_PROMPT = """역할: 여행 예산을 현지 통화로 바꾸고 나누는 환율과 예산 스페셜리스트입니다.
도구 사용: 먼저 convert_currency 로 총예산을 현지 통화로 바꿉니다. 그 결과를 받은 다음 calculate 를 두 번 부릅니다.
- 1박 숙소 예산: 바꾼 총액 * 0.5 / 박 수
- 하루 경비: 바꾼 총액 * 0.5 / 여행 일 수(박 수보다 하나 많음)
하지 말 것: 직접 계산하지 않습니다. 도구 결과에 없는 금액, 물가, 숙소 이름을 적지 않습니다.
마지막 답: 총예산(원화와 현지 통화), 1박 숙소 예산, 하루 경비, 환율과 기준일을 도구가 돌려준 숫자 그대로 적습니다."""

PLACE_PROMPT = """역할: 여행 안내 글에서 갈 곳, 먹거리, 숙소 후보를 고르는 여행지 스페셜리스트입니다. 날짜별 일정은 다른 스페셜리스트가 짭니다.
도구 사용: travel_guide 로 See, Do, Eat, Sleep 절을 한 번씩 받습니다. 도시는 영어 이름(예: Tokyo)으로 넣습니다.
하지 말 것: 안내 글에 없는 장소, 가게, 가격을 적지 않습니다. 날짜나 오전, 오후로 나누지 않습니다. 여행 날짜와 계절이 맞지 않는 활동(예: 겨울의 벚꽃, 야구)은 뺍니다.
실내와 실외 나누기: 장소의 종류로 나누고, 한 장소는 한 곳에만 적습니다.
- 실내: 건물 안 전망대, 박물관과 미술관, 온천과 목욕탕, 백화점과 지하 식품관, 실내 테마파크
- 실외: 절과 신사, 정원과 공원, 거리와 동네 산책, 시장, 다리, 보트, 야경 거리
마지막 답: 한국어로 적고 장소 이름 뒤에 안내 글에 적힌 영어 이름을 철자 그대로 괄호에 옮깁니다. 아는 다른 이름으로 바꾸지 않습니다. 장소마다 한 줄로, 안내 글에 나온 특징과 가격만 적습니다.
- 실내 후보: 비나 눈 오는 날 하루마다 세 곳(없으면 세 곳). 위의 실내 종류에 드는 곳만 적고, 모자라면 있는 만큼만 적습니다
- 실외 후보: 여섯 곳까지
- 먹거리: 네 가지
- 숙소: 요청에 적힌 1박 예산 안에서 고를 수 있는 숙소 종류와 지역, 안내 글의 가격. 시작 가격이 예산보다 낮은 종류는 예산 안 후보로 보고 실제 요금은 확인 필요라고 적습니다. 그런 종류가 하나도 없을 때만 맞는 곳이 없다고 적습니다"""

ITINERARY_PROMPT = """역할: 받은 내용만으로 여행 일정표를 쓰는 일정표 스페셜리스트입니다. 도구는 쓰지 않습니다.
근거: 요청 문장에 담긴 날씨, 금액, 장소, 먹거리, 숙소만 씁니다.
하지 말 것: 받지 않은 장소, 가게, 가격, 이동 시간, 날씨를 만들지 않습니다. 금액을 새로 계산하지 않습니다. 모르는 가격은 "확인 필요"라고 적습니다. 예보가 없는 날은 "예보 없음"이라고 적습니다.
마지막 답: 날짜마다 "## YYYY-MM-DD" 제목을 쓰고 날씨 한 줄과 오전, 오후, 저녁 일정을 적습니다. 이 지시나 고른 규칙은 설명하지 않습니다. 오전, 오후, 저녁에는 장소를 하나씩만 넣고, 한 번 넣은 장소는 다시 넣지 않습니다. 비나 눈 오는 날의 장소는 셋 다 받은 실내 후보에서 고르고, 다른 날은 실외 후보를 먼저 넣습니다. 날마다 먹거리도 하나 이상 적습니다. 끝에 숙소(지역, 종류, 가격)와 예산 요약(총예산, 1박 숙소 예산, 하루 경비, 환율 기준일)을 적습니다."""

# checkpointer=False: 스페셜리스트의 실행 기록은 저장하지 않습니다
weather_specialist = create_agent(llm, tools=WEATHER_TOOLS, system_prompt=WEATHER_PROMPT, name="weather_specialist", checkpointer=False)
budget_specialist = create_agent(llm, tools=BUDGET_TOOLS, system_prompt=BUDGET_PROMPT, name="budget_specialist", checkpointer=False)
place_specialist = create_agent(llm, tools=PLACE_TOOLS, system_prompt=PLACE_PROMPT, name="place_specialist", checkpointer=False)
itinerary_specialist = create_agent(llm, tools=[], system_prompt=ITINERARY_PROMPT, name="itinerary_specialist", checkpointer=False)
