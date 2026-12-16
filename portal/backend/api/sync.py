from django.db import transaction
from django.db.models import ProtectedError
from django.utils import timezone
from ninja import Router

from portal.models import (Application, Assignment, CompanySupervisor, Contract, Group, Organization, Place,
                           Practice, ReportVersion, Student, UniversitySupervisor, User)

from . import schemas as s

router = Router()


class BatchError(Exception):
    def __init__(self, message, index=None):
        super().__init__(message)
        self.message = message
        self.index = index


def ref(model, value, label, required=True, field="ext_id"):
    if value is None:
        if required:
            raise BatchError(f"{label} is required")
        return None
    obj = model.objects.filter(**{field: value}).first()
    if obj is None:
        raise BatchError(f"{label} {value} not found")
    return obj


def aware(value):
    if value is not None and timezone.is_naive(value):
        return timezone.make_aware(value)
    return value


def delete_or_hide(model, ext_id, hide=None):
    obj = model.objects.filter(ext_id=ext_id).first()
    if obj is None:
        return
    try:
        with transaction.atomic():
            obj.delete()
    except ProtectedError:
        if hide:
            hide(obj)


def upsert(model, ext_id, **fields):
    _, created = model.objects.update_or_create(ext_id=ext_id, defaults=fields)
    return created


def upsert_user(user, login, full_name, role, password, email=""):
    login = (login or "").strip()
    if user is None:
        if not login:
            raise BatchError("login is required")
        user = User.objects.filter(username=login).first()
        if user is not None and (hasattr(user, "student") or hasattr(user, "company_supervisor")):
            raise BatchError(f"login {login} already used")
        if user is None:
            user = User(username=login)
            if not password:
                user.set_unusable_password()
    elif login and login != user.username:
        if User.objects.filter(username=login).exclude(pk=user.pk).exists():
            raise BatchError(f"login {login} already used")
        user.username = login
    if password:
        user.set_password(password)
    user.role = role
    user.full_name = full_name
    user.email = email or ""
    user.is_active = True
    user.save()
    return user


def deactivate(model, ext_id):
    obj = model.objects.filter(ext_id=ext_id).select_related("user").first()
    if obj:
        obj.user.is_active = False
        obj.user.save(update_fields=["is_active"])


def apply_group(it: s.GroupIn):
    if it.deleted:
        return delete_or_hide(Group, it.id)
    return upsert(Group, it.id, name=it.name, direction=it.direction, profile=it.profile, course=it.course)


def apply_organization(it: s.OrganizationIn):
    if it.deleted:
        return delete_or_hide(Organization, it.id)
    return upsert(Organization, it.id, name=it.name, inn=it.inn, address=it.address, phone=it.phone, email=it.email)


def apply_university_supervisor(it: s.UniversitySupervisorIn):
    if it.deleted:
        return delete_or_hide(UniversitySupervisor, it.id)
    return upsert(UniversitySupervisor, it.id, full_name=it.full_name, position=it.position, email=it.email)


def apply_company_supervisor(it: s.CompanySupervisorIn):
    if it.deleted:
        return deactivate(CompanySupervisor, it.id)
    org = ref(Organization, it.organization, "organization")
    obj = CompanySupervisor.objects.filter(ext_id=it.id).select_related("user").first()
    created = obj is None
    user = upsert_user(None if created else obj.user, it.login, it.full_name, User.Role.COMPANY, it.password, it.email)
    if created:
        obj = CompanySupervisor(ext_id=it.id, user=user)
    obj.organization = org
    obj.full_name, obj.position, obj.phone, obj.email = it.full_name, it.position, it.phone, it.email
    obj.save()
    return created


def apply_student(it: s.StudentIn):
    if it.deleted:
        return deactivate(Student, it.id)
    group = ref(Group, it.group, "group")
    obj = Student.objects.filter(ext_id=it.id).select_related("user").first()
    created = obj is None
    user = upsert_user(None if created else obj.user, it.login, it.full_name, User.Role.STUDENT, it.password, it.email)
    if created:
        obj = Student(ext_id=it.id, user=user)
    obj.group = group
    obj.full_name, obj.record_book, obj.email, obj.phone = it.full_name, it.record_book, it.email, it.phone
    obj.save()
    return created


def apply_practice(it: s.PracticeIn):
    if it.deleted:
        return delete_or_hide(Practice, it.id, hide=lambda p: Practice.objects.filter(pk=p.pk).update(
            enrollment_open=False))
    if it.start_date is None or it.end_date is None:
        raise BatchError("practice: start_date and end_date are required")
    groups = [ref(Group, g, "group") for g in it.groups]
    obj, created = Practice.objects.update_or_create(ext_id=it.id, defaults=dict(
        name=it.name, kind=it.kind, type=it.type, year=it.year, course=it.course, start_date=it.start_date,
        end_date=it.end_date, report_deadline=it.report_deadline, enrollment_open=it.enrollment_open))
    obj.groups.set(groups)
    return created


