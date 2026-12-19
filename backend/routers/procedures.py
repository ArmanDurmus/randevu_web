from http import HTTPStatus

from fastapi import APIRouter

from backend.database import DBSession
from backend.schemas.procedure_schema import ProcedureView
from backend.services import procedure_service
from backend.routers.dependencies import CurrentAdmin

router = APIRouter(prefix="/procedures", tags=["Procedures"])


# response_model matters here: without it FastAPI serialises the whole dataclass,
# including the lazy Procedure.staff relationship, which fails under asyncio.
@router.get("/", status_code=HTTPStatus.OK, response_model=list[ProcedureView])
async def get_all_procedures(session: DBSession):
    return await procedure_service.get_all(session)

@router.post("/", status_code=HTTPStatus.CREATED, response_model=ProcedureView)
async def create_procedure(operation_name: str, _: CurrentAdmin, session: DBSession):
    return await procedure_service.create_procedure(operation_name, session)
