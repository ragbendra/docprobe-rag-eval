from collections import Counter

from app.ingest.clean import clean
from app.ingest.parse import parse
from app.tester.cases import ROOT, read_dataset
from app.tester.matching import norm


def test_counts_and_split_match_the_prd():
    cases = read_dataset()
    assert Counter(c["type"] for c in cases) == {
        "lookup": 12, "multi_chunk": 8, "numbers_dates": 6, "unanswerable": 8, "ambiguous": 6}
    assert Counter(c["split"] for c in cases) == {"dev": 25, "holdout": 15}


def test_every_quoted_passage_exists_in_its_cleaned_document():
    texts = {}
    for case in read_dataset():
        for s in case["expected_sources"]:
            name = s["filename"]
            if name not in texts:
                pages = clean(parse(name, (ROOT / "docs" / name).read_bytes()))
                texts[name] = norm("\n".join(t for _, t in pages))
            assert norm(s["passage"]) in texts[name], (case["id"], s["passage"])
