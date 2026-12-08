from app.repositories.case_repository import CaseRepository
from app.services.case_service import CaseService


def test_get_existing_case():
    repository = CaseRepository()
    service = CaseService(repository)

    result = service.get_case("IMM-1001")

    assert result is not None
    assert result["case_id"] == "IMM-1001"
    assert result["status"] == "In Review"


def test_get_non_existing_case():
    repository = CaseRepository()
    service = CaseService(repository)

    result = service.get_case("IMM-9999")

    assert result is None


def test_list_cases():
    repository = CaseRepository()
    service = CaseService(repository)

    result = service.list_cases()

    assert len(result) == 2
