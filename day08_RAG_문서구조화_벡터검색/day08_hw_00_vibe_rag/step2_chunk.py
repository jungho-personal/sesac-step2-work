import json
import re
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document

from step1_parse import HERE, OUT_PATH as PARSED_PATH, save_jsonl

CHUNKS_PATH = HERE / "outputs" / "step2_chunks.jsonl"


def load_parsed(path: Path) -> list[Document]:
    with path.open(encoding="utf-8") as f:
        return [Document(**json.loads(line)) for line in f]


def clean_html(html: str) -> str:
    html = re.sub(r"\s(?:id|style|data-category)='[^']*'", "", html)
    return re.sub(r"<br>", " ", html).strip()


def chunk_by_page(docs: list[Document]) -> list[Document]:
    pages: dict[int, list[Document]] = {}
    for d in docs:
        if d.metadata["category"] == "figure":
            continue
        pages.setdefault(d.metadata["page"], []).append(d)
    return [
        Document(
            page_content="\n".join(clean_html(d.page_content) for d in elems),
            metadata={"page": page, "section": elems[0].metadata["section"]},
        )
        for page, elems in pages.items()
    ]


def main() -> None:
    chunks = chunk_by_page(load_parsed(PARSED_PATH))
    save_jsonl(chunks, CHUNKS_PATH)

    print(f"청크 {len(chunks)}개, 쪽 번호: {[c.metadata['page'] for c in chunks]}")
    print("절별 청크 수:", dict(Counter(c.metadata["section"] for c in chunks)))
    longest = max(chunks, key=lambda c: len(c.page_content))
    print(f"가장 긴 청크: {longest.metadata['page']}쪽, {len(longest.page_content)}자")
    broken = [c.metadata["page"] for c in chunks if c.page_content.count("<table") != c.page_content.count("</table>")]
    print("<table> 와 </table> 개수가 다른 청크:", broken or "없음")
    sample = next(c for c in chunks if c.metadata["page"] == 26)
    print(f"\n26쪽 청크 metadata: {sample.metadata}, <table> {sample.page_content.count('<table')}개")
    print(sample.page_content[:600])
    print(f"\n저장: {CHUNKS_PATH.relative_to(HERE)}")


if __name__ == "__main__":
    main()
