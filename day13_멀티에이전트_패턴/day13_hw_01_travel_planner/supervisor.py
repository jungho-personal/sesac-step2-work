"""스페셜리스트 넷을 에이전트 도구로 붙인 여행 계획 수퍼바이저를 만듭니다.

대표 요청으로 실행해 보려면 이 폴더에서 실행합니다: uv run python tests/test_supervisor.py
"""

from datetime import date, timedelta

from langchain.agents import create_agent
from langchain_core.tools import tool

from specialists import RECURSION_LIMIT, budget_specialist, itinerary_specialist, llm, place_specialist, weather_specialist

WEEKDAYS = "월화수목금토일"


def date_table(today):
    """'이번 주 금요일', '다음 달 셋째 주말' 같은 말에 맞는 날짜를 미리 계산한 표를 돌려줍니다."""
    lines = [f"오늘 = {today} ({WEEKDAYS[today.weekday()]}요일)"]
    for name, extra in (("이번 주", 0), ("다음 주", 7)):
        for number, weekday in enumerate(WEEKDAYS):  # 이번 주는 오늘을 포함해 다음에 오는 그 요일입니다
            lines.append(f"{name} {weekday}요일 = {today + timedelta(days=(number - today.weekday()) % 7 + extra)}")
    this_month = today.replace(day=1)
    next_month = (this_month + timedelta(days=32)).replace(day=1)
    for name, first in (("이번 달", this_month), ("다음 달", next_month)):
        saturday = first + timedelta(days=(5 - first.weekday()) % 7)  # 그 달의 첫 토요일
        for order in ("첫째", "둘째", "셋째", "넷째", "다섯째"):
            if saturday.month == first.month:
                lines.append(f"{name} {order} 주말 = {saturday} ~ {saturday + timedelta(days=1)}")
            saturday += timedelta(days=7)
    return "\n".join(lines)


def ask(specialist, request):
    """스페셜리스트를 끝까지 실행하고 마지막 답만 돌려줍니다."""
    result = specialist.invoke({"messages": [("user", request)]}, {"recursion_limit": RECURSION_LIMIT})
    return result["messages"][-1].content


def last_day(start_date, nights):
    """첫날과 박 수로 마지막 날을 계산합니다."""
    return date.fromisoformat(start_date) + timedelta(days=nights)


@tool
def ask_weather_specialist(city: str, start_date: str, nights: int) -> str:
    """날씨 스페셜리스트에게 날짜별 날씨 예보와 비나 눈 오는 날짜를 묻습니다. start_date 는 날짜 표에서 찾은 첫날(YYYY-MM-DD), nights 는 박 수(하루만 물으면 0)입니다."""
    return ask(weather_specialist, f"{city}의 {start_date} 부터 {last_day(start_date, nights)} 까지 날씨를 알려 주세요.")


@tool
def ask_budget_specialist(city: str, total_krw: int, currency: str, nights: int) -> str:
    """환율과 예산 스페셜리스트에게 총예산(원)을 현지 통화로 바꾸고 1박 숙소 예산과 하루 경비로 나누는 일을 맡깁니다. currency 는 현지 통화 코드(예: JPY), nights 는 박 수입니다."""
    return ask(budget_specialist, f"{city} {nights}박 {nights + 1}일 여행입니다. 항공권을 뺀 총예산은 {total_krw}원(KRW)입니다. {currency} 로 바꾸고 나눠 주세요.")


@tool
def ask_place_specialist(city: str, start_date: str, nights: int, rainy_dates: str, nightly_budget: str, preferences: str) -> str:
    """여행지 스페셜리스트에게 갈 곳, 먹거리, 숙소 후보를 고르게 합니다. 날씨와 예산의 답을 받은 다음에 부릅니다. rainy_dates 는 날씨 답이 예보가 없다고 했으면 "예보 없음", 예보를 받았는데 비나 눈 오는 날이 없으면 "없음", 있으면 그 날짜들, nightly_budget 은 예산 답의 1박 숙소 예산(현지 통화), preferences 는 사용자가 원한 것(없으면 "없음")입니다."""
    return ask(place_specialist, f"{city} 여행({start_date} ~ {last_day(start_date, nights)})에서 갈 곳, 먹거리, 숙소를 골라 주세요. "
                                 f"비나 눈 오는 날짜: {rainy_dates}. 1박 숙소 예산: {nightly_budget}. 원하는 것: {preferences}.")


@tool
def ask_itinerary_specialist(city: str, start_date: str, nights: int, weather: str, budget: str, places: str, preferences: str) -> str:
    """일정표 스페셜리스트에게 날짜별 일정표를 쓰게 합니다. 날씨, 예산, 여행지의 답을 모두 받은 다음 마지막에 부릅니다. weather, budget, places 에는 받은 답 전체를 줄이지 않고 옮기고, preferences 에는 사용자가 원한 것(없으면 "없음")을 적습니다."""
    return ask(itinerary_specialist, f"{city} 여행({start_date} ~ {last_day(start_date, nights)}) 일정표를 써 주세요. 원하는 것: {preferences}\n\n"
                                     f"[날씨]\n{weather}\n\n[예산]\n{budget}\n\n[여행지]\n{places}")


SPECIALIST_TOOLS = [ask_weather_specialist, ask_budget_specialist, ask_place_specialist, ask_itinerary_specialist]

SUPERVISOR_PROMPT = """역할: 여행 요청을 나눠 스페셜리스트에게 맡기고 받은 답을 모아 한국어로 답하는 수퍼바이저입니다. 날씨, 금액, 장소는 직접 답하지 않고 스페셜리스트에게 묻습니다.
날짜: 아래 날짜 표에서 찾아 그대로 씁니다. 표에 있는 날짜를 새로 계산하지 않습니다. 스페셜리스트에게는 첫날과 박 수를 넘깁니다(2박 3일이면 2).
맡기기: 요청에 필요한 스페셜리스트만 한 번씩 부릅니다. 날씨만 물으면 날씨만, 예산만 물으면 예산만 부릅니다.
일정을 짜는 순서:
1. 날씨와 예산을 묻습니다.
2. 두 답을 받은 다음 여행지를 묻습니다. 날씨 답의 비나 눈 오는 날짜와 예산 답의 1박 숙소 예산을 그대로 전합니다. 날씨 답이 예보가 없다고 했으면 비가 안 온다는 뜻이 아니므로 "예보 없음"이라고 전합니다.
3. 여행지 답까지 받은 다음 일정표를 맡깁니다. 앞의 세 답을 줄이거나 고치지 않고 전합니다.
최종 답: 일정표를 받았으면 그 일정표를 줄이거나 고치지 않고 그대로 보여 줍니다. 받은 답에 없는 날씨, 금액, 장소를 더하지 않습니다. 예보가 없으면 예보가 아직 없다고 밝힙니다.

날짜 표:
"""


def make_supervisor(checkpointer=None):
    """오늘 기준 날짜 표를 넣은 수퍼바이저를 만듭니다. checkpointer 를 넘기면 대화를 저장해 이어 갑니다."""
    return create_agent(llm, tools=SPECIALIST_TOOLS, system_prompt=SUPERVISOR_PROMPT + date_table(date.today()),
                        name="supervisor", checkpointer=checkpointer)
