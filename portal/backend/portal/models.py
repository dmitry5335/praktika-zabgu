import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Студент"
        COMPANY = "company", "Руководитель от предприятия"

    role = models.CharField("роль", max_length=10, choices=Role.choices, blank=True)
    full_name = models.CharField("ФИО", max_length=150, blank=True)

    class Meta:
        verbose_name = "пользователь"
        verbose_name_plural = "пользователи"

    def display_name(self):
        return self.full_name or self.get_full_name() or self.username


class PracticeKind(models.TextChoices):
    EDUCATIONAL = "educational", "Учебная"
    PRODUCTION = "production", "Производственная"
    PRE_DIPLOMA = "pre_diploma", "Преддипломная"


class ApplicationStatus(models.TextChoices):
    NEW = "new", "На рассмотрении"
    APPROVED = "approved", "Одобрена"
    REJECTED = "rejected", "Отклонена"
    WITHDRAWN = "withdrawn", "Отозвана студентом"


class ApplicationKind(models.TextChoices):
    CATALOG = "catalog", "Место из каталога"
    OWN = "own", "Своё предприятие"


class ContractStatus(models.TextChoices):
    DRAFT = "draft", "Проект"
    SIGNING = "signing", "Ожидает подписи предприятия"
    ACTIVE = "active", "Действует"
    CLOSED = "closed", "Завершён"


class AssignmentStatus(models.TextChoices):
    ASSIGNED = "assigned", "Место согласовано"
    IN_ORDER = "in_order", "Включён в приказ"
    IN_PROGRESS = "in_progress", "Проходит практику"
    REPORT_REVIEW = "report_review", "Отчёт на проверке"
    REWORK = "rework", "Отчёт на доработке"
    ADMITTED = "admitted", "Допущен к защите"
    COMPLETED = "completed", "Практика завершена"


class ReportStatus(models.TextChoices):
    REVIEW = "review", "На проверке"
    REWORK = "rework", "На доработке"
    ACCEPTED = "accepted", "Принят"


GRADE_CHOICES = [(5, "отлично"), (4, "хорошо"), (3, "удовл."), (2, "неудовл.")]


class Synced(models.Model):
    ext_id = models.UUIDField("UUID в 1С", unique=True)
    synced_at = models.DateTimeField("получено из 1С", auto_now=True)

    class Meta:
        abstract = True


class Group(Synced):
    name = models.CharField("шифр", max_length=20)
    direction = models.CharField("направление подготовки", max_length=150, blank=True)
    profile = models.CharField("профиль", max_length=150, blank=True)
    course = models.PositiveSmallIntegerField("курс", default=1)

    class Meta:
        verbose_name = "группа"
        verbose_name_plural = "группы"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Student(Synced):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student")
    full_name = models.CharField("ФИО", max_length=150)
    group = models.ForeignKey(Group, on_delete=models.PROTECT, related_name="students", verbose_name="группа")
    record_book = models.CharField("номер зачётки", max_length=20, blank=True)
    email = models.EmailField("e-mail", blank=True)
    phone = models.CharField("телефон", max_length=20, blank=True)

    class Meta:
        verbose_name = "студент"
        verbose_name_plural = "студенты"
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name

    def current_assignment(self):
        return (self.assignments.select_related("practice", "place__organization", "contract",
                                                "university_supervisor", "company_supervisor")
                .order_by("-practice__start_date", "-synced_at").first())


class Organization(Synced):
    name = models.CharField("наименование", max_length=150)
    inn = models.CharField("ИНН", max_length=12, blank=True)
    address = models.CharField("адрес", max_length=250, blank=True)
    phone = models.CharField("телефон", max_length=20, blank=True)
    email = models.EmailField("e-mail", blank=True)

    class Meta:
        verbose_name = "предприятие"
        verbose_name_plural = "предприятия"
        ordering = ["name"]

    def __str__(self):
        return self.name


class CompanySupervisor(Synced):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="company_supervisor")
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="supervisors",
                                     verbose_name="предприятие")
    full_name = models.CharField("ФИО", max_length=150)
    position = models.CharField("должность", max_length=100, blank=True)
    phone = models.CharField("телефон", max_length=20, blank=True)
    email = models.EmailField("e-mail", blank=True)

    class Meta:
        verbose_name = "руководитель от предприятия"
        verbose_name_plural = "руководители от предприятий"
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class UniversitySupervisor(Synced):
    full_name = models.CharField("ФИО", max_length=150)
    position = models.CharField("должность", max_length=100, blank=True)
    email = models.EmailField("e-mail", blank=True)

    class Meta:
        verbose_name = "руководитель от вуза"
        verbose_name_plural = "руководители от вуза"
        ordering = ["full_name"]

    def __str__(self):
        return self.full_name


