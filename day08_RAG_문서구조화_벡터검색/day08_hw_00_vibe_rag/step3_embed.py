import math

from dotenv import load_dotenv
from langchain_upstage import UpstageEmbeddings

QUESTION = "국민취업지원제도 Ⅰ유형에서 부양가족이 없는 참여자가 받는 구직촉진수당은 한 달에 얼마입니까?"


def get_embeddings() -> UpstageEmbeddings:
    load_dotenv()
    return UpstageEmbeddings(model="solar-embedding-2")


def main() -> None:
    vector = get_embeddings().embed_query(QUESTION)
    print(f"질문: {QUESTION}")
    print(f"앞쪽 값 5개: {vector[:5]}")
    print(f"차원: {len(vector)}")
    print(f"벡터 길이(L2 노름): {math.sqrt(sum(v * v for v in vector)):.6f}")


if __name__ == "__main__":
    main()
