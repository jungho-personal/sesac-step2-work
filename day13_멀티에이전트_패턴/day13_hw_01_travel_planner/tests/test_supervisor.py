"""대표 요청 1~3번을 수퍼바이저에 넣어 누구에게 무엇을 맡겼고 어떤 답을 받았는지 순서대로 출력하고 outputs/ 에 저장합니다.

이 폴더에서 실행합니다: uv run python tests/test_supervisor.py
"""

import re
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # 이 과제 폴더
sys.stdout.reconfigure(encoding="utf-8")  # Windows 에서도 모든 글자를 출력할 수 있게 합니다
sys.path.insert(0, str(HERE))  # 과제 폴더의 파이썬 파일을 가져올 수 있게 합니다

from supervisor import RECURSION_LIMIT, date_table, make_supervisor

REQUESTS = ["이번 주 금요일부터 2박 3일 도쿄 여행을 가. 항공권 빼고 예산 80만 원이야. 비 오는 날은 실내 위주로 일정 짜 줘.",
            "다음 달 셋째 주말에 오사카 1박 2일, 항공권 빼고 예산 50만 원으로 일정 짜 줘.",
            "이번 주 토요일 도쿄 날씨만 알려 줘."]
WEATHER, BUDGET, PLACE, ITINERARY = [f"ask_{name}_specialist" for name in ("weather", "budget", "place", "itinerary")]

report, checks = [], []  # 저장할 글, (확인한 것, 통과 여부)


def show(text):
    print(text)
    report.append(text)


def plain(text):
    return str(text).replace(",", "")  # 97,072 와 97072 를 같은 숫자로 봅니다


def temperatures(text):
    return re.findall(r"(-?\d+(?:\.\d+)?)\s*(?:도(?!쿄)|℃|°)", text)


def nightly(budget_answer):
    """예산 답에서 1박 숙소 예산 숫자를 찾습니다."""
    return re.search(r"1박 숙소 예산\D*?(\d{4,})", plain(budget_answer)).group(1)


def run(number):
    """대표 요청 하나를 실행해 부른 순서대로 출력하고 (부른 목록, 최종 답)을 돌려줍니다. 부른 것은 {name, args, answer} 입니다."""
    request = REQUESTS[number - 1]
    messages = make_supervisor().invoke({"messages": [("user", request)]}, {"recursion_limit": RECURSION_LIMIT})["messages"]
    answers = {m.tool_call_id: m.content for m in messages if m.type == "tool"}
    calls = []
    show(f"\n## 대표 요청 {number}\n\n{request}")
    for step, message in enumerate((m for m in messages if getattr(m, "tool_calls", None)), 1):
        for call in message.tool_calls:  # 한 단계에 여럿이면 함께 부른 것입니다
            calls.append({"name": call["name"], "args": call["args"], "answer": answers[call["id"]]})
            show(f"\n### {step}단계: {call['name']}\n")
            for key, value in call["args"].items():
                show(f"- {key}: {value}")
            show(f"\n[받은 답]\n{answers[call['id']]}")
    show(f"\n### 최종 답\n\n{messages[-1].content}")
    show("\n부른 순서: " + " -> ".join(call["name"] for call in calls))
    return calls, messages[-1].content


def find(calls, name):
    """그 스페셜리스트를 부른 기록을 돌려줍니다. 부르지 않았으면 빈 값입니다."""
    return next((call for call in calls if call["name"] == name), {"args": {}, "answer": ""})


def check(label, passed):
    checks.append((label, bool(passed)))


for today, friday, weekend in ((date(2026, 12, 27), "2027-01-01", "2027-01-16"), (date(2026, 12, 30), "2027-01-01", "2027-01-16"),
                               (date(2027, 2, 9), "2027-02-12", "2027-03-20")):
    table = date_table(today)
    check(f"날짜 표({today}): 이번 주 금요일 {friday}, 다음 달 셋째 주말 {weekend}",
          f"이번 주 금요일 = {friday}\n" in table and f"다음 달 셋째 주말 = {weekend} ~" in table)