class Practice(Synced):
    name = models.CharField("наименование", max_length=150)
    kind = models.CharField("вид", max_length=20, choices=PracticeKind.choices, default=PracticeKind.PRODUCTION)
    type = models.CharField("тип", max_length=150, blank=True)
    year = models.CharField("учебный год", max_length=9, blank=True)
    course = models.PositiveSmallIntegerField("курс", default=1)
    start_date = models.DateField("начало")
    end_date = models.DateField("окончание")
    report_deadline = models.DateField("срок сдачи отчёта", null=True, blank=True)
    enrollment_open = models.BooleanField("запись открыта", default=False)
    groups = models.ManyToManyField(Group, related_name="practices", blank=True, verbose_name="группы")

    class Meta:
        verbose_name = "практика"
        verbose_name_plural = "практики"
        ordering = ["-start_date"]

    def __str__(self):
        return self.name


class Place(Synced):
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="places",
                                     verbose_name="предприятие")
    practice = models.ForeignKey(Practice, on_delete=models.PROTECT, related_name="places", verbose_name="практика")
    title = models.CharField("направление работ", max_length=150)
    description = models.TextField("описание задач", blank=True)
    address = models.CharField("адрес", max_length=250, blank=True)
    slots = models.PositiveSmallIntegerField("мест всего", default=0)
    free_slots = models.PositiveSmallIntegerField("свободно", default=0)
    supervisor = models.ForeignKey(CompanySupervisor, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="places", verbose_name="руководитель")
    published = models.BooleanField("опубликовано", default=True)
    reserved_for = models.ForeignKey("Student", on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="reserved_places", verbose_name="закреплено за студентом")

    class Meta:
        verbose_name = "место практики"
        verbose_name_plural = "места практики"
        ordering = ["organization__name", "title"]

    def __str__(self):
        return f"{self.organization} - {self.title}"


class Contract(Synced):
    number = models.CharField("номер", max_length=20, blank=True)
    date = models.DateField("дата", null=True, blank=True)
    organization = models.ForeignKey(Organization, on_delete=models.PROTECT, related_name="contracts",
                                     verbose_name="предприятие")
    start_date = models.DateField("действует с", null=True, blank=True)
    end_date = models.DateField("действует по", null=True, blank=True)
    status = models.CharField("статус", max_length=10, choices=ContractStatus.choices, default=ContractStatus.DRAFT)
    scan = models.FileField("скан подписанного договора", upload_to="contracts/", null=True, blank=True)
    scan_name = models.CharField("имя файла скана", max_length=200, blank=True)
    scan_uploaded_at = models.DateTimeField("скан загружен", null=True, blank=True)

    class Meta:
        verbose_name = "договор о практике"
        verbose_name_plural = "договоры о практике"
        ordering = ["-date", "number"]

    def __str__(self):
        return f"Договор № {self.number}" if self.number else "Договор (без номера)"


def consent_upload_to(instance, filename):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"consent/{instance.id}.{ext}"


class Application(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="applications", verbose_name="студент")
    practice = models.ForeignKey(Practice, on_delete=models.PROTECT, related_name="applications",
                                 verbose_name="практика")
    kind = models.CharField("вид заявки", max_length=10, choices=ApplicationKind.choices,
                            default=ApplicationKind.CATALOG)
    place = models.ForeignKey(Place, on_delete=models.PROTECT, related_name="applications", verbose_name="место",
                              null=True, blank=True)
    company_name = models.CharField("предприятие", max_length=150, blank=True)
    company_inn = models.CharField("ИНН предприятия", max_length=12, blank=True)
    company_address = models.CharField("адрес предприятия", max_length=250, blank=True)
    company_unit = models.CharField("подразделение, направление работ", max_length=150, blank=True)
    supervisor_name = models.CharField("руководитель от предприятия (ФИО)", max_length=150, blank=True)
    supervisor_position = models.CharField("должность руководителя", max_length=100, blank=True)
    supervisor_phone = models.CharField("телефон руководителя", max_length=20, blank=True)
    supervisor_email = models.EmailField("e-mail руководителя", blank=True)
    consent_letter = models.FileField("письмо-согласие предприятия", upload_to=consent_upload_to, null=True,
                                      blank=True)
    consent_name = models.CharField("имя файла письма", max_length=200, blank=True)
    comment = models.TextField("комментарий студента", blank=True)
    status = models.CharField("статус", max_length=10, choices=ApplicationStatus.choices,
                              default=ApplicationStatus.NEW)
    reject_reason = models.TextField("причина отказа", blank=True)
    created_at = models.DateTimeField("подана", auto_now_add=True)
    updated_at = models.DateTimeField("изменена", auto_now=True)

    class Meta:
        verbose_name = "заявка на практику"
        verbose_name_plural = "заявки на практику"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Заявка {self.student} - {self.target_title()}"

    @property
    def is_own(self):
        return self.kind == ApplicationKind.OWN

    def target_title(self):
        if self.place_id:
            return self.place.title
        return self.company_unit or "своё предприятие"

    def target_org(self):
        if self.place_id:
            return str(self.place.organization)
        return self.company_name


