"""3단계: 검색된 영화만 근거로 번호를 붙여 답하고, 근거가 없으면 확인 불가 문장만 답합니다.

이 폴더에서 실행합니다: uv run python step3_answer.py
"""

import json
import sys
from functools import lru_cache

from langchain_core.prompts import ChatPromptTemplate
from langchain_upstage import ChatUpstage
from pydantic import BaseModel, Field

from step1_documents import HERE
from step2_store import load_env, search

REFUSAL = "제공된 영화 정보에서 확인할 수 없습니다."  # 확인 불가 문장. 골든셋과 화면에서도 이 값을 씁니다
RESULT_PATH = HERE / "outputs" / "step3_answers.json"

SYSTEM_PROMPT = """[역할]
너는 2026년 개봉 영화를 안내하는 도우미다. 아래 검색된 영화 정보만 근거로 질문에 답한다.

[규칙]
1. 검색된 영화 정보에 적힌 내용만 쓴다. 이미 알고 있는 지식이나 짐작은 쓰지 않는다.
2. 질문에 직접 답하는 영화만 근거로 쓴다. 조건에 맞는 영화가 없으면 다른 영화로 대신 답하지 않는다.
3. 사람 이름은 한글, 영어, 원어로 섞여 적혀 있다. 질문의 한글 이름과 소리가 같은 이름이면 같은 사람으로 본다.
4. 여러 가지를 물었는데 일부만 근거가 있으면, 답할 수 있는 부분만 답하고 나머지는 확인할 수 없다고 쓴다.
5. 물은 것 가운데 하나라도 근거가 있으면 answerable 은 true 다. 하나도 없을 때만 false 로 둔다.

[출력 형식]
- answerable: 답할 근거가 있으면 true, 없으면 false
- sentences: 한국어 답 문장 1~3개와, 문장마다 근거로 쓴 영화 번호"""

PROMPT = ChatPromptTemplate.from_messages([
    ("system", SYSTEM_PROMPT),
    ("human", "[검색된 영화 정보]\n{context}\n\n[질문]\n{question}"),
])


class Sentence(BaseModel):
    """답 문장 하나."""
    text: str = Field(description="한국어 답 문장. 근거 번호는 적지 않는다")
    sources: list[int] = Field(description="이 문장의 근거로 쓴 영화 번호")


class GroundedAnswer(BaseModel):
    """검색된 영화만 근거로 한 답."""
    answerable: bool = Field(description="답할 근거가 있으면 true, 없으면 false")
    sentences: list[Sentence] = Field(description="답 문장 1~3개. 근거가 없으면 빈 목록")


@lru_cache(maxsize=1)  # 한 번 만든 모델을 다시 씁니다
def get_llm():
    """답을 만들 Solar 모델을 만듭니다."""
    load_env()
    return ChatUpstage(model="solar-mini-4-5", base_url="https://api.upstage.ai/v1", temperature=0)


def format_context(docs):
    """영화마다 [1], [2] 번호를 붙여 글 하나로 만듭니다."""
    return "\n\n".join(f"[{number}]\n{doc.page_content}" for number, doc in enumerate(docs, 1))


def answer_with_docs(question, docs):
    """근거 답변 함수. 검색된 영화 목록만 근거로 답합니다."""
    chain = PROMPT | get_llm().with_structured_output(GroundedAnswer)
    result = chain.invoke({"context": format_context(docs), "question": question})

    answer, sources = REFUSAL, []
    if result.answerable and result.sentences:
        parts = []
        for sentence in result.sentences:
            numbers = [n for n in sentence.sources if 1 <= n <= len(docs)]  # 검색되지 않은 번호는 뺍니다
            parts.append(sentence.text.strip() + (" " if numbers else "") + "".join(f"[{n}]" for n in numbers))
            sources.extend(numbers)
        answer = " ".join(parts)
    return {"question": question, "answer": answer, "answerable": answer != REFUSAL,
            "sources": sorted(set(sources)), "docs": docs}


def rag(question, k=3):
    """RAG 함수. 의미 검색 상위 k편을 찾아 근거 답변 함수에 넘깁니다."""
    return answer_with_docs(question, [doc for doc, _ in search(question, k=k)])


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    questions = ["모아나의 감독은 누구고 언제 개봉했어?",  # 데이터에 있는 질문
                 "기생충의 줄거리를 알려 줘",              # 데이터 밖 질문
                 "모아나의 감독과 제작비를 알려 줘"]         # 일부만 있는 질문
    saved = []
    for question in questions:
        result = rag(question)
        result["docs"] = [doc.metadata["title"] for doc in result["docs"]]  # 보기 쉽게 제목만 남깁니다
        saved.append(result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    RESULT_PATH.write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"저장: {RESULT_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
