"""[ATOM] core/draft_atoms/tool_schema_and_aliases — Pydantic schema chuẩn, alias SKILL.md & domain errors.
CLI: nhctl schema | Tool: none | Spec: BACKEND-PLAN.md §6.1 (BI-01), ATOMIC-ARCHITECTURE-RULES.md §4.1 (AB-05)
Tx: none | Inputs: (tool_name, raw_args) -> Outputs: dict | Exception"""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class BadParamError(ValueError):
    """Sai tham số đầu vào (CLI exit 2 / HTTP 400)."""


class NotFoundError(LookupError):
    """Không tìm thấy đối tượng (CLI exit 3 / HTTP 404)."""


class ValidationFailedError(ValueError):
    """Lỗi validate cấu hình (CLI exit 4 / HTTP 400)."""

    def __init__(self, errors: list[str], warnings: list[str] | None = None) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors
        self.warnings = warnings or []


class ConflictError(RuntimeError):
    """Xung đột phiên bản hoặc ràng buộc khóa (CLI exit 5 / HTTP 409)."""


class BaseToolArgs(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class CreateDraftArgs(BaseToolArgs):
    base_version: int = Field(..., ge=1)


class CreateTemplateArgs(BaseToolArgs):
    draft_id: str
    name: str


class CloneTemplateArgs(BaseToolArgs):
    draft_id: str
    from_template: str
    name: str


class RenameTemplateArgs(BaseToolArgs):
    draft_id: str
    template_id: str = Field(..., alias="template")
    name: str


class ReorderTemplatesArgs(BaseToolArgs):
    draft_id: str
    template_ids: list[str]


class DeleteTemplateArgs(BaseToolArgs):
    draft_id: str
    template_id: str = Field(..., alias="template")


class AssignTemplateArgs(BaseToolArgs):
    draft_id: str
    client: str = Field(..., alias="client_id")
    request_type: str = Field(..., alias="type")
    template_id: str | None = Field(default=None, alias="template")


class StageClientChangesArgs(BaseToolArgs):
    draft_id: str
    client_id: str = Field(..., alias="client")
    name: str | None = None
    delete: bool = False


class LegChainArgs(BaseToolArgs):
    draft_id: str
    template_id: str = Field(..., alias="template")
    leg_id: str
    position: int | None = None
    to_index: int | None = None


class SetAttributeArgs(BaseToolArgs):
    draft_id: str
    leg_id: str
    attribute: str = Field(..., alias="attr")
    mode: Any = Field(..., alias="value")
    expected_revision: int | None = None


class SetErrorScriptArgs(BaseToolArgs):
    draft_id: str
    leg_id: str
    rules: Any = None
    preset: str | None = None
    expected_revision: int | None = None


class CommitDraftArgs(BaseToolArgs):
    draft_id: str
    base_version: int = Field(..., ge=1)
    draft_revision: int | None = None
    summary: str | None = None


def normalize_error_script_rules(raw_rules: Any, base_script: dict[str, Any]) -> dict[str, Any]:
    """Chuyển cú pháp SKILL.md {on, action, times?, then?} sang dict 6 lớp chuẩn."""
    if isinstance(raw_rules, dict):
        merged = {**base_script}
        for k, v in raw_rules.items():
            merged[str(k)] = v
        return merged
    if isinstance(raw_rules, list):
        merged = {**base_script}
        for item in raw_rules:
            if not isinstance(item, dict) or "on" not in item:
                raise BadParamError("Mỗi rule phải có trường 'on'")
            err_cls = str(item["on"])
            act = str(item.get("action") or "stop")
            steps: list[dict[str, Any]] = []
            if act == "retry":
                steps.append({"action": "retry", "times": int(item.get("times", 1))})
            elif act == "cooldown_key":
                steps.append({"action": "cooldown_key", "seconds": int(item.get("seconds", 15))})
            else:
                steps.append({"action": act})
            if item.get("then"):
                steps.append({"action": str(item["then"])})
            merged[err_cls] = steps
        return merged
    raise BadParamError("rules phải là list hoặc dict")


TOOL_SCHEMAS: dict[str, type[BaseToolArgs]] = {
    "create_draft": CreateDraftArgs,
    "create_template": CreateTemplateArgs,
    "clone_template": CloneTemplateArgs,
    "rename_template": RenameTemplateArgs,
    "reorder_templates": ReorderTemplatesArgs,
    "delete_template": DeleteTemplateArgs,
    "assign_template": AssignTemplateArgs,
    "stage_client_changes": StageClientChangesArgs,
    "add_leg": LegChainArgs,
    "remove_leg": LegChainArgs,
    "move_leg": LegChainArgs,
    "set_attribute": SetAttributeArgs,
    "set_error_script": SetErrorScriptArgs,
    "commit": CommitDraftArgs,
}


def export_tool_schemas_json() -> dict[str, Any]:
    """Xuất JSON Schema cho lệnh `nhctl schema --json`."""
    return {name: model.model_json_schema() for name, model in TOOL_SCHEMAS.items()}
