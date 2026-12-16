from django.utils import timezone

from .models import (GRADE_CHOICES, Application, ApplicationStatus, AssignmentStatus, ContractStatus, Practice,
                     ReportStatus)

GRADE_LABELS = dict(GRADE_CHOICES)


def can_apply(student, place):
    practice = place.practice
    if not practice.enrollment_open:
        return False, "Запись на эту практику закрыта"
    if not practice.groups.filter(pk=student.group_id).exists():
        return False, "Практика не предназначена для вашей группы"
    if not place.published:
        return False, "Место снято с публикации"
    if place.free_slots <= 0:
        return False, "Свободных мест нет - выберите другое место"
    if has_active_application(student, practice):
        return False, "У вас уже есть заявка на эту практику (на рассмотрении или одобренная)"
    return True, ""


def has_active_application(student, practice):
    return Application.objects.filter(student=student, practice=practice,
                                      status__in=[ApplicationStatus.NEW, ApplicationStatus.APPROVED]).exists()


def open_practice(student):
    return (Practice.objects.filter(groups=student.group, enrollment_open=True)
            .order_by("-start_date").first())


def can_propose_own(student):
    practice = open_practice(student)
    if practice is None:
        return False, "Запись на практику для вашей группы закрыта", None
    if has_active_application(student, practice):
        return False, "У вас уже есть заявка на эту практику (на рассмотрении или одобренная)", practice
    return True, "", practice


def can_upload_report(assignment):
    st = assignment.status
    if st in (AssignmentStatus.IN_PROGRESS, AssignmentStatus.REWORK):
        return True, ""
    if st in (AssignmentStatus.ASSIGNED, AssignmentStatus.IN_ORDER):
        if not assignment.reports.exists() and timezone.localdate() > assignment.practice.end_date:
            return True, ""
        return False, "Загрузка отчёта откроется во время практики (после подписания приказа)"
    if st == AssignmentStatus.REPORT_REVIEW:
        return False, "Отчёт на проверке у руководителя от вуза - дождитесь результата"
    if st == AssignmentStatus.ADMITTED:
        return False, "Отчёт принят, вы допущены к защите"
    return False, "Практика завершена"


def can_edit_diary(assignment):
    if assignment.status == AssignmentStatus.COMPLETED:
        return False, "Практика завершена, дневник закрыт"
    return True, ""


def _step(title, state, detail="", date=None, url=None):
    return {"title": title, "state": state, "detail": detail, "date": date, "url": url}


