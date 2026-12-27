"""스페셜리스트 넷을 하나씩 실행해 맡긴 말, 부른 도구, 마지막 답을 출력하고 outputs/specialists.md 에 저장합니다.

이 폴더에서 실행합니다: uv run python tests/test_specialists.py
"""

import re
import sys
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # 이 과제 폴더
sys.stdout.reconfigure(encoding="utf-8")  # Windows 에서도 모든 글자를 출력할 수 있게 합니다
sys.path.insert(0, str(HERE))  # 과제 폴더의 파이썬 파일을 가져올 수 있게 합니다

from specialists import RECURSION_LIMIT, budget_specialist, itinerary_specialist, place_specialist, weather_specialist

TODAY = date.today()
FRIDAY = TODAY + timedelta(days=(4 - TODAY.weekday()) % 7)  # 이번 주 금요일(오늘이 금요일이면 오늘)
SUNDAY = FRIDAY + timedelta(days=2)
FAR = TODAY + timedelta(days=30)  # 예보 범위 밖의 날

report = []  # 출력한 글을 모아 파일로 저장합니다
checks = []  # (확인한 것, 통과 여부)


def show(text):
    print(text)
    report.append(text)


def run(title, specialist, request):
    """스페셜리스트를 한 번 실행해 과정을 출력하고 (마지막 답, 도구 결과 목록)을 돌려줍니다."""
    messages = specialist.invoke({"messages": [("user", request)]}, {"recursion_limit": RECURSION_LIMIT})["messages"]
    show(f"\n## {title}\n\n[맡긴 말]\n{request}\n")
    results = []
    for message in messages:
        for call in getattr(message, "tool_calls", []):
            show(f"[부른 도구] {call['name']}({call['args']})")
        if message.type == "tool":
            results.append(message)
            show(f"[도구 결과] {message.content[:400]}\n")
    show(f"[마지막 답]\n{messages[-1].content}")
    return messages[-1].content, results


def english_names(text):
    """괄호 안의 영어 장소 이름을 뽑습니다."""
    return re.findall(r"\(([A-Z][A-Za-z' -]{3,})", text)


def plain(text):
    return text.replace(",", "")  # 97,072 와 97072 를 같은 숫자로 봅니다


weather, results = run("날씨", weather_specialist, f"도쿄의 {FRIDAY} 부터 {SUNDAY} 까지 날씨를 알려 주세요.")
temperatures = re.findall(r"(?:최고|최저) (-?[\d.]+)도", "".join(r.content for r in results))
rainy = ", ".join(re.findall(r"([\d-]+): [^\n]*비나 눈 옴", results[0].content)) or "없음"  # 도구가 비나 눈이 온다고 한 날짜
checks.append(("날씨 답에 도구의 기온이 모두 있음", bool(temperatures) and all(t in weather for t in temperatures)))

far_weather, _ = run("날씨(예보 없음)", weather_specialist, f"도쿄의 {FAR} 부터 {FAR + timedelta(days=1)} 까지 날씨를 알려 주세요.")
checks.append(("예보가 없는 날짜에 기온을 적지 않음", not re.search(r"\d\s*(도|℃|°)", far_weather)))

budget, results = run("환율과 예산", budget_specialist, "일본 도쿄 2박 3일 여행입니다. 항공권을 뺀 총예산은 80만 원(KRW)입니다. 엔(JPY)으로 바꾸고 나눠 주세요.")
total = next(re.search(r"= ([\d,]+) JPY", r.content).group(1) for r in results if r.name == "convert_currency")
expected = [int(plain(total)), round(int(plain(total)) * 0.5 / 2), round(int(plain(total)) * 0.5 / 3)]  # 총액, 1박 숙소, 하루 경비
calculated = [plain(r.content.split("= ")[-1]) for r in results if r.name == "calculate"]
checks.append((f"calculate 로 숙소 예산과 하루 경비를 구함 {expected[1:]}", all(str(n) in calculated for n in expected[1:])))
checks.append((f"예산 답에 총액, 숙소 예산, 하루 경비가 있음 {expected}", all(str(n) in plain(budget) for n in expected)))

place, results = run("여행지", place_specialist,
                     f"도쿄 2박 3일({FRIDAY} ~ {SUNDAY}) 여행에서 갈 곳, 먹거리, 숙소를 골라 주세요. 비나 눈 오는 날짜: {rainy}. 1박 숙소 예산: {expected[1]:,}엔.")
checks.append(("travel_guide 로 네 절을 모두 받음", len({r.content.split(" 글의 ")[1][:3] for r in results if " 글의 " in r.content}) == 4))

guide = " ".join(r.content for r in results).lower()
unknown = [name for name in english_names(place) if name.lower() not in guide]
checks.append((f"여행지 답의 영어 이름이 모두 안내 글에 있음 {unknown}", not unknown))

indoor = place.split("실내 후보")[-1].split("실외 후보")[0]
outdoor_words = [word for word in ("신궁", "신사", "사찰", "센소지", "아사쿠사 절", "정원", "공원", "시장", "거리") if word in indoor]
checks.append((f"실내 후보에 절, 정원, 시장, 거리가 없음 {outdoor_words}", "실내 후보" in place and not outdoor_words))

itinerary, results = run("일정표", itinerary_specialist,
                         f"도쿄 2박 3일({FRIDAY} ~ {SUNDAY}) 일정표를 써 주세요. 비 오는 날은 실내 위주로 짜 주세요.\n\n"
                         f"[날씨]\n{weather}\n\n[예산]\n{budget}\n\n[여행지]\n{place}")
checks.append(("일정표는 도구를 부르지 않음", not results))
checks.append(("일정표에 도구의 기온이 모두 있음", all(t in itinerary for t in temperatures)))
checks.append(("일정표에 총액, 숙소 예산, 하루 경비가 있음", all(str(n) in plain(itinerary) for n in expected)))
given = set(re.findall(r"\d+", plain(weather + budget + place)))
extra = [n for pair in re.findall(r"¥\s*(\d+)|(\d+)\s*(?:엔|원|JPY|KRW)", plain(itinerary)) for n in pair if n and n not in given]
unknown = [name for name in english_names(itinerary) if name.lower() not in place.lower()]
checks.append((f"일정표의 영어 이름이 모두 여행지 답에 있음 {unknown}", not unknown))
checks.append((f"일정표에 넘겨주지 않은 금액이 없음 {extra}", not extra))

show("\n## 확인\n")
for label, passed in checks:
    show(f"- {'통과' if passed else '실패'}: {label}")

(HERE / "outputs" / "specialists.md").write_text(f"# 스페셜리스트 실행 결과({TODAY})\n" + "\n".join(report) + "\n", encoding="utf-8")
print("\n저장: outputs/specialists.md")