class Assignment(Synced):
    application = models.OneToOneField(Application, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="assignment", verbose_name="заявка")
    number = models.CharField("номер", max_length=20, blank=True)
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="assignments", verbose_name="студент")
    practice = models.ForeignKey(Practice, on_delete=models.PROTECT, related_name="assignments",
                                 verbose_name="практика")
    place = models.ForeignKey(Place, on_delete=models.PROTECT, related_name="assignments", verbose_name="место")
    contract = models.ForeignKey(Contract, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="assignments", verbose_name="договор")
    university_supervisor = models.ForeignKey(UniversitySupervisor, on_delete=models.SET_NULL, null=True, blank=True,
                                              related_name="assignments", verbose_name="руководитель от вуза")
    company_supervisor = models.ForeignKey(CompanySupervisor, on_delete=models.SET_NULL, null=True, blank=True,
                                           related_name="assignments", verbose_name="руководитель от предприятия")
    task = models.TextField("индивидуальное задание", blank=True)
    task_approved = models.BooleanField("задание утверждено", default=False)
    order_number = models.CharField("номер приказа", max_length=20, blank=True)
    order_date = models.DateField("дата приказа", null=True, blank=True)
    order_signed = models.BooleanField("приказ подписан", default=False)
    status = models.CharField("статус", max_length=15, choices=AssignmentStatus.choices,
                              default=AssignmentStatus.ASSIGNED)
    grade = models.PositiveSmallIntegerField("оценка", choices=GRADE_CHOICES, null=True, blank=True)
    defense_date = models.DateField("дата защиты", null=True, blank=True)

    class Meta:
        verbose_name = "направление на практику"
        verbose_name_plural = "направления на практику"
        ordering = ["student__full_name"]

    def __str__(self):
        return f"Направление {self.number or ''} {self.student}".strip()

    def latest_report(self):
        return self.reports.order_by("-version").first()


class DiaryEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="diary",
                                   verbose_name="направление")
    date = models.DateField("дата")
    text = models.TextField("выполненные работы")
    confirmed = models.BooleanField("подтверждено", default=False)
    confirmed_at = models.DateTimeField("когда подтверждено", null=True, blank=True)

    class Meta:
        verbose_name = "запись дневника"
        verbose_name_plural = "дневник практики"
        unique_together = ("assignment", "date")
        ordering = ["date"]

    def __str__(self):
        return f"{self.date:%d.%m.%Y} {self.text[:40]}"


class Review(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.OneToOneField(Assignment, on_delete=models.CASCADE, related_name="review",
                                      verbose_name="направление")
    supervisor = models.ForeignKey(CompanySupervisor, on_delete=models.CASCADE, related_name="reviews",
                                   verbose_name="руководитель")
    text = models.TextField("отзыв (характеристика)")
    recommended_grade = models.PositiveSmallIntegerField("рекомендуемая оценка", choices=GRADE_CHOICES)
    submitted_at = models.DateTimeField("отправлен")

    class Meta:
        verbose_name = "отзыв руководителя"
        verbose_name_plural = "отзывы руководителей"

    def __str__(self):
        return f"Отзыв о практике {self.assignment.student}"


def report_upload_to(instance, filename):
    from django.utils import timezone
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    return f"reports/{timezone.now():%Y}/{instance.id}.{ext}"


class ReportVersion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="reports",
                                   verbose_name="направление")
    version = models.PositiveSmallIntegerField("версия")
    file = models.FileField("файл", upload_to=report_upload_to)
    file_name = models.CharField("имя файла", max_length=200)
    uploaded_at = models.DateTimeField("загружен", auto_now_add=True)
    status = models.CharField("статус", max_length=10, choices=ReportStatus.choices, default=ReportStatus.REVIEW)
    comment = models.TextField("замечание", blank=True)
    reviewed_at = models.DateTimeField("проверен", null=True, blank=True)
    reviewer = models.ForeignKey(UniversitySupervisor, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="reviewed_reports", verbose_name="проверил")

    class Meta:
        verbose_name = "версия отчёта"
        verbose_name_plural = "версии отчётов"
        unique_together = ("assignment", "version")
        ordering = ["-version"]

    def __str__(self):
        return f"Отчёт v{self.version} - {self.assignment.student}"


class OutboxEvent(models.Model):
    id = models.BigAutoField(primary_key=True)
    type = models.CharField("тип", max_length=40)
    data = models.JSONField("данные", default=dict)
    created_at = models.DateTimeField("создано", auto_now_add=True)
    delivered = models.BooleanField("подтверждено 1С", default=False)

    class Meta:
        verbose_name = "событие для 1С"
        verbose_name_plural = "очередь событий для 1С"
        ordering = ["id"]

    def __str__(self):
        return f"#{self.id} {self.type}"
