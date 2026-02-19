"""Template management endpoints — CRUD for response templates."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from dashboard.backend.deps import AuthUser, DbSession
from src.db.orm import ResponseTemplate

router = APIRouter(prefix="/api/templates", tags=["templates"])


class TemplateOut(BaseModel):
    id: int
    code: str
    name: str
    description: str
    escalation_level: int
    subject_template: str
    body_template: str
    variables: list
    is_active: bool
    updated_at: Optional[datetime]


class TemplateCreate(BaseModel):
    code: str
    name: str
    description: str = ""
    escalation_level: int = 1
    subject_template: str = "Re: {original_subject}"
    body_template: str
    variables: list = []
    is_active: bool = True


class TemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    escalation_level: Optional[int] = None
    subject_template: Optional[str] = None
    body_template: Optional[str] = None
    variables: Optional[list] = None
    is_active: Optional[bool] = None


@router.get("", response_model=list[TemplateOut])
def list_templates(_user: AuthUser, db: DbSession):
    """List all response templates."""
    templates = db.query(ResponseTemplate).order_by(ResponseTemplate.code).all()

    if not templates:
        _seed_from_yaml(db)
        templates = db.query(ResponseTemplate).order_by(ResponseTemplate.code).all()

    return [_to_out(t) for t in templates]


@router.post("", response_model=TemplateOut, status_code=201)
def create_template(data: TemplateCreate, _user: AuthUser, db: DbSession):
    """Create a new response template."""
    existing = db.query(ResponseTemplate).filter_by(code=data.code).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Template with code '{data.code}' already exists")

    db_tmpl = ResponseTemplate(
        code=data.code,
        name=data.name,
        description=data.description,
        escalation_level=data.escalation_level,
        subject_template=data.subject_template,
        body_template=data.body_template,
        variables=data.variables,
        is_active=data.is_active,
    )
    db.add(db_tmpl)
    db.commit()
    db.refresh(db_tmpl)
    return _to_out(db_tmpl)


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: int, _user: AuthUser, db: DbSession):
    """Get a single template by ID."""
    t = db.query(ResponseTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")
    return _to_out(t)


@router.put("/{template_id}", response_model=TemplateOut)
def update_template(template_id: int, data: TemplateUpdate, _user: AuthUser, db: DbSession):
    """Update a template's fields."""
    t = db.query(ResponseTemplate).filter_by(id=template_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Template not found")

    if data.name is not None:
        t.name = data.name
    if data.description is not None:
        t.description = data.description
    if data.escalation_level is not None:
        t.escalation_level = data.escalation_level
    if data.subject_template is not None:
        t.subject_template = data.subject_template
    if data.body_template is not None:
        t.body_template = data.body_template
    if data.variables is not None:
        t.variables = data.variables
    if data.is_active is not None:
        t.is_active = data.is_active

    db.commit()
    db.refresh(t)
    return _to_out(t)


def _to_out(t: ResponseTemplate) -> TemplateOut:
    return TemplateOut(
        id=t.id,
        code=t.code,
        name=t.name,
        description=t.description or "",
        escalation_level=t.escalation_level,
        subject_template=t.subject_template or "",
        body_template=t.body_template,
        variables=t.variables or [],
        is_active=t.is_active if t.is_active is not None else True,
        updated_at=t.updated_at,
    )


def _seed_from_yaml(db: DbSession) -> None:
    """Seed templates from YAML files if DB is empty."""
    from src.actions.responder import load_all_templates

    templates = load_all_templates()
    for tmpl in templates:
        existing = db.query(ResponseTemplate).filter_by(code=tmpl["code"]).first()
        if existing:
            continue
        db_tmpl = ResponseTemplate(
            code=tmpl["code"],
            name=tmpl.get("name", ""),
            description=tmpl.get("description", ""),
            escalation_level=tmpl.get("escalation_level", 1),
            subject_template=tmpl.get("subject_template", "Re: {original_subject}"),
            body_template=tmpl.get("body_template", ""),
            variables=tmpl.get("variables", []),
            is_active=True,
        )
        db.add(db_tmpl)
    db.commit()
