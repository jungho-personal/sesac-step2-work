"""대표 요청 1에 이어 요청 4를 보내 둘째 날 오후만 바뀌는지, 정보가 모자라면 되묻는지 확인하고 outputs/conversation.md 에 저장합니다.

이 폴더에서 실행합니다: uv run python tests/test_conversation.py
"""

import re
import sys
from datetime import date, timedelta
from difflib import ndiff
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # 이 과제 폴더
sys.stdout.reconfigure(encoding="utf-8")  # Windows 에서도 모든 글자를 출력할 수 있게 합니다
sys.path.insert(0, str(HERE))  # 과제 폴더의 파이썬 파일을 가져올 수 있게 합니다

from langgraph.checkpoint.memory import InMemorySaver

from supervisor import RECURSION_LIMIT, make_supervisor

FIRST = "이번 주 금요일부터 2박 3일 도쿄 여행을 가. 항공권 빼고 예산 80만 원이야. 비 오는 날은 실내 위주로 일정 짜 줘."
CHANGE = "둘째 날 오후는 쇼핑 위주로 바꿔 줘."
TODAY = date.today()
SECOND_DAY = TODAY + timedelta(days=(4 - TODAY.weekday()) % 7 + 1)

supervisor = make_supervisor(InMemorySaver())  # 테스트 대화는 파일에 남기지 않습니다
report, checks = [], []


def show(text):
    print(text)
    report.append(text)


def send(thread_id, request):
    """그 대화에 말을 보내고 (이번에 부른 스페셜리스트, 최종 답, 도구 답)을 돌려줍니다."""
    config = {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}
    messages = supervisor.invoke({"messages": [("user", request)]}, config)["messages"]
    last_user = max(i for i, m in enumerate(messages) if m.type == "human")
    new = messages[last_user + 1:]
    called = [call["name"] for m in new for call in getattr(m, "tool_calls", [])]
    show(f"\n## [{thread_id}] {request}\n\n부른 순서: {' -> '.join(called) or '없음'}\n\n{messages[-1].content}")
    return called, messages[-1].content, " ".join(m.content for m in new if m.type == "tool")


def lines(text):
    return [line.strip() for line in text.splitlines() if line.strip()]


_, before, _ = send("이어서", FIRST)
called, after, places = send("이어서", CHANGE)
changed = [line for line in ndiff(lines(before), lines(after)) if line[0] in "+-"]
show("\n바뀐 줄\n" + "\n".join(changed))
removed, added = [c[2:] for c in changed if c[0] == "-"], [c[2:] for c in changed if c[0] == "+"]
day_two = after.split(str(SECOND_DAY))[-1].split(str(SECOND_DAY + timedelta(days=1)))[0]
only_afternoon = len(removed) == len(added) == 1 and "오후" in removed[0] and "오후" in added[0] and added[0] in lines(day_two)
checks.append(("요청 4: 둘째 날 오후 한 줄만 바뀜", only_afternoon))
words = [w for w in re.findall(r"[가-힣]{2,}", "".join(added)) if w not in ("오후", "쇼핑", "위주", "위주로")]
checks.append((f"요청 4: 바꾼 줄에 여행지 답에 있는 이름이 있음 {words[:3]}", any(w in places for w in words)))
checks.append(("요청 4: 여행지 스페셜리스트만 부름", called == ["ask_place_specialist"]))
for thread_id, request in (("새 대화 1", CHANGE), ("새 대화 2", "오사카 여행 일정 짜 줘.")):
    called, answer, _ = send(thread_id, request)
    checks.append((f"{thread_id}: 부르지 않고 되물음", not called and "## 20" not in answer))
called, answer, _ = send("새 대화 3", "이번 주 토요일 도쿄 날씨만 알려 줘.")
checks.append(("새 대화 3: 날씨는 되묻지 않고 답함", called == ["ask_weather_specialist"]))

show("\n## 확인\n")
for label, passed in checks:
    show(f"- {'통과' if passed else '실패'}: {label}")
(HERE / "outputs" / "conversation.md").write_text(f"# 대화 실행 결과({TODAY})\n" + "\n".join(report) + "\n", encoding="utf-8")
print("\n저장: outputs/conversation.md")
