from datetime import date

from fastapi import APIRouter

from ..dependencies import Database
from ..schemas import Overview
from ..services.overview import get_overview


router = APIRouter()


@router.get("/api/overview", response_model=Overview)
def overview(db: Database, start_date: date | None = None, end_date: date | None = None, pond: str | None = None):
    return get_overview(db, start_date, end_date, pond)
