from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictBool, StringConstraints

MAX_PLAN_ITEMS = 25
RequiredText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
SubjectName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
MaintenanceType = Annotated[str, Field(pattern=r"^MP[0-9]{1,10}$")]
Version = Annotated[int, Field(ge=1, strict=True)]


class ComponentPlanItemWrite(BaseModel):
    code: RequiredText
    activity: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    activity_type: RequiredText
    activity_source: Literal["existing", "new"] = "new"
    quantity: Annotated[float, Field(ge=0.000001, le=1_000_000, allow_inf_nan=False)] | None = None
    unit: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""


class ComponentPlanWrite(BaseModel):
    component: SubjectName
    system: SubjectName
    family: RequiredText
    maintenance_type: MaintenanceType
    included: StrictBool
    items: list[ComponentPlanItemWrite] = Field(default_factory=list, max_length=MAX_PLAN_ITEMS)
    expected_batch_key: str
    expected_version: Version | None
    additional_mp_versions: dict[MaintenanceType, Version | None] = Field(
        default_factory=dict, max_length=100
    )


class ComponentPlanItemRead(BaseModel):
    source_row: int
    code: str
    activity: str
    activity_types: tuple[str, ...]
    quantity: float | None
    unit: str
    source: Literal["imported", "manual"]


class ComponentPlanActivityRead(BaseModel):
    activity: str
    activity_type: str


class ComponentPlanRead(BaseModel):
    batch_key: str
    families: dict[str, list[str]]
    family: str
    maintenance_type: str
    included: bool
    excluded: bool
    items: list[ComponentPlanItemRead]
    version: int | None
    mp_versions: dict[str, int | None]
    activities: list[ComponentPlanActivityRead]
