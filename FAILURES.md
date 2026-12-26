# Failures found

Everything below was observed by running this code, without a language model. These are
**retrieval and ingestion** failures. Answer-level failures (unsupported claims, followed
injections, false refusals) need a real model and are not recorded yet; see the last section.

Retrieval numbers: `python -m eval.run --retrieval-only`, BM25, development set (19 cases with a
source passage). "Rank" is the position of the passage holding the answer; only the top 5 are used.

## 1. Deprecation period missed with small chunks (DS-023)
- **Input:** "What is the minimum deprecation period required by the backwards compatibility policy?" (chunk size 400)
- **Output:** answering passage ranked 9, so it was never given to the bot.
- **Expected:** the PEP 387 passage saying the period must last at least two years, in the top 5.
- **Root cause:** a 400-character chunk holding the rule shares few words with the question, while
  other chunks of the same file (title, abstract) match "backwards compatibility policy" and outrank it.
- **Fix:** chunk size 800.
- **After:** rank 1.

## 2. Virtual environment marker file missed with small chunks (DS-007)
- **Input:** "Which file marks a directory as belonging to a virtual environment?" (chunk size 400)
- **Output:** rank 7.
- **Expected:** the PEP 405 sentence about the `home` key, in the top 5.
- **Root cause:** PEP 405 repeats "virtual environment" in most chunks, so these words barely
  separate them; the short chunk with the rule does not contain "file" near "directory" often enough.
- **Fix:** chunk size 800.
- **After:** rank 1.

With both fixes, recall@5 on the development set goes from 0.842 (400) to 0.947 (800).

## 3. PDF heading glued onto a header line
- **Input:** `docs/pep-0602.pdf` through cleaning.
- **Output:** `... Resolution: https://mail.python.org/... Abstract` on one line, followed by `========`.
- **Expected:** `Abstract` on its own line above its underline.
- **Root cause:** PDF text extraction drops blank lines, and the line-unwrapping rule joins any long
  line that does not end in punctuation.
- **Fix:** never join a line that is followed by a heading underline.
- **After:** `Abstract` is its own line. Test: `test_headings_and_fields_are_not_joined_when_blank_lines_are_lost`.
  Retrieval metrics did not change.

## 4. Metadata fields merged into one line
- **Input:** the header of `docs/pep-0387.txt`.
- **Output:** `Author: ... PEP-Delegate: ... Status: ... Type: ...` as one line.
- **Expected:** one field per line.
- **Root cause:** the same unwrapping rule treated field lines as wrapped prose.
- **Fix:** never join a line that starts like `Name: value`.
- **After:** one field per line. Same test as above. Retrieval metrics did not change.

## 5. Vague question is not retrievable (DS-035) - not fixed
- **Input:** "how long is it supported??"
- **Output:** answering passage ranked 272 at chunk size 800 (148 at 400).
- **Expected:** the PEP 602 sentence "maintained for five years", or a request to say which version.
- **Root cause:** the question has no subject, and keyword search only matches words. "long" and
  "supported" do not pick out the passage.
- **Fix:** none yet. Candidates to measure with a real model: hybrid search with real embeddings,
  or a prompt that asks a clarifying question.

## Tried and rejected
| Change | Effect on the development set (BM25) | Decision |
|---|---|---|
| Drop stop words from keyword search | recall@5 at 400 fell 0.842 to 0.789 | rejected |
| Strip plural "s" | MRR at 800 rose 0.868 to 0.895 (two cases up, DS-007 down), recall@5 at 1200 fell 0.947 to 0.895 | rejected |

## Held-out check
Run once, after the decisions above; nothing was tuned on it. At chunk size 800, recall@5 is
0.864 (11 cases; DS-018 and DS-025 missed) against 0.947 on development. Chunk size 1200 scored 1.0
on held-out, but changing the default because of that would be tuning on the held-out set.

## Still to record: answer failures
Set up a model in `.env`, then run `python -m eval.run --split dev`. Failed cases are listed in
`eval/results/<timestamp>.md`, and the failure inspector shows the evidence for each.