def apply_place(it: s.PlaceIn):
    if it.deleted:
        return delete_or_hide(Place, it.id, hide=lambda p: Place.objects.filter(pk=p.pk).update(published=False))
    return upsert(Place, it.id,
                  organization=ref(Organization, it.organization, "organization"),
                  practice=ref(Practice, it.practice, "practice"),
                  supervisor=ref(CompanySupervisor, it.supervisor, "company-supervisor", required=False),
                  title=it.title, description=it.description, address=it.address,
                  slots=it.slots, free_slots=it.free_slots, published=it.published,
                  reserved_for=ref(Student, it.student, "student", required=False))


def apply_contract(it: s.ContractIn):
    if it.deleted:
        return delete_or_hide(Contract, it.id)
    return upsert(Contract, it.id, number=it.number, date=it.date,
                  organization=ref(Organization, it.organization, "organization"),
                  start_date=it.start_date, end_date=it.end_date, status=it.status)


def apply_application(it: s.ApplicationDecisionIn):
    app = ref(Application, it.id, "application", field="id")
    if it.deleted:
        return False
    app.status = it.status
    app.reject_reason = it.reject_reason
    fields = ["status", "reject_reason", "updated_at"]
    if it.place is not None:
        app.place = ref(Place, it.place, "place")
        fields.append("place")
    app.save(update_fields=fields)
    return False


def apply_assignment(it: s.AssignmentIn):
    if it.deleted:
        return delete_or_hide(Assignment, it.id)
    return upsert(Assignment, it.id,
                  application=ref(Application, it.application, "application", required=False, field="id"),
                  number=it.number,
                  student=ref(Student, it.student, "student"),
                  practice=ref(Practice, it.practice, "practice"),
                  place=ref(Place, it.place, "place"),
                  contract=ref(Contract, it.contract, "contract", required=False),
                  university_supervisor=ref(UniversitySupervisor, it.university_supervisor, "university-supervisor",
                                            required=False),
                  company_supervisor=ref(CompanySupervisor, it.company_supervisor, "company-supervisor",
                                         required=False),
                  task=it.task, task_approved=it.task_approved, order_number=it.order_number,
                  order_date=it.order_date, order_signed=it.order_signed, status=it.status,
                  grade=it.grade, defense_date=it.defense_date)


def apply_report(it: s.ReportReviewIn):
    rv = ref(ReportVersion, it.id, "report", field="id")
    if it.deleted:
        return False
    rv.status = it.status
    rv.comment = it.comment
    rv.reviewed_at = aware(it.reviewed_at)
    rv.reviewer = ref(UniversitySupervisor, it.reviewer, "university-supervisor", required=False)
    rv.save(update_fields=["status", "comment", "reviewed_at", "reviewer"])
    return False


def run_batch(handler, items):
    created = updated = 0
    try:
        with transaction.atomic():
            for index, item in enumerate(items):
                try:
                    if handler(item):
                        created += 1
                    else:
                        updated += 1
                except BatchError as e:
                    e.index = index
                    raise
    except BatchError as e:
        return 400, {"status": "error", "message": e.message, "index": e.index}
    return 200, {"status": "ok", "created": created, "updated": updated}


SYNC_TYPES = {
    "groups": (s.GroupIn, apply_group, "Группы"),
    "organizations": (s.OrganizationIn, apply_organization, "Предприятия"),
    "university-supervisors": (s.UniversitySupervisorIn, apply_university_supervisor, "Руководители от вуза"),
    "company-supervisors": (s.CompanySupervisorIn, apply_company_supervisor,
                            "Руководители от предприятий (+ учётные записи портала)"),
    "students": (s.StudentIn, apply_student, "Студенты (+ учётные записи портала)"),
    "practices": (s.PracticeIn, apply_practice, "Практики: сроки, группы, запись открыта"),
    "places": (s.PlaceIn, apply_place, "Места практики со свободными местами"),
    "contracts": (s.ContractIn, apply_contract, "Договоры о практике"),
    "applications": (s.ApplicationDecisionIn, apply_application,
                     "Решение по заявке: статус, причина отказа, место (для своего предприятия)"),
    "assignments": (s.AssignmentIn, apply_assignment,
                    "Направления: место, руководители, задание, приказ, статус, оценка"),
    "reports": (s.ReportReviewIn, apply_report, "Результат проверки версии отчёта"),
}


def sync_dicts(kind, items):
    schema, handler, _ = SYNC_TYPES[kind]
    return run_batch(handler, [schema(**d) for d in items])


def _register(kind, schema, handler, title):
    batch_schema = s.batch_of(schema)

    def endpoint(request, batch: batch_schema):
        return run_batch(handler, batch.items)

    endpoint.__name__ = "sync_" + kind.replace("-", "_")
    router.post(f"/{kind}/", response={200: s.SyncResultOut, 400: s.ErrorOut}, summary=title,
                operation_id=endpoint.__name__,
                description="Пакет {\"items\": [...]}; создание или обновление по UUID в одной транзакции.")(endpoint)


for _kind, (_schema, _handler, _title) in SYNC_TYPES.items():
    _register(_kind, _schema, _handler, _title)
