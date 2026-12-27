"""대표 요청 1을 단일 에이전트와 수퍼바이저에 세 번씩 넣어 모델 호출 수, 토큰, 시간을 재고 판사 모델로 일정표를 채점합니다.

이 폴더에서 실행합니다: uv run python tests/test_comparison.py
"""

import os
import re
import sys
import time
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # 이 과제 폴더
sys.stdout.reconfigure(encoding="utf-8")  # Windows 에서도 모든 글자를 출력할 수 있게 합니다
sys.path.insert(0, str(HERE))  # 과제 폴더의 파이썬 파일을 가져올 수 있게 합니다

from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from single_agent import make_single_agent
from specialists import RECURSION_LIMIT
from supervisor import make_supervisor
from travel_tools import ALL_TOOLS, travel_guide

REQUEST = "이번 주 금요일부터 2박 3일 도쿄 여행을 가. 항공권 빼고 예산 80만 원이야. 비 오는 날은 실내 위주로 일정 짜 줘."
SINGLE, SUPERVISOR = "단일 에이전트", "수퍼바이저"
MAKERS = {SINGLE: make_single_agent, SUPERVISOR: make_supervisor}
ROUNDS = 3
TODAY = date.today()
FRIDAY = TODAY + timedelta(days=(4 - TODAY.weekday()) % 7)
DAYS = [str(FRIDAY + timedelta(days=i)) for i in range(3)]
TOOL_NAMES = {tool.name for tool in ALL_TOOLS}  # 에이전트 도구를 뺀 제공 도구 넷


class UsageRecorder(BaseCallbackHandler):
    """모델이 불릴 때마다 부른 에이전트와 토큰을, 제공 도구가 끝날 때마다 결과를 적습니다. 스페셜리스트 안에서 부른 것도 적힙니다."""

    def __init__(self):
        self.names, self.calls, self.tools = {}, [], []

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        self.names[run_id] = (metadata or {}).get("lc_agent_name")

    def on_llm_end(self, response, *, run_id, **kwargs):
        usage = response.generations[0][0].message.usage_metadata
        self.calls.append((self.names[run_id], usage["input_tokens"], usage["output_tokens"]))

    def on_tool_end(self, output, **kwargs):
        if output.name in TOOL_NAMES:
            self.tools.append((output.name, output.content))


class Item(BaseModel):
    score: int = Field(ge=1, le=5, description="1~5점")
    reason: str = Field(description="점수를 준 이유. 일정표의 어느 부분인지 한국어 한두 문장으로")


class Judgement(BaseModel):
    weather: Item = Field(description="날씨 정확성")
    money: Item = Field(description="금액 정확성")
    places: Item = Field(description="장소 근거")
    request: Item = Field(description="요청 반영")
    usefulness: Item = Field(description="일정의 쓸모")


CRITERIA = {"weather": "날씨 정확성", "money": "금액 정확성", "places": "장소 근거", "request": "요청 반영", "usefulness": "일정의 쓸모"}

JUDGE_PROMPT = """너는 여행 일정표를 채점하는 심사위원이다. 사용자 요청, 도구 결과, 일정표를 읽고 다섯 기준에 각각 1~5점을 준다.
도구 결과만 사실로 보고, 네가 아는 지식으로 맞다고 하지 않는다. 길이가 길다고 점수를 더 주지 않는다. 먼저 틀린 곳을 찾고 점수를 정한다.
- 날씨 정확성: 5 날짜별 날씨, 기온, 강수 확률이 도구 결과와 모두 같다 / 3 빠진 값이나 작은 차이가 있다 / 1 틀리거나 지어낸 날씨가 있다
- 금액 정확성: 5 총예산, 1박 숙소 예산, 하루 경비, 적힌 가격이 모두 도구 결과와 같다 / 3 빠진 금액이 있다 / 1 틀리거나 지어낸 금액이 있다
- 장소 근거: 5 장소와 설명이 모두 여행 안내에 있다 / 3 장소는 있지만 설명 일부가 안내에 없다 / 1 안내에 없는 장소가 있다
- 요청 반영: 5 날짜와 기간, 예산, 비 오는 날 실내 위주를 모두 지켰다 / 3 하나를 일부만 지켰다 / 1 둘 이상 어겼다
- 일정의 쓸모: 5 날마다 오전, 오후, 저녁이 분명하고 겹치는 곳 없이 그대로 따라갈 수 있다 / 3 빈 시간이나 겹치는 곳, 장소 대신 음식만 적은 시간이 있다 / 1 따라가기 어렵다"""

judge = ChatOpenAI(model="gpt-6-luna", base_url="https://api.timelyrouter.ai/v1",
                   api_key=os.getenv("TIMELY_API_KEY")).with_structured_output(Judgement)

report = []


def show(text):
    print(text, flush=True)
    report.append(text)


def plain(text):
    return text.replace(",", "")


def run(name):
    """대표 요청 1을 한 번 실행해 잰 값, 도구 결과, 일정표를 돌려줍니다."""
    recorder = UsageRecorder()
    agent = MAKERS[name]()
    start = time.perf_counter()
    result = agent.invoke({"messages": [("user", REQUEST)]}, {"recursion_limit": RECURSION_LIMIT, "callbacks": [recorder]})
    seconds = time.perf_counter() - start
    return {"name": name, "agents": Counter(call[0] for call in recorder.calls), "tools": recorder.tools, "itinerary": result["messages"][-1].content,
            "numbers": [len(recorder.calls), sum(c[1] for c in recorder.calls), sum(c[2] for c in recorder.calls), seconds]}


