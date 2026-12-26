import pytest

from app.config import Settings
from app.services import Services

DOC = b"""Leave policy

Employees receive 18 days of annual leave per calendar year.

Unused leave expires on 31 March of the following year.

The office is closed on public holidays.
"""


@pytest.fixture
def settings(tmp_path):
    return Settings(llm_mode="fake", embedder="hash", data_dir=str(tmp_path / "data"),
                    retrieval_mode="vector", prompt_version="v1", seed_demo=False)


@pytest.fixture
def services(settings):
    return Services(settings)


@pytest.fixture
def loaded(services):
    services.documents.ingest("leave.txt", DOC)
    return services
