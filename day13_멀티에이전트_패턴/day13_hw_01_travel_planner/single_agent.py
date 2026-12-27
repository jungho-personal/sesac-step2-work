"""수퍼바이저와 비교할 단일 에이전트를 만듭니다. 도구 넷을 모두 가지고 스페셜리스트 넷의 일을 혼자 합니다.

비교하려면 이 폴더에서 실행합니다: uv run python tests/test_comparison.py
"""

from datetime import date

from langchain.agents import create_agent

from specialists import BUDGET_PROMPT, ITINERARY_PROMPT, PLACE_PROMPT, WEATHER_PROMPT, llm
from supervisor import date_table
from travel_tools import ALL_TOOLS

# 수퍼바이저 쪽과 조건을 맞추려고 스페셜리스트의 프롬프트를 고치지 않고 그대로 이어 붙입니다
SINGLE_PROMPT = f"""역할: 여행 요청에 한국어로 답하는 여행 계획 도우미입니다. 아래 네 일을 다른 스페셜리스트 없이 모두 직접 합니다. 날씨, 금액, 장소는 도구로 확인합니다.
날짜: 맨 아래 날짜 표에서 찾아 그대로 씁니다. 표에 있는 날짜를 새로 계산하지 않습니다.
할 일 고르기: 요청에 필요한 일만 합니다. 날씨만 물으면 날씨만, 예산만 물으면 예산만 합니다.
일정을 짜는 순서:
1. 날씨와 예산을 확인합니다.
2. 비나 눈 오는 날짜와 1박 숙소 예산에 맞춰 여행지를 고릅니다. 예보가 없으면 비가 안 온다는 뜻이 아니므로 "예보 없음"으로 봅니다.
3. 앞의 세 결과로 일정표를 씁니다.
최종 답: 일정을 짤 때는 일정표만 보여 줍니다. 네 일의 "마지막 답" 가운데 날씨, 예산, 여행지의 것은 일정표를 쓸 때 근거로만 씁니다. 도구 결과에 없는 날씨, 금액, 장소를 더하지 않습니다. 예보가 없으면 예보가 아직 없다고 밝힙니다.

[일 1. 날씨]
{WEATHER_PROMPT}

[일 2. 환율과 예산]
{BUDGET_PROMPT}

[일 3. 여행지]
{PLACE_PROMPT}

[일 4. 일정표] 도구를 쓰지 않는다는 말은 이 일에만 해당합니다.
{ITINERARY_PROMPT}

날짜 표:
"""


def make_single_agent():
    """오늘 기준 날짜 표를 넣은 단일 에이전트를 만듭니다."""
    return create_agent(llm, tools=ALL_TOOLS, system_prompt=SINGLE_PROMPT + date_table(date.today()), name="single_agent")
