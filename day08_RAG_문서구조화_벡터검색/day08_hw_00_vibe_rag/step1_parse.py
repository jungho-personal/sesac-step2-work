import json
import re
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_upstage import UpstageDocumentParseLoader

HERE = Path(__file__).parent
PDF_PATH = HERE / "data" / "youth_welfare_2026.pdf"
OUT_PATH = HERE / "outputs" / "step1_parsed.jsonl"

BOOK_TITLE = "2026 나에게 힘이 되는 복지서비스"
ODD_PAGE_RE = re.compile(r"청년층 (\d+)")
SECTION_RE = re.compile(r"\d+ (\S+)")


def strip_tags(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


def load_elements(pdf_path: Path) -> list[Document]:
    load_dotenv()
    loader = UpstageDocumentParseLoader(
        str(pdf_path), split="element", output_format="html", coordinates=False
    )
    return loader.load()


def add_page_and_section(docs: list[Document]) -> list[Document]:
    by_pdf_page: dict[int, list[Document]] = {}
    for d in docs:
        by_pdf_page.setdefault(d.metadata["page"], []).append(d)

    result = []
    section = None
    for pdf_page in sorted(by_pdf_page):
        elems = by_pdf_page[pdf_page]
        texts = [strip_tags(d.page_content) for d in elems]
        page = None
        marks = set()
        # 원본 쪽 번호: 홀수 쪽은 '청년층 21', 짝수 쪽은 숫자 요소 바로 뒤에 책 제목 요소
        for i, t in enumerate(texts):
            m = ODD_PAGE_RE.fullmatch(t)
            if m:
                page = int(m.group(1))
                marks.add(i)
            elif t == BOOK_TITLE and i > 0 and texts[i - 1].isdigit():
                page = int(texts[i - 1])
                marks.update({i - 1, i})
        # 절 이름: 쪽 첫 요소가 '17 고용지원' 이거나, 숫자 요소 다음 요소가 낱말 하나. 없으면 앞쪽 절을 이어받음
        m = SECTION_RE.fullmatch(texts[0])
        if m:
            section = m.group(1)
            marks.add(0)
        elif texts[0].isdigit() and len(texts) > 1 and re.fullmatch(r"\S+", texts[1]):
            section = texts[1]
            marks.update({0, 1})
        for i, d in enumerate(elems):
            if i in marks:
                continue
            result.append(
                Document(
                    page_content=d.page_content,
                    metadata={
                        "page": page,
                        "section": section,
                        "category": d.metadata["category"],
                        "pdf_page": pdf_page,
                        "id": d.metadata.get("id"),
                    },
                )
            )
    return result


def save_jsonl(docs: list[Document], path: Path) -> None:
    with path.open("w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps({"page_content": d.page_content, "metadata": d.metadata}, ensure_ascii=False) + "\n")


def main() -> None:
    raw = load_elements(PDF_PATH)
    docs = add_page_and_section(raw)
    save_jsonl(docs, OUT_PATH)

    pdf_pages = sorted({d.metadata["page"] for d in raw})
    pages = sorted({d.metadata["page"] for d in docs if d.metadata["page"] is not None})
    print(f"파싱 요소 {len(raw)}개 -> 머리말·꼬리말 뺀 요소 {len(docs)}개")
    print(f"원본 쪽 번호를 찾은 PDF 쪽: {len(pages)}/{len(pdf_pages)}, 쪽 번호: {pages}")
    print("요소 종류별 개수:", dict(Counter(d.metadata["category"] for d in raw)))
    for sec in dict.fromkeys(d.metadata["section"] for d in docs):
        sec_pages = sorted({d.metadata["page"] for d in docs if d.metadata["section"] == sec})
        n = sum(d.metadata["section"] == sec for d in docs)
        print(f"절 {sec}: 요소 {n}개, 쪽 {sec_pages[0]}~{sec_pages[-1]}")
    print(f"저장: {OUT_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