TODAY = date.today()
FRIDAY = TODAY + timedelta(days=(4 - TODAY.weekday()) % 7)
SATURDAY = TODAY + timedelta(days=(5 - TODAY.weekday()) % 7)
next_first = (TODAY.replace(day=1) + timedelta(days=32)).replace(day=1)
THIRD = next_first + timedelta(days=(5 - next_first.weekday()) % 7 + 14)  # 다음 달 셋째 토요일

for number, start, end, total in ((1, FRIDAY, FRIDAY + timedelta(days=2), 800000), (2, THIRD, THIRD + timedelta(days=1), 500000)):
    calls, final = run(number)
    names = [call["name"] for call in calls]
    weather, budget, place, itinerary = [find(calls, name) for name in (WEATHER, BUDGET, PLACE, ITINERARY)]
    check(f"요청 {number}: 넷을 한 번씩, 여행지와 일정표 순서로 부름", set(names[:2]) == {WEATHER, BUDGET} and names[2:] == [PLACE, ITINERARY])
    nights = (end - start).days
    check(f"요청 {number}: 첫날이 {start}, {nights}박", all((c["args"].get("start_date"), c["args"].get("nights")) == (str(start), nights) for c in (weather, place, itinerary)))
    check(f"요청 {number}: 예산 {total:,}원, {nights}박", (budget["args"].get("total_krw"), budget["args"].get("nights")) == (total, nights))
    check(f"요청 {number}: 최종 답에 여행 날짜가 모두 있음", all(re.search(rf"{day}|{day.month}월 {day.day}일", final) for day in (start + timedelta(days=i) for i in range(nights + 1))))
    check(f"요청 {number}: 1박 숙소 예산을 여행지에 전함", nightly(budget["answer"]) in plain(place["args"].get("nightly_budget", "")))
    check(f"요청 {number}: 최종 답에 1박 숙소 예산이 있음", nightly(budget["answer"]) in plain(final))
    given = set(re.findall(r"\d+", plain("".join(c["answer"] for c in calls[:3]))))
    extra = [n for pair in re.findall(r"¥\s*(\d+)|(\d+)\s*(?:엔|원|JPY|KRW)", plain(final)) for n in pair if n and n not in given]
    check(f"요청 {number}: 최종 답에 받지 않은 금액이 없음 {extra}", not extra)
    check(f"요청 {number}: 최종 답의 기온이 날씨 답과 같음", set(temperatures(final)) == set(temperatures(weather["answer"])))
    if number == 1:
        rainy = re.findall(r"\d{4}-\d\d-\d\d", weather["answer"].split("비나 눈 오는 날짜")[-1])
        check(f"요청 1: 비 오는 날짜 {rainy} 를 여행지에 전함", all(day in place["args"].get("rainy_dates", "") for day in rainy))
        (HERE / "outputs" / "tokyo_itinerary.md").write_text(final + "\n", encoding="utf-8")
    else:
        check("요청 2: 여행지에 예보 없음을 전함", "예보 없음" in place["args"].get("rainy_dates", ""))
        check("요청 2: 최종 답에 2박이나 3일이 섞이지 않음", not re.search(r"2박|(?<!\d)3일", final))
        check("요청 2: 최종 답에 예보가 없다고 밝힘", re.search(r"예보[^\n]{0,20}(없|않)", final))

calls, final = run(3)
check("요청 3: 날씨만 한 번 부름", [call["name"] for call in calls] == [WEATHER])
check(f"요청 3: 날짜가 {SATURDAY}", (calls[0]["args"].get("start_date"), calls[0]["args"].get("nights")) == (str(SATURDAY), 0))
check("요청 3: 최종 답의 기온이 날씨 답과 같음", temperatures(final) and set(temperatures(final)) == set(temperatures(calls[0]["answer"])))

show("\n## 확인\n")
for label, passed in checks:
    show(f"- {'통과' if passed else '실패'}: {label}")
(HERE / "outputs" / "supervisor.md").write_text(f"# 수퍼바이저 실행 결과({TODAY})\n" + "\n".join(report) + "\n", encoding="utf-8")
print("\n저장: outputs/supervisor.md, outputs/tokyo_itinerary.md")
