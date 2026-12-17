"""4단계 저장 확인: 3단계 그래프에 SqliteSaver 를 달고 회사와 직무를 넣어 면접관을 고른 뒤, checkpoint.db 의 테이블과 새 연결로 읽은 상태를 보입니다.

이 폴더에서 실행합니다: uv run python step4_check_saver.py
"""

import sqlite3

from langchain_core.messages import HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from interview_graph import HERE, build_graph

DB = HERE / "checkpoint.db"
CONFIG = {"configurable": {"thread_id": "step4-check"}}

if __name__ == "__main__":
    # 첫 연결: 회사, 직무와 첫 말을 넣어 면접관을 고릅니다
    conn = sqlite3.connect(DB, check_same_thread=False)
    graph = build_graph(SqliteSaver(conn))
    graph.invoke({"messages": [HumanMessage("압박 면접으로 할래")], "company": "업스테이지", "job": "데이터 엔지니어",
                  "interviewer": None, "round": 0, "questions": [], "scores": [], "report": None}, CONFIG)
    conn.close()

    # 새 연결: 테이블과 같은 thread_id 의 상태를 읽습니다
    conn = sqlite3.connect(DB, check_same_thread=False)
    tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    print("checkpoint.db 테이블:", tables)
    for table in tables:
        columns = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
        count = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        print(f"  {table}: 열 {columns}, 행 {count}개")
    threads = [row[0] for row in conn.execute("SELECT DISTINCT thread_id FROM checkpoints")]
    print("저장된 thread_id:", threads)

    values = build_graph(SqliteSaver(conn)).get_state(CONFIG).values
    print("\n[새 연결로 읽은 상태]")
    for key in ("company", "job", "interviewer", "round", "scores"):
        print(f"  {key}: {values.get(key)!r}")
    print(f"  messages: {len(values['messages'])}개, 마지막: {values['messages'][-1].content}")
    conn.close()
