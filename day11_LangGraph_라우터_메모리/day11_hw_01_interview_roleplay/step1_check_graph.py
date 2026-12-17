"""1단계 결과 확인: 유형마다 내 말을 그래프에 넣어 고른 유형, Jev 확률, 지난 노드, State 의 면접관을 보이고 구조 그림을 저장합니다.

이 폴더에서 실행합니다: uv run python step1_check_graph.py
체크포인터는 4단계에서 붙이므로, 지금은 앞 턴의 State 에 내 말을 더해 다음 턴에 넘깁니다.
"""

from langchain_core.messages import HumanMessage

from interview_graph import HERE, build_graph

graph = build_graph()
TURNS = ["면접 시작해 줘",          # 면접관 고르기인데 면접관을 말하지 않음
         "압박 면접으로 할래",      # 면접관 고르기
         "잘 모르겠습니다",         # 답변
         "결과 보여 줘",            # 결과 요청
         "오늘 날씨 어때",          # 잡담·기타
         "면접관 바꿔 줘"]          # 면접관이 있는데 다시 고르기


def run_turn(state, text):
    """앞 State 에 내 말을 더해 그래프를 한 번 돌리고, 지난 노드와 새 State 를 돌려줍니다."""
    state = {**state, "messages": state["messages"] + [HumanMessage(text)]}
    visited, new_state = [], state
    for mode, chunk in graph.stream(state, stream_mode=["updates", "values"]):
        if mode == "updates":
            for node, update in chunk.items():
                visited.append((node, update or {}))
        else:
            new_state = chunk
    return visited, new_state


if __name__ == "__main__":
    state = {"messages": [], "company": "업스테이지", "job": "데이터 엔지니어",
             "interviewer": None, "input_type": None, "jev_probs": None}
    print(f"회사: {state['company']} / 직무: {state['job']}\n")
    for text in TURNS:
        before = len(state["messages"]) + 1
        visited, state = run_turn(state, text)
        print(f"=== 내 말: {text}")
        for node, update in visited:
            line = f"  → {node}"
            if "input_type" in update:
                line += f"  유형={update['input_type']}  Jev={update['jev_probs']}"
            elif node == "select_interviewer":
                line += f"  Jev={update['jev_probs']}"
            print(line)
        for message in state["messages"][before:]:
            print(f"  새 메시지: {message.content}")
        print(f"  State 면접관: {state['interviewer']}\n")

    drawing = graph.get_graph()
    (HERE / "outputs" / "01_graph.mmd").write_text(drawing.draw_mermaid(), encoding="utf-8")
    try:
        drawing.draw_mermaid_png(output_file_path=str(HERE / "outputs" / "01_graph.png"))
        print("구조 그림: outputs/01_graph.png, outputs/01_graph.mmd")
    except Exception as error:  # mermaid.ink 에 닿지 못하면 글로 된 그림만 남깁니다
        print(f"PNG 저장 실패({error.__class__.__name__}). outputs/01_graph.mmd 만 저장")
