import uuid
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import events
from .files import file_response
from .forms import ApplicationForm, DiaryEntryForm, OwnPlaceForm, ReportUploadForm, ReviewForm, ScanUploadForm
from .models import (Application, ApplicationKind, ApplicationStatus, Assignment, AssignmentStatus, Contract,
                     ContractStatus, DiaryEntry, Organization, Place, Practice, ReportVersion, Review)
from .rules import (can_apply, can_edit_diary, can_propose_own, can_upload_report, checklist, nearest_deadline)


def student_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        student = getattr(request.user, "student", None)
        if student is None:
            if hasattr(request.user, "company_supervisor"):
                return redirect("company_home")
            if request.user.is_staff:
                return redirect("admin:index")
            raise Http404("Страница доступна только студентам")
        request.student = student
        return view(request, *args, **kwargs)
    return wrapper


def company_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        sup = getattr(request.user, "company_supervisor", None)
        if sup is None:
            if hasattr(request.user, "student"):
                return redirect("dashboard")
            if request.user.is_staff:
                return redirect("admin:index")
            raise Http404("Страница доступна руководителям практики от предприятий")
        request.supervisor = sup
        return view(request, *args, **kwargs)
    return wrapper


def _assignment_or_none(student):
    return student.current_assignment()


def _uuid(value):
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@student_required
def dashboard(request):
    st = request.student
    a = _assignment_or_none(st)
    apps = list(st.applications.select_related("place__organization", "practice"))
    practice = a.practice if a else Practice.objects.filter(groups=st.group).order_by("-start_date").first()
    can_own, _, _ = can_propose_own(st)
    pending = next((x for x in apps if x.status == ApplicationStatus.NEW), None)
    return render(request, "portal/dashboard.html", {
        "student": st, "assignment": a, "practice": practice, "can_own": can_own and not a, "pending": pending,
        "steps": checklist(st, a, apps),
        "deadline": nearest_deadline(practice, a),
        "today": timezone.localdate(),
    })


@student_required
def places(request):
    st = request.student
    qs = (Place.objects.filter(published=True, practice__groups=st.group)
          .select_related("organization", "practice", "supervisor").distinct())
    org = request.GET.get("org", "")
    only_free = request.GET.get("free") == "1"
    if org:
        qs = qs.filter(organization__ext_id=org)
    if only_free:
        qs = qs.filter(free_slots__gt=0)
    orgs = Organization.objects.filter(places__published=True, places__practice__groups=st.group).distinct()
    can_own, own_reason, _ = can_propose_own(st)
    return render(request, "portal/places.html", {"places": qs, "orgs": orgs, "org": org, "only_free": only_free,
                                                  "can_own": can_own, "own_reason": own_reason})


@student_required
def own_place(request):
    st = request.student
    ok, reason, practice = can_propose_own(st)
    form = OwnPlaceForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if not ok:
            messages.error(request, reason)
            return redirect("own_place")
        if form.is_valid():
            c = form.cleaned_data
            with transaction.atomic():
                app = Application(student=st, practice=practice, kind=ApplicationKind.OWN, comment=c["comment"],
                                  **{k: c[k] for k in ("company_name", "company_inn", "company_address",
                                                       "company_unit", "supervisor_name", "supervisor_position",
                                                       "supervisor_phone", "supervisor_email")})
                letter = c.get("consent_letter")
                if letter:
                    app.consent_letter.save(letter.name, letter, save=False)
                    app.consent_name = letter.name
                app.save()
                events.emit_application_created(app)
            messages.success(request, "Заявка на своё место отправлена. Кафедра проверит предприятие, заведёт место "
                                      "в 1С и сообщит решение на портале - повторно подавать заявку не нужно.")
            return redirect("applications")
    return render(request, "portal/own_place.html", {"form": form, "can": ok, "reason": reason,
                                                     "practice": practice})


@student_required
def place_detail(request, ext_id):
    st = request.student
    place = get_object_or_404(Place.objects.select_related("organization", "practice", "supervisor"), ext_id=ext_id)
    ok, reason = can_apply(st, place)
    form = ApplicationForm(request.POST or None)
    if request.method == "POST":
        if not ok:
            messages.error(request, reason)
            return redirect("place_detail", ext_id=ext_id)
        if form.is_valid():
            with transaction.atomic():
                app = Application.objects.create(student=st, practice=place.practice, place=place,
                                                 comment=form.cleaned_data["comment"])
                events.emit_application_created(app)
            messages.success(request, "Заявка подана. Кафедра рассмотрит её и сообщит решение на портале.")
            return redirect("applications")
    return render(request, "portal/place_detail.html", {"place": place, "can": ok, "reason": reason, "form": form})


