from django.utils import timezone

from .models import OutboxEvent


def iso_dt(value):
    if value is None:
        return None
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.replace(tzinfo=None, microsecond=0).isoformat()


def iso_date(value):
    return value.isoformat() if value else None


def emit(type_, data):
    return OutboxEvent.objects.create(type=type_, data=data)


def emit_application_created(app):
    return emit("application.created", {
        "id": str(app.id),
        "student": str(app.student.ext_id),
        "practice": str(app.practice.ext_id),
        "place": str(app.place.ext_id),
        "comment": app.comment,
        "created_at": iso_dt(app.created_at),
    })


def emit_application_withdrawn(app):
    return emit("application.withdrawn", {"id": str(app.id)})


def emit_diary(assignment):
    entries = [{
        "id": str(e.id),
        "date": iso_date(e.date),
        "text": e.text,
        "confirmed": e.confirmed,
        "confirmed_at": iso_dt(e.confirmed_at),
    } for e in assignment.diary.order_by("date")]
    return emit("diary.updated", {"assignment": str(assignment.ext_id), "entries": entries})


def emit_review(review):
    return emit("review.submitted", {
        "id": str(review.id),
        "assignment": str(review.assignment.ext_id),
        "supervisor": str(review.supervisor.ext_id),
        "text": review.text,
        "recommended_grade": int(review.recommended_grade),
        "submitted_at": iso_dt(review.submitted_at),
    })


def emit_contract_signed(contract):
    return emit("contract.signed", {
        "contract": str(contract.ext_id),
        "file_id": str(contract.ext_id),
        "file_name": contract.scan_name,
        "uploaded_at": iso_dt(contract.scan_uploaded_at),
    })


def emit_report_uploaded(report):
    return emit("report.uploaded", {
        "id": str(report.id),
        "assignment": str(report.assignment.ext_id),
        "version": report.version,
        "file_id": str(report.id),
        "file_name": report.file_name,
        "size": report.file.size,
        "uploaded_at": iso_dt(report.uploaded_at),
    })
