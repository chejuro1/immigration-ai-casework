from unittest.mock import Mock

from app.services.case_service import CaseService


def test_get_existing_case():
    repository = Mock()
    repository.get_summary_by_id.return_value = {
        "case_id": "IMM-1001",
        "applicant_name": "John Doe",
        "application_type": "Permanent Residence",
        "status": "Submitted",
        "documents_count": 3,
    }

    service = CaseService(repository)
    result = service.get_case("IMM-1001")

    assert result is not None
    assert result["case_id"] == "IMM-1001"
    assert result["status"] == "Submitted"
    repository.get_summary_by_id.assert_called_once_with("IMM-1001")


def test_get_non_existing_case():
    repository = Mock()
    repository.get_summary_by_id.return_value = None

    service = CaseService(repository)
    result = service.get_case("IMM-9999")

    assert result is None
    repository.get_summary_by_id.assert_called_once_with("IMM-9999")


def test_list_cases():
    current_user = Mock()
    expected_cases = [
        {
            "case_id": "IMM-1001",
            "applicant_name": "John Doe",
            "application_type": "Permanent Residence",
            "status": "Submitted",
            "documents_count": 3,
        },
        {
            "case_id": "IMM-1002",
            "applicant_name": "Jane Smith",
            "application_type": "Work Permit",
            "status": "Under Review",
            "documents_count": 0,
        },
    ]

    repository = Mock()
    repository.get_all.return_value = expected_cases

    service = CaseService(repository)
    result = service.get_all_cases(current_user)

    assert result == expected_cases
    repository.get_all.assert_called_once_with(current_user)