@student_required
def applications(request):
    apps = request.student.applications.select_related("place__organization", "practice")
    can_own, own_reason, _ = can_propose_own(request.student)
    return render(request, "portal/applications.html", {"apps": apps, "can_own": can_own, "own_reason": own_reason})


@require_POST
@student_required
def application_withdraw(request, pk):
    app = get_object_or_404(Application, pk=pk, student=request.student)
    if app.status != ApplicationStatus.NEW:
        messages.error(request, "Отозвать можно только заявку, которая ещё на рассмотрении")
    else:
        with transaction.atomic():
            app.status = ApplicationStatus.WITHDRAWN
            app.save(update_fields=["status", "updated_at"])
            events.emit_application_withdrawn(app)
        messages.success(request, "Заявка отозвана")
    return redirect("applications")


@student_required
def assignment(request):
    a = _assignment_or_none(request.student)
    return render(request, "portal/assignment.html", {"a": a})


@student_required
def assignment_print(request):
    a = _assignment_or_none(request.student)
    if not a:
        raise Http404("Направление ещё не оформлено")
    return render(request, "portal/assignment_print.html", {"a": a, "today": timezone.localdate()})


@student_required
def diary(request):
    a = _assignment_or_none(request.student)
    if not a:
        return render(request, "portal/diary.html", {"a": None})
    editable, reason = can_edit_diary(a)
    edit = None
    if request.GET.get("edit"):
        edit = DiaryEntry.objects.filter(pk=_uuid(request.GET["edit"]), assignment=a, confirmed=False).first()
    if request.method == "POST":
        if not editable:
            messages.error(request, reason)
            return redirect("diary")
        action = request.POST.get("action", "save")
        if action == "delete":
            entry = get_object_or_404(DiaryEntry, pk=_uuid(request.POST.get("entry")), assignment=a)
            if entry.confirmed:
                messages.error(request, "Подтверждённую запись удалить нельзя")
            else:
                with transaction.atomic():
                    entry.delete()
                    events.emit_diary(a)
                messages.success(request, "Запись удалена")
            return redirect("diary")
        entry = None
        if request.POST.get("entry"):
            entry = get_object_or_404(DiaryEntry, pk=_uuid(request.POST["entry"]), assignment=a)
            if entry.confirmed:
                messages.error(request, "Запись подтверждена руководителем, изменить её нельзя")
                return redirect("diary")
        form = DiaryEntryForm(request.POST, instance=entry, assignment=a)
        if form.is_valid():
            d = form.cleaned_data["date"]
            with transaction.atomic():
                same_day = DiaryEntry.objects.filter(assignment=a, date=d).exclude(pk=getattr(entry, "pk", None)).first()
                if same_day:
                    same_day.text = form.cleaned_data["text"]
                    same_day.save()
                    if entry:
                        entry.delete()
                else:
                    obj = form.save(commit=False)
                    obj.assignment = a
                    obj.save()
                events.emit_diary(a)
            messages.success(request, "Запись дневника сохранена")
            return redirect("diary")
    else:
        form = DiaryEntryForm(instance=edit, assignment=a,
                              initial=None if edit else {"date": timezone.localdate() if a.practice.start_date <= timezone.localdate() <= a.practice.end_date else a.practice.start_date})
    entries = a.diary.all()
    return render(request, "portal/diary.html", {
        "a": a, "entries": entries, "form": form, "edit": edit, "editable": editable, "reason": reason,
        "confirmed": sum(1 for e in entries if e.confirmed),
    })


@student_required
def report(request):
    a = _assignment_or_none(request.student)
    if not a:
        return render(request, "portal/report.html", {"a": None})
    ok, reason = can_upload_report(a)
    form = ReportUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST":
        if not ok:
            messages.error(request, reason)
            return redirect("report")
        if form.is_valid():
            f = form.cleaned_data["file"]
            with transaction.atomic():
                last = a.reports.aggregate(m=Max("version"))["m"] or 0
                rv = ReportVersion(assignment=a, version=last + 1, file_name=f.name)
                rv.file.save(f.name, f, save=False)
                rv.save()
                a.status = AssignmentStatus.REPORT_REVIEW
                a.save(update_fields=["status"])
                events.emit_report_uploaded(rv)
            messages.success(request, f"Отчёт (версия {rv.version}) загружен и отправлен на проверку")
            return redirect("report")
    return render(request, "portal/report.html", {"a": a, "versions": a.reports.select_related("reviewer"),
                                                  "can": ok, "reason": reason, "form": form})


