from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field

class GenerateRequest(BaseModel):
    context_document_ids: list[str] | None = Field(default=None, max_length=100)
    regenerate: bool = False

class SaveRequest(BaseModel):
    content: str = Field(min_length=1, max_length=200000)
    source_snapshot_id: str

class PromptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    task_id: str
    project_id: str
    version: int
    content: str
    input_hash: str
    context_versions: list[dict]
    contract_versions: list[dict]
    warnings: list[str]
    created_by: str
    created_at: datetime
    edited: bool

class PromptPreview(BaseModel):
    task_id: str
    project_id: str
    content: str
    input_hash: str
    context_versions: list[dict]
    contract_versions: list[dict]
    warnings: list[str]
    generated_at: datetime
