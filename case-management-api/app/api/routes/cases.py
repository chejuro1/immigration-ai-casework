from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.services.authorization_service import authorize_case_access
from app.repositories.case_repository import CaseRepository
from app.services.case_service import CaseService
from app.schemas.case import CaseSummary

router = APIRouter(prefix="/cases", tags=["Cases"])


def get_case_service(db: Session = Depends(get_db)):
    return CaseService(CaseRepository(db))


@router.get("/{case_id}", response_model=CaseSummary)
def get_case(
    case_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
    service: CaseService = Depends(get_case_service),
):
    authorize_case_access(
        db=db,
        case_number=case_id,
        current_user=current_user,
    )

    case = service.get_case(case_id)

    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")


    return case

@router.get("/", response_model=list[CaseSummary])
def list_cases(
    current_user: CurrentUser = Depends(get_current_user),
    service: CaseService = Depends(get_case_service),
):
    return service.get_all_cases(current_user)
