from pydantic import BaseModel, ConfigDict


class ProcedureView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    operation: str

