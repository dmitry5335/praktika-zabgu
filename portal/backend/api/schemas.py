from datetime import date as Date, datetime as DateTime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from ninja import Schema
from pydantic import Field, create_model

PracticeKindCode = Literal["educational", "production", "pre_diploma"]
ApplicationStatusCode = Literal["new", "approved", "rejected", "withdrawn"]
ContractStatusCode = Literal["draft", "signing", "active", "closed"]
AssignmentStatusCode = Literal["assigned", "in_order", "in_progress", "report_review", "rework", "admitted",
                               "completed"]
ReportStatusCode = Literal["review", "rework", "accepted"]


class SyncItem(Schema):
    id: UUID = Field(..., description="UUID ссылки 1С (Ссылка.УникальныйИдентификатор())")
    deleted: bool = Field(False, description="объект помечен на удаление в 1С")


class GroupIn(SyncItem):
    name: str = ""
    direction: str = ""
    profile: str = ""
    course: int = 1


class OrganizationIn(SyncItem):
    name: str = ""
    inn: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""


class UniversitySupervisorIn(SyncItem):
    full_name: str = ""
    position: str = ""
    email: str = ""


class CompanySupervisorIn(SyncItem):
    organization: Optional[UUID] = None
    full_name: str = ""
    position: str = ""
    phone: str = ""
    email: str = ""
    login: str = ""
    password: Optional[str] = Field(None, description="первичный пароль; передаётся, пока 1С не получила ответ 200")


class StudentIn(SyncItem):
    full_name: str = ""
    group: Optional[UUID] = None
    record_book: str = ""
    email: str = ""
    phone: str = ""
    login: str = ""
    password: Optional[str] = Field(None, description="первичный пароль; передаётся, пока 1С не получила ответ 200")


class PracticeIn(SyncItem):
    name: str = ""
    kind: PracticeKindCode = "production"
    type: str = ""
    year: str = ""
    course: int = 1
    start_date: Optional[Date] = None
    end_date: Optional[Date] = None
    report_deadline: Optional[Date] = None
    enrollment_open: bool = False
    groups: List[UUID] = []


class PlaceIn(SyncItem):
    organization: Optional[UUID] = None
    practice: Optional[UUID] = None
    title: str = ""
    description: str = ""
    address: str = ""
    slots: int = Field(0, ge=0)
    free_slots: int = Field(0, ge=0)
    supervisor: Optional[UUID] = None
    published: bool = True
    student: Optional[UUID] = Field(None, description="студент, за которым закреплено место (своё предприятие)")


class ContractIn(SyncItem):
    number: str = ""
    date: Optional[Date] = None
    organization: Optional[UUID] = None
    start_date: Optional[Date] = None
    end_date: Optional[Date] = None
    status: ContractStatusCode = "draft"


class ApplicationDecisionIn(SyncItem):
    id: UUID = Field(..., description="UUID заявки на портале (ИдентификаторПортала в 1С)")
    status: ApplicationStatusCode
    reject_reason: str = ""
    place: Optional[UUID] = Field(None, description="место 1С, заведённое по заявке на своё предприятие")


class AssignmentIn(SyncItem):
    application: Optional[UUID] = Field(None, description="UUID заявки портала, если направление создано по заявке")
    number: str = ""
    student: Optional[UUID] = None
    practice: Optional[UUID] = None
    place: Optional[UUID] = None
    contract: Optional[UUID] = None
    university_supervisor: Optional[UUID] = None
    company_supervisor: Optional[UUID] = None
    task: str = ""
    task_approved: bool = False
    order_number: str = ""
    order_date: Optional[Date] = None
    order_signed: bool = False
    status: AssignmentStatusCode = "assigned"
    grade: Optional[int] = Field(None, ge=2, le=5)
    defense_date: Optional[Date] = None


class ReportReviewIn(SyncItem):
    id: UUID = Field(..., description="UUID версии отчёта на портале")
    status: ReportStatusCode
    comment: str = ""
    reviewed_at: Optional[DateTime] = None
    reviewer: Optional[UUID] = None


def batch_of(schema):
    return create_model(f"{schema.__name__}Batch", __base__=Schema, items=(List[schema], ...))


class SyncResultOut(Schema):
    status: str = "ok"
    created: int
    updated: int


class ErrorOut(Schema):
    status: str = "error"
    message: str
    index: Optional[int] = None


class EventOut(Schema):
    id: int
    type: str
    created_at: str
    data: Dict[str, Any]


class EventsPageOut(Schema):
    status: str = "ok"
    last_id: int
    events: List[EventOut]


class AckIn(Schema):
    last_id: int


class StatusOut(Schema):
    status: str = "ok"


class PingOut(Schema):
    status: str = "ok"
    server_time: str
