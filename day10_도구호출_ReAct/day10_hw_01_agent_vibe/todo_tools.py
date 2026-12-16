"""2단계: 할 일을 todos.db 에 등록하는 도구와 조회하는 도구입니다.

전체 조회만: uv run python todo_tools.py
확인 목록 전체(실행할 때마다 할 일 둘이 더해집니다): uv run python todo_tools.py add
"""

import sqlite3
import sys
from contextlib import closing
from typing import Optional

from langchain_core.tools import tool

from day_tools import check_date
from settings import HERE

DB_PATH = HERE / "todos.db"


def run_sql(sql, values=()):
    """todos.db 에 SQL 하나를 실행하고 (새 번호, 찾은 행 목록)을 돌려줍니다."""
    with closing(sqlite3.connect(DB_PATH)) as connection, connection:  # 끝나면 저장하고 닫습니다
        connection.execute(
            "CREATE TABLE IF NOT EXISTS todos (id INTEGER PRIMARY KEY, title TEXT NOT NULL, due_date TEXT NOT NULL)"
        )
        cursor = connection.execute(sql, values)
        return cursor.lastrowid, cursor.fetchall()


@tool
def add_todo(title: str, due_date: Optional[str] = None) -> str:
    """할 일 하나를 날짜와 함께 등록합니다. due_date 는 YYYY-MM-DD 이고, 사용자가 날짜를 말하지 않았으면 지어내지 말고 비웁니다."""
    if not title.strip():
        return "할 일의 내용이 비어 있어 등록하지 않았습니다. 무엇을 할지 사용자에게 물어보세요."
    if not due_date:
        return f"날짜가 없어 '{title}'을(를) 등록하지 않았습니다. 언제 할지 사용자에게 물어보세요."
    problem = check_date(due_date)
    if problem:
        return f"등록하지 않았습니다. {problem}"
    todo_id, _ = run_sql("INSERT INTO todos (title, due_date) VALUES (?, ?)", (title, due_date))
    return f"할 일 {todo_id}번을 등록했습니다: {due_date} {title}"


@tool
def list_todos(start_date: Optional[str] = None, end_date: Optional[str] = None) -> str:
    """등록한 할 일을 날짜순으로 봅니다. start_date 부터 end_date 까지(YYYY-MM-DD, 양 끝 포함) 찾습니다. 하루만 보려면 둘을 같은 날로 넣고, 전체를 보려면 둘 다 비웁니다."""
    for text in (start_date, end_date):
        problem = check_date(text) if text else None
        if problem:
            return problem
    if start_date and end_date and start_date > end_date:
        return f"시작일 {start_date}이(가) 끝일 {end_date}보다 늦습니다. 두 날짜를 확인해 주세요."
    _, rows = run_sql(
        "SELECT id, title, due_date FROM todos WHERE due_date BETWEEN ? AND ? ORDER BY due_date, id",
        (start_date or "0000-01-01", end_date or "9999-12-31"),  # 비운 쪽은 제한을 두지 않습니다
    )
    period = f"{start_date or '처음'}부터 {end_date or '끝'}까지" if start_date or end_date else "전체"
    if not rows:
        return f"{period} 기간에 등록된 할 일이 없습니다."
    return f"{period} 할 일 {len(rows)}건\n" + "\n".join(f"{todo_id}번 {due} {title}" for todo_id, title, due in rows)


if __name__ == "__main__":
    if sys.argv[1:] != ["add"]:
        print(list_todos.invoke({}))
        sys.exit()

    lines = []
    for tool_to_call, args in (
        (add_todo, {"title": "자기소개서 쓰기", "due_date": "2026-12-20"}),
        (add_todo, {"title": "면접 영상 보기", "due_date": "2026-12-25"}),
        (add_todo, {"title": "모의 면접", "due_date": "2026-02-30"}),
        (add_todo, {"title": "모의 면접", "due_date": "다음 주"}),
        (add_todo, {"title": "이력서 사진 찍기"}),
        (add_todo, {"title": " ", "due_date": "2026-12-20"}),
        (list_todos, {}),
        (list_todos, {"start_date": "2026-12-01", "end_date": "2026-12-31"}),
        (list_todos, {"start_date": "2026-12-25", "end_date": "2026-12-25"}),
        (list_todos, {"start_date": "2026-12-18", "end_date": "2026-12-18"}),
        (list_todos, {"start_date": "2026-12-31", "end_date": "2026-12-01"}),
    ):
        lines.append(f"[{tool_to_call.name}] {args}\n{tool_to_call.invoke(args)}\n")
    result = "\n".join(lines)
    print(result)
    (HERE / "outputs" / "step2_todo_tools.txt").write_text(result, encoding="utf-8")
