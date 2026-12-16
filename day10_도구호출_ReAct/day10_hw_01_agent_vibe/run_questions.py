"""5단계: README 05절 5단계에 적은 질문을 에이전트에 하나씩 넣고 도구 호출 순서를 모읍니다.

실행(유튜브 검색이 들어간 질문만큼 하루 검색 횟수를 씁니다): uv run python run_questions.py
"""

import re
import tempfile
from pathlib import Path

import todo_tools
from agent import ask, build_agent, show_messages
from settings import HERE


def tool_order(messages):
    """메시지 목록에서 부른 도구 이름을 차례로 이어 돌려줍니다."""
    names = [call["name"] for message in messages if message.type == "ai" for call in message.tool_calls]
    return " -> ".join(names) or "없음"


if __name__ == "__main__":
    readme = (HERE / "README.md").read_text(encoding="utf-8")
    questions = re.findall(r"^\d+\. 질문:\s*(\S.*)$", readme, flags=re.MULTILINE)
    agent = build_agent()
    blocks = []
    for number, question in enumerate(questions, start=1):
        with tempfile.TemporaryDirectory() as folder:  # 앞 질문에서 등록한 할 일이 섞이지 않게 질문마다 새로 만듭니다
            todo_tools.DB_PATH = Path(folder) / "todos.db"
            todo_tools.add_todo.invoke({"title": "자기소개서 쓰기", "due_date": "2026-12-20"})
            todo_tools.add_todo.invoke({"title": "면접 영상 보기", "due_date": "2026-12-25"})
            messages = ask(agent, question)
        blocks.append(f"{number}. 실제 순서: {tool_order(messages)}\n{show_messages(messages)}")
        print(blocks[-1], end="\n\n")
    (HERE / "outputs" / "step5_questions.txt").write_text("\n\n".join(blocks), encoding="utf-8")