@login_required
def report_file(request, pk):
    rv = get_object_or_404(ReportVersion.objects.select_related("assignment__student", "assignment__company_supervisor"),
                           pk=pk)
    u = request.user
    allowed = (u.is_staff or (hasattr(u, "student") and rv.assignment.student_id == u.student.pk)
               or (hasattr(u, "company_supervisor") and rv.assignment.company_supervisor_id == u.company_supervisor.pk))
    if not allowed:
        raise Http404
    return file_response(rv.file, rv.file_name, attachment=True)


@company_required
def company_home(request):
    sup = request.supervisor
    items = (Assignment.objects.filter(company_supervisor=sup)
             .select_related("student__group", "place", "practice")
             .annotate(diary_total=Count("diary", distinct=True),
                       diary_confirmed=Count("diary", filter=Q(diary__confirmed=True), distinct=True)))
    reviewed = set(Review.objects.filter(assignment__in=items).values_list("assignment_id", flat=True))
    return render(request, "portal/company_home.html", {"sup": sup, "items": items, "reviewed": reviewed})


@company_required
def company_contracts(request):
    sup = request.supervisor
    contracts = Contract.objects.filter(organization=sup.organization).order_by("-date")
    if request.method == "POST":
        c = get_object_or_404(Contract, pk=_int(request.POST.get("contract")), organization=sup.organization)
        form = ScanUploadForm(request.POST, request.FILES)
        if c.status != ContractStatus.SIGNING:
            messages.error(request, "Скан можно загрузить только для договора, ожидающего подписи предприятия")
        elif form.is_valid():
            f = form.cleaned_data["scan"]
            with transaction.atomic():
                c.scan.save(f"{c.ext_id}{'.' + f.name.rsplit('.', 1)[-1].lower() if '.' in f.name else ''}", f, save=False)
                c.scan_name = f.name
                c.scan_uploaded_at = timezone.now()
                c.save()
                events.emit_contract_signed(c)
            messages.success(request, f"Скан договора № {c.number} загружен. Кафедра подтвердит договор при обмене.")
        else:
            messages.error(request, "; ".join(e for errs in form.errors.values() for e in errs))
        return redirect("company_contracts")
    return render(request, "portal/company_contracts.html", {"sup": sup, "contracts": contracts,
                                                             "form": ScanUploadForm()})


def _my_assignment(request, ext_id):
    return get_object_or_404(Assignment.objects.select_related("student__group", "place", "practice"),
                             ext_id=ext_id, company_supervisor=request.supervisor)


@company_required
def company_diary(request, ext_id):
    a = _my_assignment(request, ext_id)
    if request.method == "POST":
        ids = [x for x in map(_uuid, request.POST.getlist("confirm")) if x]
        with transaction.atomic():
            n = DiaryEntry.objects.filter(assignment=a, pk__in=ids, confirmed=False).update(
                confirmed=True, confirmed_at=timezone.now())
            if n:
                events.emit_diary(a)
        if n:
            messages.success(request, f"Подтверждено записей: {n}")
        else:
            messages.info(request, "Не отмечено ни одной неподтверждённой записи")
        return redirect("company_diary", ext_id=ext_id)
    entries = a.diary.all()
    return render(request, "portal/company_diary.html", {"a": a, "entries": entries,
                                                         "pending": sum(1 for e in entries if not e.confirmed)})


@company_required
def company_review(request, ext_id):
    a = _my_assignment(request, ext_id)
    review = Review.objects.filter(assignment=a).first()
    initial = {"text": review.text, "recommended_grade": review.recommended_grade} if review else None
    form = ReviewForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            review, _ = Review.objects.update_or_create(assignment=a, defaults={
                "supervisor": request.supervisor, "text": form.cleaned_data["text"],
                "recommended_grade": form.cleaned_data["recommended_grade"], "submitted_at": timezone.now()})
            events.emit_review(review)
        messages.success(request, "Отзыв отправлен на кафедру")
        return redirect("company_home")
    return render(request, "portal/company_review.html", {"a": a, "form": form, "review": review})
