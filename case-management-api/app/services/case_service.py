from app.repositories.case_repository import CaseRepository


class CaseService:
    def __init__(self, repository: CaseRepository):
        self.repository = repository

    def get_all_cases(self, current_user):
        return self.repository.get_all(current_user)

    def get_case(self, case_id: str):
        return self.repository.get_summary_by_id(case_id)

    def get_case_documents(self, case_id: str):
        return self.repository.get_documents_by_case(case_id)

    def get_document(self, case_id: str, document_id: str):
        return self.repository.get_case_document(case_id, document_id)