def checklist(student, assignment, applications):
    a = assignment
    steps = []
    approved = next((x for x in applications if x.status == ApplicationStatus.APPROVED), None)
    latest = applications[0] if applications else None
    if approved or a:
        app = approved
        steps.append(_step("Заявка на место практики", "done",
                           f"Одобрена: {app.target_org()}, {app.target_title()}" if app else "Место назначено кафедрой",
                           app.updated_at if app else None))
    elif latest and latest.status == ApplicationStatus.NEW:
        what = (f"своё предприятие {latest.company_name}, кафедра проверяет его" if latest.is_own and not latest.place_id
                else f"{latest.target_org()}, {latest.target_title()}")
        steps.append(_step("Заявка на место практики", "current", f"На рассмотрении: {what}", latest.created_at,
                           "applications"))
    elif latest and latest.status == ApplicationStatus.REJECTED:
        steps.append(_step("Заявка на место практики", "warn",
                           f"Отклонена: {latest.reject_reason or 'без указания причины'}. Выберите другое место",
                           latest.updated_at, "places"))
    else:
        steps.append(_step("Заявка на место практики", "todo",
                           "Выберите место в каталоге или предложите своё предприятие", None, "places"))

    if a:
        steps.append(_step("Направление на практику", "done",
                           f"№ {a.number}, {a.place.organization}" if a.number else str(a.place.organization),
                           None, "assignment"))
        c = a.contract
        if c and c.status in (ContractStatus.ACTIVE, ContractStatus.CLOSED):
            steps.append(_step("Договор с предприятием", "done", f"№ {c.number} - {c.get_status_display()}", c.date))
        elif c:
            steps.append(_step("Договор с предприятием", "current", f"№ {c.number} - {c.get_status_display()}", c.date))
        else:
            steps.append(_step("Договор с предприятием", "todo", "Оформляется кафедрой"))
        if a.order_signed:
            steps.append(_step("Приказ о направлении", "done", f"№ {a.order_number}", a.order_date))
        else:
            steps.append(_step("Приказ о направлении", "todo", "Готовится кафедрой"))
        if a.task_approved:
            steps.append(_step("Индивидуальное задание", "done", "Утверждено руководителем от вуза", None, "assignment"))
        elif a.task:
            steps.append(_step("Индивидуальное задание", "current", "Выдано, ожидает утверждения", None, "assignment"))
        else:
            steps.append(_step("Индивидуальное задание", "todo", "Выдаёт руководитель от вуза"))
        entries = list(a.diary.all())
        n, conf = len(entries), sum(1 for e in entries if e.confirmed)
        if n and conf == n:
            steps.append(_step("Дневник практики", "done", f"Записей: {n}, все подтверждены", None, "diary"))
        elif n:
            steps.append(_step("Дневник практики", "current", f"Записей: {n}, подтверждено: {conf}", None, "diary"))
        else:
            steps.append(_step("Дневник практики", "todo", "Заполняется во время практики", None, "diary"))
        review = getattr(a, "review", None)
        if review:
            steps.append(_step("Отзыв руководителя от предприятия", "done",
                               f"Рекомендуемая оценка: {GRADE_LABELS.get(review.recommended_grade, '')}",
                               review.submitted_at))
        else:
            steps.append(_step("Отзыв руководителя от предприятия", "todo", "Пишет руководитель от предприятия"))
        rep = a.latest_report()
        if rep and rep.status == ReportStatus.ACCEPTED:
            steps.append(_step("Отчёт о практике", "done", f"Версия {rep.version} принята", rep.reviewed_at, "report"))
        elif rep and rep.status == ReportStatus.REWORK:
            steps.append(_step("Отчёт о практике", "warn", f"Версия {rep.version} на доработке: {rep.comment}",
                               rep.reviewed_at, "report"))
        elif rep:
            steps.append(_step("Отчёт о практике", "current", f"Версия {rep.version} на проверке", rep.uploaded_at,
                               "report"))
        else:
            dl = a.practice.report_deadline
            steps.append(_step("Отчёт о практике", "todo",
                               f"Срок сдачи: {dl:%d.%m.%Y}" if dl else "Загружается после практики", None, "report"))
        if a.grade:
            steps.append(_step("Оценка за практику", "done", GRADE_LABELS.get(a.grade, str(a.grade)), a.defense_date,
                               "report"))
        else:
            steps.append(_step("Оценка за практику", "todo", "Выставляется на защите"))
    else:
        for title in ("Направление на практику", "Договор с предприятием", "Приказ о направлении",
                      "Индивидуальное задание", "Дневник практики", "Отзыв руководителя от предприятия",
                      "Отчёт о практике", "Оценка за практику"):
            steps.append(_step(title, "todo"))
    if not any(s["state"] in ("current", "warn") for s in steps):
        for s in steps:
            if s["state"] == "todo":
                s["state"] = "current"
                break
    return steps


def nearest_deadline(practice, assignment):
    if not practice:
        return None
    today = timezone.localdate()
    if today < practice.start_date:
        return "Начало практики", practice.start_date, False
    if today <= practice.end_date:
        return "Окончание практики", practice.end_date, False
    rep = assignment.latest_report() if assignment else None
    accepted = rep is not None and rep.status == ReportStatus.ACCEPTED
    if assignment and practice.report_deadline and not accepted and not assignment.grade:
        return "Срок сдачи отчёта", practice.report_deadline, today > practice.report_deadline
    if assignment and assignment.defense_date and assignment.defense_date >= today:
        return "Защита практики", assignment.defense_date, False
    return None
