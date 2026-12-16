"""1단계: 공휴일과 기념일을 찾는 도구와 남은 날을 세는 도구입니다.

확인: uv run python day_tools.py
"""

import os
import re
from datetime import date
from typing import Literal
from urllib.parse import unquote

import requests
from langchain_core.tools import tool

from settings import HERE, load_env

load_env()

API_URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService"
OPERATIONS = {"공휴일": "getRestDeInfo", "기념일": "getAnniversaryInfo"}


def fetch_days(year, month, kind):
    """특일 정보 API 를 불러 항목 목록을 돌려줍니다. month 가 None 이면 그 해 전체입니다."""
    params = {
        "ServiceKey": unquote(os.environ["DATA_GO_KR_KEY"]),  # 인코딩된 키를 그대로 보내면 두 번 인코딩되어 403 이 옵니다
        "_type": "json",
        "solYear": year,
        "numOfRows": 100,  # 기본값 10 이면 기념일이 많은 달이 잘립니다
    }
    if month:
        params["solMonth"] = f"{month:02d}"  # "2" 로 보내면 공휴일이 있어도 0건이 옵니다
    response = requests.get(f"{API_URL}/{OPERATIONS[kind]}", params=params, timeout=10)
    response.raise_for_status()
    items = response.json()["response"]["body"]["items"]
    if not items:  # 0건이면 빈 문자열이 옵니다
        return []
    item = items["item"]
    return item if isinstance(item, list) else [item]  # 1건이면 목록이 아니라 딕셔너리로 옵니다


@tool
def find_special_days(year: int, month: int, kind: Literal["공휴일", "기념일"] = "공휴일") -> str:
    """한 해 한 달의 공휴일(쉬는 날, 대체공휴일 포함) 또는 기념일(스승의 날, 어버이날처럼 쉬지 않는 날)의 날짜와 이름을 찾습니다."""
    if not 1 <= month <= 12:
        return f"{month}월은 없는 달입니다. 월은 1부터 12까지로 넣어 주세요."
    if not os.environ.get("DATA_GO_KR_KEY"):
        return "특일 정보 API 키(DATA_GO_KR_KEY)가 없어 찾지 못했습니다. .env 를 확인해 주세요."
    try:
        days = fetch_days(year, month, kind)
        if not days and not fetch_days(year, None, kind):  # 아직 올라오지 않은 해도 오류 없이 0건이 옵니다
            return f"{year}년 {kind} 자료가 API 에 없어 {month}월에 {kind}이 있는지 알 수 없습니다."
    except requests.HTTPError as error:  # 오류 원문에는 키가 든 주소가 있어 상태 코드만 씁니다
        return f"특일 정보 API 가 요청을 거절했습니다(HTTP {error.response.status_code}). 키와 활용신청 상태를 확인해 주세요."
    except requests.ConnectionError:
        return "특일 정보 API 에 연결하지 못했습니다. 인터넷 연결을 확인하고 잠시 뒤 다시 시도해 주세요."
    except requests.Timeout:
        return "특일 정보 API 의 응답이 늦어 찾지 못했습니다. 잠시 뒤 다시 시도해 주세요."
    if not days:
        return f"{year}년 {month}월에는 {kind}이 없습니다."
    lines = [f"{date.fromisoformat(str(day['locdate']))} {day['dateName']}" for day in days]
    return f"{year}년 {month}월 {kind} {len(lines)}건\n" + "\n".join(lines)


find_special_days.handle_validation_error = (  # 인자 종류가 틀리면 예외 대신 이 문장을 돌려줍니다
    "인자가 맞지 않습니다. year 와 month 는 정수로, kind 는 '공휴일'이나 '기념일'로 넣어 주세요."
)


def check_date(text):
    """YYYY-MM-DD 형식의 있는 날짜이면 None, 아니면 안내 문장을 돌려줍니다. 2단계 할 일 도구도 씁니다."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return f"'{text}'을(를) 날짜로 읽을 수 없습니다. 2026-12-25 같은 YYYY-MM-DD 형식으로 넣어 주세요."
    try:
        date.fromisoformat(text)
    except ValueError:
        return f"{text}은(는) 달력에 없는 날짜입니다. 날짜를 확인해 주세요."


@tool
def days_until(target_date: str) -> str:
    """오늘부터 target_date(YYYY-MM-DD)까지 남은 날수를 셉니다. 공휴일처럼 날짜를 모르는 날은 먼저 날짜를 찾은 뒤 씁니다."""
    problem = check_date(target_date)
    if problem:
        return problem
    target = date.fromisoformat(target_date)
    days = (target - date.today()).days
    if days < 0:
        return f"{target_date}은(는) 이미 {-days}일 지난 날짜입니다."
    if days == 0:
        return f"{target_date}은(는) 오늘입니다."
    return f"오늘({date.today()})부터 {target_date}까지 {days}일 남았습니다."


if __name__ == "__main__":
    lines = []

    def check(tool_to_call, args, note=""):
        lines.append(f"[{tool_to_call.name}] {args} {note}\n{tool_to_call.invoke(args)}\n")

    check(find_special_days, {"year": 2026, "month": 12})
    check(find_special_days, {"year": 2027, "month": 2})
    check(find_special_days, {"year": 2027, "month": 5, "kind": "기념일"})
    check(find_special_days, {"year": 2026, "month": 11})
    check(find_special_days, {"year": 2030, "month": 1})
    check(find_special_days, {"year": 2026, "month": 13})
    check(find_special_days, {"year": 2026, "month": 12, "kind": "절기"})
    for text in ("2026-12-25", str(date.today()), "2026-12-01", "2026-02-30", "내일"):
        check(days_until, {"target_date": text})

    december = {"year": 2026, "month": 12}
    key = os.environ.pop("DATA_GO_KR_KEY")
    check(find_special_days, december, "(키가 없을 때)")
    os.environ["DATA_GO_KR_KEY"] = "wrong"
    check(find_special_days, december, "(키가 틀렸을 때)")
    os.environ["DATA_GO_KR_KEY"] = key
    API_URL = "https://no-such-host.invalid"
    check(find_special_days, december, "(연결이 안 될 때)")

    result = "\n".join(lines)
    print(result)
    (HERE / "outputs" / "step1_day_tools.txt").write_text(result, encoding="utf-8")
