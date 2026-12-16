"""6단계: 같은 둘째 질문을 대화 기록을 넘길 때와 안 넘길 때 각각 물어 답을 견줍니다.

실행(하루 검색 횟수를 1번쯤 씁니다. 할 일은 임시 DB 에 저장합니다): uv run python compare_history.py
"""

import tempfile
from pathlib import Path

import todo_tools
from agent import ask, build_agent, show_messages
from settings import HERE

agent = build_agent()
first = ask(agent, "면접 꿀팁 영상 하나만 찾아 줘")
blocks = [f"[첫 질문]\n{show_messages(first)}"]
for name, history in (("대화 기록을 넘길 때", first), ("대화 기록을 안 넘길 때", [])):
    with tempfile.TemporaryDirectory() as folder:
        todo_tools.DB_PATH = Path(folder) / "todos.db"
        messages = ask(agent, "그 영상 보기를 크리스마스 할 일로 등록해 줘", history)
        saved = todo_tools.list_todos.invoke({})
    blocks.append(f"[{name}]\n{show_messages(messages[len(history):])}\n저장된 할 일: {saved}")
result = "\n\n".join(blocks)
print(result)
(HERE / "outputs" / "step6_history.txt").write_text(result, encoding="utf-8")
