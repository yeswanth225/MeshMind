from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

ContextType = Literal['PROJECT_OVERVIEW','REQUIREMENTS','ARCHITECTURE','CODING_STANDARDS','FOLDER_STRUCTURE','DATABASE_SCHEMA','MODULE_BOUNDARIES','DEVELOPMENT_WORKFLOW','SECURITY_RULES','TESTING_RULES','CUSTOM']
ApprovalStatus = Literal['DRAFT','APPROVED','REJECTED','PUBLISHED']
Method = Literal['GET','POST','PUT','PATCH','DELETE']

def validate_json_schema(value: dict) -> dict:
    try: Draft202012Validator.check_schema(value)
    except SchemaError as exc: raise ValueError(f'Invalid JSON Schema: {exc.message}') from exc
    return value

class ContextIn(BaseModel):
    context_type: ContextType
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=100000)
    affected_modules: list[str] = Field(default_factory=list, max_length=100)
    affected_task_ids: list[str] = Field(default_factory=list, max_length=100)

    @field_validator('content')
    @classmethod
    def schema_content(cls, value: str, info) -> str:
        if info.data.get('context_type') == 'DATABASE_SCHEMA':
            import json
            try: parsed = json.loads(value)
            except ValueError as exc: raise ValueError('Content must be JSON Schema JSON') from exc
            if not isinstance(parsed, dict): raise ValueError('Content must be a JSON object')
            validate_json_schema(parsed)
        return value

class ContextRevision(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=100000)
    affected_modules: list[str] = Field(default_factory=list, max_length=100)
    affected_task_ids: list[str] = Field(default_factory=list, max_length=100)

class ContextOut(ContextIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    document_id: str
    project_id: str
    version: int
    approval_status: ApprovalStatus
    created_by: str
    approved_by: str | None
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None
    is_outdated: bool = False

class ContractIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    endpoint: str = Field(pattern=r'^/[A-Za-z0-9_/{}/.-]*$', max_length=500)
    method: Method
    request_schema: dict = Field(default_factory=dict)
    response_schema: dict
    error_responses: dict[str, dict] = Field(default_factory=dict)
    authentication_required: bool = True
    affected_modules: list[str] = Field(default_factory=list, max_length=100)
    affected_task_ids: list[str] = Field(default_factory=list, max_length=100)

    @field_validator('request_schema','response_schema')
    @classmethod
    def schema(cls, value: dict) -> dict:
        return validate_json_schema(value)

    @field_validator('error_responses')
    @classmethod
    def errors(cls, value: dict[str, dict]) -> dict[str, dict]:
        if any(not k.isdigit() or not 400 <= int(k) <= 599 for k in value):
            raise ValueError('Error responses must use 4xx or 5xx status keys')
        for schema in value.values(): validate_json_schema(schema)
        return value

class ContractOut(ContractIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    document_id: str
    project_id: str
    version: int
    approval_status: ApprovalStatus
    created_by: str
    approved_by: str | None
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None
    is_outdated: bool = False

class VersionComparison(BaseModel):
    from_version: int
    to_version: int
    changed_fields: dict[str, dict[str, object]]

class MockConfigIn(BaseModel):
    response_body: dict
    enabled: bool = False

class MockConfigOut(MockConfigIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    contract_id: str
    project_id: str
    label: Literal['MOCK_DATA'] = 'MOCK_DATA'
