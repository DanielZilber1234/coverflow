import re

from app.rag_service import split_by_pages

_CITE_PAGE_RE = re.compile(r"\[עמוד\s+(\d+)\]")
_WORD_RE = re.compile(r"[\w\u0590-\u05FF]+")


def verify_citations(raw_text: str, cited_clauses: list[str]) -> list[dict]:
    """Verify whether cited [עמוד X] markers and keywords exist in the policy text."""
    pages_map = dict(split_by_pages(raw_text))
    results: list[dict] = []

    for clause in cited_clauses:
        match = _CITE_PAGE_RE.search(clause)
        if match is None:
            results.append(
                {
                    "clause": clause,
                    "page_found": False,
                    "text_verified": False,
                }
            )
            continue

        page_num = int(match.group(1))
        page_text = pages_map.get(page_num)
        if page_text is None:
            results.append(
                {
                    "clause": clause,
                    "page_found": False,
                    "text_verified": False,
                }
            )
            continue

        stripped_clause = _CITE_PAGE_RE.sub("", clause)
        keywords = [
            w.lower()
            for w in _WORD_RE.findall(stripped_clause)
            if len(w) >= 3
        ]

        if not keywords:
            text_verified = True
        else:
            page_lower = page_text.lower()
            matched = sum(1 for kw in keywords if kw in page_lower)
            text_verified = matched >= max(1, min(2, len(keywords)))

        results.append(
            {
                "clause": clause,
                "page_found": True,
                "text_verified": text_verified,
            }
        )

    return results

