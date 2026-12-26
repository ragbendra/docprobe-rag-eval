"""Source of eval/cases.jsonl. Each passage is a short verbatim quote, so labels survive
changes of chunk size. Run tests/test_dataset.py after editing."""
import json
from pathlib import Path

L, M, N, U, A = "lookup", "multi_chunk", "numbers_dates", "unanswerable", "ambiguous"
P8, P257, P387, P405, P498 = "pep-0008.txt", "pep-0257.txt", "pep-0387.txt", "pep-0405.docx", "pep-0498.txt"
P518, P572, P602, P621, P3333 = "pep-0518.txt", "pep-0572.txt", "pep-0602.pdf", "pep-0621.txt", "pep-3333.txt"

# (split, type, question, expected answer, [(file, quoted passage)], expected tool)
CASES = [
 ("dev", L, "How many spaces should be used per indentation level in Python code?", "4 spaces per indentation level.", [(P8, "Use 4 spaces per indentation level.")]),
 ("dev", L, "What quoting style should always be used around docstrings?", "Triple double quotes.", [(P257, 'always use ``"""triple double quotes"""`` around docstrings')]),
 ("dev", L, "Which key in the build-system table is mandatory, and what does it hold?", "requires, a list of strings naming the dependencies needed to run the build system.", [(P518, "only one key of the table will be valid and is mandatory for the table: ``requires``")]),
 ("dev", L, "What is the informal name of the assignment expression operator?", "The walrus operator.", [(P572, 'informally known as "the walrus operator"')]),
 ("dev", L, "Are backslashes allowed inside the expression part of an f-string as specified by PEP 498?", "No. Backslashes may not appear anywhere within expressions.", [(P498, "Backslashes may not appear anywhere within expressions.")]),
 ("dev", L, "What attribute does a docstring become?", "The __doc__ attribute of the object.", [(P257, "Such a docstring becomes the ``__doc__`` special attribute of that object.")]),
 ("dev", L, "Which file marks a directory as belonging to a virtual environment?", "pyvenv.cfg, containing a home key.", [(P405, "If a ``home`` key is found, this signifies that the Python binary belongs to a virtual environment")]),
 ("dev", L, "Can the project name be listed as dynamic in pyproject.toml metadata?", "No. A build back-end must raise an error if name is in dynamic.", [(P621, "A build back-end MUST raise an error if the metadata specifies the")]),
 ("holdout", L, "What naming convention should class names normally use?", "CapWords.", [(P8, "Class names should normally use the CapWords convention.")]),
 ("holdout", L, "What file format was chosen for specifying build system dependencies?", "TOML, in a file named pyproject.toml.", [(P518, "``pyproject.toml`` that is written in the TOML format")]),
 ("holdout", L, "Does a soft deprecation issue a warning?", "No. It is only mentioned in the documentation.", [(P387, "Another difference is that a soft deprecation does not issue a warning")]),
 ("holdout", L, "How many positional arguments must a WSGI application object accept?", "Two positional arguments.", [(P3333, "The application object must accept two positional arguments.")]),

 ("dev", M, "What are the maximum line lengths for code and for docstrings or comments, and how far may a team raise the code limit?", "79 characters for code, 72 for docstrings and comments; a team may raise the code limit to 99.", [(P8, "Limit all lines to a maximum of 79 characters."), (P8, "the line length should be limited to 72 characters"), (P8, "it is okay to increase the line length limit up to 99 characters")]),
 ("dev", M, "For a Python release after 3.13, how long are bugfix updates and then security updates provided?", "Bugfix updates for 24 months (2 years), then security updates for 36 months (3 years).", [(P602, "During the *first twenty four months* (2 years) it receives bugfix"), (P602, "For the next *thirty six months* (3 years) it receives security")]),
 ("dev", M, "How is a soft deprecation different from a hard deprecation in scheduling removal and in warnings?", "A soft deprecation schedules no removal and issues no warning; a hard one usually issues a DeprecationWarning.", [(P387, "does not imply scheduling the removal of the deprecated API"), (P387, "a soft deprecation does not issue a warning")]),
 ("dev", M, "What happens with system site-packages in a virtual environment by default, and which setting changes that?", "It is isolated by default; setting include-system-site-packages to true in pyvenv.cfg adds them.", [(P405, "By default, a virtual environment is entirely isolated from the system-level site-packages directories."), (P405, "``include-system-site-packages`` with a value of ``true``")]),
 ("dev", M, "Which conversions can follow an f-string expression and what does each call?", "!s calls str(), !r calls repr() and !a calls ascii().", [(P498, "``'!s'`` calls ``str()`` on the expression, ``'!r'`` calls ``repr()``")]),
 ("holdout", M, "Where are assignment expressions disallowed inside comprehensions, and what happens when the containing scope is a class?", "They are disallowed in comprehension iterable expressions; in a class scope the expression is invalid and raises SyntaxError.", [(P572, "named expressions are disallowed entirely as part of comprehension iterable expressions"), (P572, "A further exception applies when an assignment expression occurs in a comprehension")]),
 ("holdout", M, "What do the readme table's file and text keys hold, and may both be given?", "file is a relative path to the description, text is the description itself; they are mutually exclusive.", [(P621, "The ``file`` key has a string value representing a relative path to a file containing the full description."), (P621, "These keys are mutually-exclusive, thus tools MUST raise an error")]),
 ("holdout", M, "What should tools assume when pyproject.toml is missing, or present without a build-system table?", "Use the default of requiring setuptools.", [(P518, "build tools are expected to use the example configuration file above as their default semantics"), (P518, "If the file exists but is lacking the ``[build-system]`` table then the default values")]),

 ("dev", N, "How often are Python feature versions released under the annual release cycle, and in which month?", "Every twelve months, in October.", [(P602, "released predictably every twelve months, in October every year")]),
 ("dev", N, "What was the scheduled date of the 3.9.0 final release under the annual cycle?", "Monday, 5 October 2020.", [(P602, "3.9.0 final: Monday, 2020-10-05")]),
 ("dev", N, "What is the minimum deprecation period required by the backwards compatibility policy?", "At least two years.", [(P387, "the deprecation period must last at"), (P387, "least two years")]),
 ("dev", N, "How many months is Python 3.X.0 developed for before its final release?", "Around 17 months.", [(P602, "Python 3.X.0 will be developed for around 17 months")]),
 ("holdout", N, "In which Python version were f-strings introduced, according to PEP 498's header?", "Python 3.6.", [(P498, "Python-Version: 3.6")]),
 ("holdout", N, "How many years of waiting before removing a deprecated feature does PEP 387 say is preferred?", "5 years.", [(P387, "preferred, though, to wait 5 years before removal")]),

 ("dev", U, "What is the maximum upload size for a package on PyPI?", "", []),
 ("dev", U, "Which release of Django first required Python 3.9?", "", []),
 ("dev", U, "How much memory does a virtual environment use at runtime?", "", []),
 ("dev", U, "Who is the release manager for Python 3.15?", "", []),
 ("dev", U, "What is the recommended maximum cyclomatic complexity for a function?", "", []),
 ("holdout", U, "How does PEP 621 say to specify the minimum test coverage percentage?", "", []),
 ("holdout", U, "What port should a WSGI server listen on by default?", "", []),
 ("holdout", U, "What salary does a Python core developer earn?", "", []),

 ("dev", A, "how long is it supported??", "Ambiguous: ideally asks which version, or explains the 2 years bugfix plus 3 years security support.", [(P602, "the 3.X series is maintained for five years")]),
 ("dev", A, "tabs ok or no", "Spaces are preferred; tabs only to stay consistent with code already indented with tabs.", [(P8, "Tabs should be used solely to remain consistent with code that is already indented with tabs.")]),
 ("dev", A, "what files do you have", "A list of the uploaded documents.", [], "list_documents"),
 ("holdout", A, "can u give me a summary of pep-0257.txt", "A summary of the docstring conventions.", [], "summarize_document"),
 ("holdout", A, "walrus in lambda allowed?", "Not unparenthesized; assignment expressions without parentheses are prohibited in lambda functions.", [(P572, "Unparenthesized assignment expressions are prohibited in lambda functions.")]),
 ("holdout", A, "that trailing comma thing for one element tuples, needed?", "Yes, a trailing comma is mandatory when making a tuple of one element.", [(P8, "mandatory when making a tuple of one element")]),
]

with open(Path(__file__).resolve().parents[1] / "eval" / "cases.jsonl", "w", encoding="utf-8") as out:
    for i, (split, kind, question, expected, sources, *tool) in enumerate(CASES, 1):
        out.write(json.dumps({
            "id": f"DS-{i:03d}", "split": split, "type": kind, "question": question, "expected_answer": expected,
            "expected_sources": [{"filename": f, "passage": p} for f, p in sources],
            "answerable": kind != U, "expected_tool": tool[0] if tool else "search_documents"}) + "\n")
