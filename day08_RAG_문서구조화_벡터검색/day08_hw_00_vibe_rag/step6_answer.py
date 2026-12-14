import json

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.prompts import ChatPromptTemplate
from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field

from step1_parse import HERE
from step4_store import get_vectorstore
from step5_search import EVAL_QUESTIONS, search

ANSWERS_PATH = HERE / "outputs" / "step6_answers.jsonl"
OUT_OF_DOC_QUESTION = "군 복무 중인 청년의 전역 후 학자금 대출 이자 지원은 얼마입니까?"


class GroundedAnswer(BaseModel):
    answer: str = Field(description="근거만으로 쓴 한국어 답")
    pages: list[int] = Field(description="답에 실제로 쓴 근거의 쪽 번호. 근거에 답이 없으면 빈 목록")


PROMPT = ChatPromptTemplate.from_messages([
    ("system",
     "너는 청년 복지서비스 안내서로 답하는 도우미다.\n"
     "- 아래 근거에 있는 내용만으로 한국어로 두세 문장으로 답한다. 근거에 없는 내용은 지어내지 않는다.\n"
     "- 근거는 HTML 표를 포함한다. 표의 행과 열을 맞춰 읽는다.\n"
     "- 근거에 답이 없으면 answer 에 '안내서에서 찾을 수 없습니다.' 라고 쓰고 pages 는 비운다.\n"
     "- pages 에는 답에 실제로 쓴 근거의 쪽 번호만 넣는다."),
    ("human", "근거:\n{context}\n\n질문: {question}"),
])


def get_llm() -> ChatUpstage:
    load_dotenv()
    return ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1")


def format_context(results: list[tuple[Document, float]]) -> str:
    return "\n\n".join(
        f"[근거 {i}] {d.metadata['page']}쪽 · {d.metadata['section']}\n{d.page_content}"
        for i, (d, _) in enumerate(results, 1)
    )


def answer(question: str, vectorstore: Chroma | None = None, llm: ChatUpstage | None = None) -> dict:
    results = search(question, vectorstore=vectorstore)
    chain = PROMPT | (llm or get_llm()).with_structured_output(GroundedAnswer)
    out = chain.invoke({"context": format_context(results), "question": question})
    found = {d.metadata["page"] for d, _ in results}
    return {"answer": out.answer, "pages": sorted(p for p in set(out.pages) if p in found)}


def main() -> None:
    vectorstore, llm = get_vectorstore(), get_llm()
    questions = [q for q, _ in EVAL_QUESTIONS] + [OUT_OF_DOC_QUESTION]
    records = []
    for no, question in enumerate(questions, 1):
        result = answer(question, vectorstore=vectorstore, llm=llm)
        records.append({"no": no, "question": question, **result})
        if no == 1:
            print("1번 문항 반환값:", result, "\n")

    with ANSWERS_PATH.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    for r in records:
        label = f"{r['no']}번" if r["no"] <= len(EVAL_QUESTIONS) else "안내서에 없는 질문"
        print(f"[{label}] {r['question']}\n  답: {r['answer']}\n  근거 쪽: {r['pages']}")
    print(f"\n저장: {ANSWERS_PATH.relative_to(HERE)} ({len(records)}줄)")


if __name__ == "__main__":
    main()