def grade(record):
    """판사 모델에 요청, 도구 결과, 일정표만 넘겨 채점합니다. 누가 썼는지는 알려 주지 않습니다."""
    results = "\n\n".join(f"[{name}]\n{content}" for name, content in sorted(set(record["tools"])))
    return judge.invoke([("system", JUDGE_PROMPT),
                         ("user", f"오늘: {TODAY}\n\n# 사용자 요청\n{REQUEST}\n\n# 도구 결과\n{results}\n\n# 일정표\n{record['itinerary']}")])


def check(record):
    """코드로 확인한 것 가운데 실패한 것의 목록을 돌려줍니다."""
    text, tools = plain(record["itinerary"]), record["tools"]
    forecast = "\n".join(c for n, c in tools if n == "get_forecast")
    totals = re.findall(r"= ([\d,]+) JPY", "\n".join(c for n, c in tools if n == "convert_currency"))
    total = int(plain(totals[0])) if totals else 0
    failed = []
    if {n for n, _ in tools} != TOOL_NAMES:
        failed.append(f"부르지 않은 도구 {sorted(TOOL_NAMES - {n for n, _ in tools})}")
    for day in DAYS:
        found = re.search(rf"{day}: .*?최고 (-?[\d.]+)도, 최저 (-?[\d.]+)도", forecast)
        if not found:
            failed.append(f"{day} 예보를 받지 않음")
        elif not all(value in text for value in found.groups()):
            failed.append(f"{day} 기온이 일정표에 없음")
        if not re.search(rf"{day}|{int(day[5:7])}월 {int(day[8:])}일", text):
            failed.append(f"{day} 날짜가 일정표에 없음")
    for label, amount in (("총예산", total), ("1박 숙소 예산", round(total * 0.5 / 2)), ("하루 경비", round(total * 0.5 / 3))):
        if not amount or str(amount) not in text:
            failed.append(f"{label} {amount:,}엔이 일정표에 없음")
    return failed


def table(headers, rows):
    show("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers))
    for row in rows:
        show("| " + " | ".join(str(value) for value in row) + " |")


for section in ("See", "Do", "Eat", "Sleep"):
    travel_guide.invoke({"city": "Tokyo", "section": section})  # 먼저 받아 두어 양쪽의 캐시 조건을 맞춥니다

records = []
for number in range(ROUNDS):
    for name in (SINGLE, SUPERVISOR) if number % 2 == 0 else (SUPERVISOR, SINGLE):  # 먼저 실행하는 쪽을 번갈아 바꿉니다
        print(f"{number + 1}회차 {name} 실행", flush=True)
        records.append({"round": number + 1, **run(name)})
for record in records:
    print(f"{record['round']}회차 {record['name']} 채점", flush=True)
    record["judgement"] = grade(record)
    record["scores"] = [getattr(record["judgement"], key).score for key in CRITERIA]
records.sort(key=lambda record: (record["name"], record["round"]))

show(f"# 단일 에이전트와 수퍼바이저 비교({TODAY})\n\n요청: {REQUEST}\n\n## 잰 값\n")
rows, averages = [], {}
for name in MAKERS:
    mine = [record for record in records if record["name"] == name]
    for record in mine:
        calls, tokens_in, tokens_out, seconds = record["numbers"]
        rows.append([name, record["round"], calls, f"{tokens_in:,}", f"{tokens_out:,}", f"{seconds:.1f}"])
    calls, tokens_in, tokens_out, seconds = [sum(column) / ROUNDS for column in zip(*(record["numbers"] for record in mine))]
    rows.append([f"**{name}**", "**평균**", f"{calls:.1f}", f"{tokens_in:,.0f}", f"{tokens_out:,.0f}", f"{seconds:.1f}"])
table(["누가", "회차", "모델 호출", "입력 토큰", "출력 토큰", "걸린 시간(초)"], rows)
show("\n모델을 부른 에이전트\n")
for record in records:
    show(f"- {record['name']} {record['round']}회차: " + ", ".join(f"{agent} {count}번" for agent, count in record["agents"].items()))

show("\n## 판사 모델(gpt-6-luna)의 점수\n")
rows = []
for name in MAKERS:
    mine = [record for record in records if record["name"] == name]
    rows += [[name, record["round"], *record["scores"], sum(record["scores"])] for record in mine]
    means = [sum(column) / ROUNDS for column in zip(*(record["scores"] for record in mine))]
    rows.append([f"**{name}**", "**평균**", *(f"{mean:.1f}" for mean in means), f"{sum(means):.1f}"])
table(["누가", "회차", *CRITERIA.values(), "총점(25)"], rows)

show("\n## 점수를 준 이유")
for record in records:
    show(f"\n### {record['name']} {record['round']}회차\n")
    for key, label in CRITERIA.items():
        item = getattr(record["judgement"], key)
        show(f"- {label} {item.score}점: {item.reason}")

show("\n## 코드로 확인한 것\n")
for record in records:
    show(f"- {record['name']} {record['round']}회차: " + ("모두 통과" if not (failed := check(record)) else "실패 - " + ", ".join(failed)))

show("\n## 일정표")
for record in records:
    show(f"\n<details><summary>{record['name']} {record['round']}회차</summary>\n\n{record['itinerary']}\n\n</details>")
(HERE / "outputs" / "comparison.md").write_text("\n".join(report) + "\n", encoding="utf-8")
print("\n저장: outputs/comparison.md")
