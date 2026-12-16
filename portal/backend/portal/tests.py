import shutil
import tempfile
from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from api.sync import sync_dicts
from portal.management.commands.demo_data import U
from portal.models import (Application, Assignment, Contract, DiaryEntry, Group, OutboxEvent, Place, Practice,
                           ReportVersion, Review, Student)

MEDIA = tempfile.mkdtemp(prefix="praktika-test-media-")
CIFRA = "ООО «Цифровые решения»"
SIB = "ООО «Сибирский интегратор»"
PIM = "ЗабГУ, кафедра ПИМ"


@override_settings(MEDIA_ROOT=MEDIA, USE_X_ACCEL=False)
class PortalTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        call_command("demo_data", stdout=StringIO())

    def login(self, username, password=None):
        pwd = password or ("Practice2026!" if username in ("andreev", "belova", "voronov", "grigorieva", "danilov",
                                                           "egorova") else "Company2026!")
        self.assertTrue(self.client.login(username=username, password=pwd))

    def place(self, org):
        return Place.objects.get(ext_id=U("place:" + org))

    def last_event(self, type_):
        return OutboxEvent.objects.filter(type=type_).order_by("-id").first()

    def assign(self, login="andreev", org=CIFRA, status="in_progress", supervisor="kovalev", contract="ПП-0007"):
        code, body = sync_dicts("assignments", [{
            "id": U("asg:" + login), "number": "НП-0012", "student": U("st:" + login),
            "practice": U("practice:ПИ-23-2026"), "place": U("place:" + org),
            "contract": U("contract:" + contract) if contract else None, "university_supervisor": U("us:petrova"),
            "company_supervisor": U("cs:" + supervisor), "task": "Задание", "task_approved": True,
            "order_number": "1234-с", "order_date": "2026-06-15", "order_signed": True, "status": status}])
        self.assertEqual(code, 200, body)
        return Assignment.objects.get(ext_id=U("asg:" + login))


class LoginTests(PortalTestCase):
    def test_login_page_and_role_redirect(self):
        self.assertEqual(self.client.get("/login/").status_code, 200)
        r = self.client.post("/login/", {"username": "kovalev", "password": "Company2026!"}, follow=True)
        self.assertEqual(r.redirect_chain[-1][0], "/company/")
        self.client.logout()
        r = self.client.post("/login/", {"username": "andreev", "password": "Practice2026!"}, follow=True)
        self.assertContains(r, "Моя практика")
        self.assertContains(r, "Этапы практики")

    def test_anonymous_redirected_to_login(self):
        r = self.client.get("/places/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/login/"))

    def test_company_cannot_open_student_pages(self):
        self.login("kovalev")
        self.assertRedirects(self.client.get("/"), "/company/")


class ApplicationRuleTests(PortalTestCase):
    def test_apply_creates_application_and_event(self):
        self.login("andreev")
        p = self.place(CIFRA)
        r = self.client.post(f"/places/{p.ext_id}/", {"comment": "Хочу заниматься 1С"})
        self.assertRedirects(r, "/applications/")
        app = Application.objects.get(student__user__username="andreev")
        self.assertEqual((app.status, app.comment), ("new", "Хочу заниматься 1С"))
        ev = self.last_event("application.created")
        self.assertEqual(ev.data["id"], str(app.id))
        self.assertEqual(ev.data["student"], U("st:andreev"))
        self.assertEqual(ev.data["place"], str(p.ext_id))
        self.assertEqual(ev.data["practice"], U("practice:ПИ-23-2026"))
        self.assertEqual(set(ev.data), {"id", "kind", "student", "practice", "place", "comment", "created_at"})
        self.assertEqual(ev.data["kind"], "catalog")

    def test_duplicate_application_refused(self):
        self.login("andreev")
        self.client.post(f"/places/{self.place(CIFRA).ext_id}/", {"comment": ""})
        r = self.client.get(f"/places/{self.place(SIB).ext_id}/")
        self.assertContains(r, "уже есть заявка")
        self.client.post(f"/places/{self.place(SIB).ext_id}/", {"comment": ""})
        self.assertEqual(Application.objects.filter(student__user__username="andreev").count(), 1)

    def test_no_free_slots_refused(self):
        p = self.place(PIM)
        Place.objects.filter(pk=p.pk).update(free_slots=0)
        self.login("grigorieva")
        r = self.client.get(f"/places/{p.ext_id}/")
        self.assertContains(r, "Свободных мест нет")
        self.assertContains(r, "disabled")
        self.client.post(f"/places/{p.ext_id}/", {"comment": ""})
        self.assertFalse(Application.objects.exists())

    def test_enrollment_closed_refused(self):
        Practice.objects.update(enrollment_open=False)
        self.login("andreev")
        r = self.client.post(f"/places/{self.place(CIFRA).ext_id}/", {"comment": ""}, follow=True)
        self.assertContains(r, "Запись на эту практику закрыта")
        self.assertFalse(Application.objects.exists())

    def test_other_group_refused(self):
        code, _ = sync_dicts("groups", [{"id": U("group:ПИ-24"), "name": "ПИ-24", "course": 2}])
        Student.objects.filter(user__username="andreev").update(group=Group.objects.get(name="ПИ-24"))
        self.login("andreev")
        self.client.post(f"/places/{self.place(CIFRA).ext_id}/", {"comment": ""})
        self.assertFalse(Application.objects.exists())

    def test_rejected_then_new_allowed(self):
        self.login("danilov")
        self.client.post(f"/places/{self.place(SIB).ext_id}/", {"comment": ""})
        app = Application.objects.get()
        sync_dicts("applications", [{"id": str(app.id), "status": "rejected", "reject_reason": "Места закончились"}])
        r = self.client.get("/applications/")
        self.assertContains(r, "Места закончились")
        self.assertContains(r, "Отклонена")
        self.client.post(f"/places/{self.place(CIFRA).ext_id}/", {"comment": ""})
        self.assertEqual(Application.objects.filter(status="new").count(), 1)

    def test_withdraw_only_new(self):
        self.login("andreev")
        self.client.post(f"/places/{self.place(CIFRA).ext_id}/", {"comment": ""})
        app = Application.objects.get()
        self.client.post(f"/applications/{app.id}/withdraw/")
        app.refresh_from_db()
        self.assertEqual(app.status, "withdrawn")
        self.assertEqual(self.last_event("application.withdrawn").data, {"id": str(app.id)})
        Application.objects.filter(pk=app.pk).update(status="approved")
        self.client.post(f"/applications/{app.id}/withdraw/")
        app.refresh_from_db()
        self.assertEqual(app.status, "approved")
        self.assertEqual(OutboxEvent.objects.filter(type="application.withdrawn").count(), 1)

    def test_places_filters(self):
        self.login("andreev")
        Place.objects.filter(pk=self.place(PIM).pk).update(free_slots=0)
        r = self.client.get("/places/?free=1")
        self.assertNotContains(r, "Разработка учебных программных средств")
        self.assertContains(r, "Разработка и сопровождение 1С")
        r = self.client.get(f"/places/?org={U('org:' + SIB)}")
        self.assertContains(r, "Веб-разработка на Python")
        self.assertNotContains(r, "Разработка и сопровождение 1С")


OWN = {"company_name": "ООО «Забайкальские ИТ-системы»", "company_inn": "7536123456",
       "company_address": "г. Чита, ул. Профсоюзная, 23", "company_unit": "Отдел внедрения 1С",
       "supervisor_name": "Николаев Павел Андреевич", "supervisor_position": "Ведущий программист 1С",
       "supervisor_phone": "+7 914 000-11-22", "supervisor_email": "nikolaev@zabit.ru",
       "comment": "Договорился о практике сам, предприятие готово принять"}


class OwnPlaceTests(PortalTestCase):
    def propose(self, **changes):
        data = dict(OWN, **changes)
        return self.client.post("/places/own/", {k: v for k, v in data.items() if v is not None})

    def test_buttons_and_form_page(self):
        self.login("andreev")
        self.assertContains(self.client.get("/places/"), "Предложить своё место")
        self.assertContains(self.client.get("/applications/"), "Предложить своё место")
        self.assertContains(self.client.get("/"), "Предложить своё место")
        r = self.client.get("/places/own/")
        self.assertEqual(r.status_code, 200)
        for name in ("company_name", "company_inn", "company_address", "supervisor_name", "consent_letter"):
            self.assertContains(r, f'name="{name}"')

    def test_propose_creates_application_and_event(self):
        self.login("andreev")
        letter = SimpleUploadedFile("Письмо-согласие.pdf", b"%PDF-1.4 letter")
        r = self.propose(consent_letter=letter)
        self.assertRedirects(r, "/applications/")
        app = Application.objects.get(student__user__username="andreev")
        self.assertEqual((app.kind, app.status, app.place_id), ("own", "new", None))
        self.assertEqual((app.company_inn, app.supervisor_name), ("7536123456", "Николаев Павел Андреевич"))
        self.assertEqual(app.practice.ext_id.hex, Practice.objects.get().ext_id.hex)
        ev = self.last_event("application.created")
        self.assertEqual((ev.data["id"], ev.data["kind"], ev.data["place"]), (str(app.id), "own", None))
        c = ev.data["company"]
        self.assertEqual((c["name"], c["inn"], c["address"], c["unit"]),
                         (OWN["company_name"], "7536123456", OWN["company_address"], OWN["company_unit"]))
        self.assertEqual((c["supervisor_position"], c["supervisor_email"]), (OWN["supervisor_position"], OWN["supervisor_email"]))
        self.assertEqual((c["letter_file_id"], c["letter_file_name"]), (str(app.id), "Письмо-согласие.pdf"))
        page = self.client.get("/applications/")
        self.assertContains(page, "ООО «Забайкальские ИТ-системы»")
        self.assertContains(page, "своё предприятие")
        self.assertContains(self.client.get("/"), "кафедра проверяет его")

    def test_without_letter_event_has_no_file(self):
        self.login("belova")
        self.propose(company_unit="")
        ev = self.last_event("application.created")
        self.assertIsNone(ev.data["company"]["letter_file_id"])

    def test_inn_validation(self):
        self.login("andreev")
        for bad in ("12345", "75361234ab", "75361234567", "7536 12345"):
            r = self.propose(company_inn=bad)
            self.assertEqual(r.status_code, 200, bad)
            self.assertContains(r, "ИНН должен состоять из 10 цифр")
        self.assertFalse(Application.objects.exists())
        self.assertRedirects(self.propose(company_inn="753612345678"), "/applications/")
        self.assertEqual(Application.objects.get().company_inn, "753612345678")

    def test_required_fields_and_contact(self):
        self.login("andreev")
        r = self.propose(company_name="", company_address="", supervisor_name="", supervisor_position="")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(set(r.context["form"].errors),
                         {"company_name", "company_address", "supervisor_name", "supervisor_position"})
        r = self.propose(supervisor_phone="", supervisor_email="")
        self.assertContains(r, "Укажите телефон или e-mail руководителя")
        r = self.propose(consent_letter=SimpleUploadedFile("letter.exe", b"MZ"))
        self.assertContains(r, "Допустимые форматы")
        self.assertFalse(Application.objects.exists())
        self.assertFalse(OutboxEvent.objects.filter(type="application.created").exists())

    def test_phone_check_and_contact_error_near_fields(self):
        self.login("andreev")
        r = self.propose(supervisor_phone="", supervisor_email="")
        self.assertIn("Укажите телефон или e-mail руководителя", r.context["form"].errors["supervisor_phone"][0])
        self.assertFalse(r.context["form"].non_field_errors())
        for bad in ("abc", "12-34", "+7 (914) abc"):
            r = self.propose(supervisor_phone=bad, supervisor_email="")
            self.assertIn("supervisor_phone", r.context["form"].errors, bad)
        self.assertFalse(Application.objects.exists())
        self.assertRedirects(self.propose(supervisor_phone="+7 (914) 123-45-67", supervisor_email=""), "/applications/")

    def test_pending_application_shown_with_inn(self):
        self.login("andreev")
        self.propose()
        page = self.client.get("/applications/")
        self.assertContains(page, "ИНН " + OWN["company_inn"])
        r = self.client.get("/")
        self.assertContains(r, "Заявка на рассмотрении")
        self.assertNotContains(r, "Выбор места")

    def test_second_active_application_refused(self):
        self.login("andreev")
        self.client.post(f"/places/{self.place(CIFRA).ext_id}/", {"comment": ""})
        r = self.client.get("/places/own/")
        self.assertContains(r, "уже есть заявка")
        r = self.client.get("/places/")
        self.assertContains(r, '<span class="btn disabled">Предложить своё место</span>', html=True)
        self.assertNotContains(r, 'href="/places/own/"')
        self.propose()
        self.assertEqual(Application.objects.filter(student__user__username="andreev").count(), 1)
        self.client.logout()
        self.login("belova")
        self.propose()
        self.assertContains(self.client.get(f"/places/{self.place(SIB).ext_id}/"), "уже есть заявка")
        self.client.post(f"/places/{self.place(SIB).ext_id}/", {"comment": ""})
        self.assertEqual(Application.objects.filter(student__user__username="belova").count(), 1)

    def test_enrollment_closed_refused(self):
        Practice.objects.update(enrollment_open=False)
        self.login("andreev")
        self.assertContains(self.client.get("/places/own/"), "Запись на практику для вашей группы закрыта")
        self.propose()
        self.assertFalse(Application.objects.exists())

    def test_rejected_then_own_allowed(self):
        self.login("danilov")
        self.client.post(f"/places/{self.place(SIB).ext_id}/", {"comment": ""})
        app = Application.objects.get()
        sync_dicts("applications", [{"id": str(app.id), "status": "rejected", "reject_reason": "Мест нет"}])
        self.assertRedirects(self.propose(), "/applications/")
        self.assertEqual(Application.objects.filter(status="new", kind="own").count(), 1)

    def test_decision_from_1c_links_created_place(self):
        self.login("andreev")
        self.propose()
        app = Application.objects.get()
        org, sup, place = U("org:own"), U("cs:own"), U("place:own")
        steps = [
            ("organizations", [{"id": org, "name": OWN["company_name"], "inn": "7536123456",
                                "address": OWN["company_address"]}]),
            ("company-supervisors", [{"id": sup, "organization": org, "full_name": OWN["supervisor_name"],
                                      "position": OWN["supervisor_position"], "login": "org7536123456",
                                      "password": "Zabit2026!"}]),
            ("places", [{"id": place, "organization": org, "practice": U("practice:ПИ-23-2026"),
                         "title": OWN["company_unit"], "slots": 1, "free_slots": 0, "supervisor": sup,
                         "published": False, "student": U("st:andreev")}]),
            ("applications", [{"id": str(app.id), "status": "approved", "place": place}]),
            ("assignments", [{"id": U("asg:andreev"), "application": str(app.id), "number": "НП-0005",
                              "student": U("st:andreev"), "practice": U("practice:ПИ-23-2026"), "place": place,
                              "company_supervisor": sup, "status": "assigned"}]),
        ]
        for kind, items in steps:
            code, body = sync_dicts(kind, items)
            self.assertEqual(code, 200, (kind, body))
        app.refresh_from_db()
        p = Place.objects.get(ext_id=place)
        self.assertEqual((app.status, app.place_id), ("approved", p.pk))
        self.assertEqual((p.published, p.slots, p.reserved_for.user.username), (False, 1, "andreev"))
        self.assertEqual(Assignment.objects.get(ext_id=U("asg:andreev")).application_id, app.id)
        self.client.logout()
        self.login("belova")
        self.assertNotContains(self.client.get("/places/"), "Отдел внедрения 1С")
        self.client.logout()
        self.login("andreev")
        page = self.client.get("/applications/")
        self.assertContains(page, "Отдел внедрения 1С")
        self.assertContains(page, "Одобрена")
        self.assertContains(self.client.get("/"), "Одобрена: ООО «Забайкальские ИТ-системы»")
        self.assertTrue(self.client.login(username="org7536123456", password="Zabit2026!"))

    def test_decision_with_unknown_place_rolled_back(self):
        self.login("andreev")
        self.propose()
        app = Application.objects.get()
        code, body = sync_dicts("applications", [{"id": str(app.id), "status": "approved", "place": U("place:none")}])
        self.assertEqual(code, 400)
        self.assertIn("place", body["message"])
        app.refresh_from_db()
        self.assertEqual((app.status, app.place_id), ("new", None))


class DiaryTests(PortalTestCase):
    def test_entry_in_range_and_event_snapshot(self):
        a = self.assign()
        self.login("andreev")
        self.client.post("/diary/", {"date": "2026-06-21", "text": "До практики"})
        self.assertFalse(DiaryEntry.objects.exists())
        self.client.post("/diary/", {"date": "2026-06-22", "text": "Инструктаж"})
        self.client.post("/diary/", {"date": "2026-06-23", "text": "Знакомство с конфигурацией"})
        self.assertEqual(a.diary.count(), 2)
        ev = self.last_event("diary.updated")
        self.assertEqual(ev.data["assignment"], str(a.ext_id))
        self.assertEqual([e["date"] for e in ev.data["entries"]], ["2026-06-22", "2026-06-23"])
        self.assertEqual(set(ev.data["entries"][0]), {"id", "date", "text", "confirmed", "confirmed_at"})

    def test_confirmed_entry_not_editable(self):
        a = self.assign()
        e = DiaryEntry.objects.create(assignment=a, date="2026-06-22", text="Инструктаж", confirmed=True)
        self.login("andreev")
        self.client.post("/diary/", {"entry": str(e.pk), "date": "2026-06-22", "text": "Изменено"})
        self.client.post("/diary/", {"date": "2026-06-22", "text": "Изменено"})
        self.client.post("/diary/", {"action": "delete", "entry": str(e.pk)})
        e.refresh_from_db()
        self.assertEqual(e.text, "Инструктаж")

    def test_same_day_replaces_text(self):
        a = self.assign()
        self.login("andreev")
        self.client.post("/diary/", {"date": "2026-06-22", "text": "Первый вариант"})
        self.client.post("/diary/", {"date": "2026-06-22", "text": "Второй вариант"})
        self.assertEqual(list(a.diary.values_list("text", flat=True)), ["Второй вариант"])


class CompanyTests(PortalTestCase):
    def test_supervisor_sees_only_own(self):
        a = self.assign()
        self.login("lebedeva")
        self.assertNotContains(self.client.get("/company/"), "Андреев")
        self.assertEqual(self.client.get(f"/company/assignment/{a.ext_id}/diary/").status_code, 404)
        self.client.logout()
        self.login("kovalev")
        self.assertContains(self.client.get("/company/"), "Андреев Илья Сергеевич")

    def test_confirm_marked_entries(self):
        a = self.assign()
        e1 = DiaryEntry.objects.create(assignment=a, date="2026-06-22", text="Инструктаж")
        e2 = DiaryEntry.objects.create(assignment=a, date="2026-06-23", text="Работа")
        self.login("kovalev")
        self.client.post(f"/company/assignment/{a.ext_id}/diary/", {"confirm": [str(e1.pk)]})
        e1.refresh_from_db()
        e2.refresh_from_db()
        self.assertTrue(e1.confirmed and e1.confirmed_at)
        self.assertFalse(e2.confirmed)
        ev = self.last_event("diary.updated")
        self.assertEqual([x["confirmed"] for x in ev.data["entries"]], [True, False])
        self.assertRegex(ev.data["entries"][0]["confirmed_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")

    def test_review_submit_and_update(self):
        a = self.assign()
        self.login("kovalev")
        self.client.post(f"/company/assignment/{a.ext_id}/review/", {"text": "Отлично работал", "recommended_grade": "5"})
        rv = Review.objects.get(assignment=a)
        ev = self.last_event("review.submitted")
        self.assertEqual(ev.data["recommended_grade"], 5)
        self.assertEqual((ev.data["assignment"], ev.data["supervisor"], ev.data["id"]),
                         (str(a.ext_id), U("cs:kovalev"), str(rv.id)))
        self.client.post(f"/company/assignment/{a.ext_id}/review/", {"text": "Уточнённый отзыв", "recommended_grade": "4"})
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(Review.objects.get().recommended_grade, 4)
        self.assertEqual(OutboxEvent.objects.filter(type="review.submitted").count(), 2)

    def test_scan_only_when_signing(self):
        sync_dicts("contracts", [{"id": U("contract:new-sib"), "number": "ПП-0008", "date": "2026-06-01",
                                  "organization": U("org:" + SIB), "start_date": "2026-01-01",
                                  "end_date": "2026-12-31", "status": "signing"}])
        c = Contract.objects.get(ext_id=U("contract:new-sib"))
        self.login("lebedeva")
        self.assertContains(self.client.get("/company/contracts/"), "ПП-0008")
        self.client.post("/company/contracts/", {"contract": c.pk, "scan": SimpleUploadedFile("Договор ПП-0008.pdf", b"%PDF scan")})
        c.refresh_from_db()
        self.assertTrue(c.scan)
        self.assertEqual(c.scan_name, "Договор ПП-0008.pdf")
        ev = self.last_event("contract.signed")
        self.assertEqual(ev.data["contract"], str(c.ext_id))
        self.assertEqual(ev.data["file_id"], str(c.ext_id))
        self.assertEqual(ev.data["file_name"], "Договор ПП-0008.pdf")
        self.client.logout()
        self.login("kovalev")
        active = Contract.objects.get(ext_id=U("contract:ПП-0007"))
        self.client.post("/company/contracts/", {"contract": active.pk, "scan": SimpleUploadedFile("a.pdf", b"x")})
        active.refresh_from_db()
        self.assertFalse(active.scan)
        r = self.client.post("/company/contracts/", {"contract": c.pk, "scan": SimpleUploadedFile("a.pdf", b"x")})
        self.assertEqual(r.status_code, 404)

    def test_scan_wrong_format(self):
        sync_dicts("contracts", [{"id": U("contract:new-sib"), "number": "ПП-0008", "organization": U("org:" + SIB),
                                  "status": "signing"}])
        c = Contract.objects.get(ext_id=U("contract:new-sib"))
        self.login("lebedeva")
        self.client.post("/company/contracts/", {"contract": c.pk, "scan": SimpleUploadedFile("a.exe", b"x")})
        c.refresh_from_db()
        self.assertFalse(c.scan)
        self.assertFalse(OutboxEvent.objects.filter(type="contract.signed").exists())


class ReportTests(PortalTestCase):
    def upload(self, name="Отчёт_Андреев.pdf", content=b"%PDF-1.4 report"):
        return self.client.post("/report/", {"file": SimpleUploadedFile(name, content)})

    def test_versions_and_status(self):
        a = self.assign(status="in_progress")
        self.login("andreev")
        self.upload()
        a.refresh_from_db()
        self.assertEqual(a.status, "report_review")
        rv = ReportVersion.objects.get(assignment=a)
        self.assertEqual((rv.version, rv.file_name, rv.status), (1, "Отчёт_Андреев.pdf", "review"))
        ev = self.last_event("report.uploaded")
        self.assertEqual((ev.data["id"], ev.data["file_id"], ev.data["version"], ev.data["size"]),
                         (str(rv.id), str(rv.id), 1, len(b"%PDF-1.4 report")))
        self.assertEqual(ev.data["assignment"], str(a.ext_id))
        self.upload()
        self.assertEqual(a.reports.count(), 1)
        sync_dicts("reports", [{"id": str(rv.id), "status": "rework", "comment": "Добавить СКД"}])
        self.assign(status="rework")
        r = self.client.get("/report/")
        self.assertContains(r, "Добавить СКД")
        self.upload(name="Отчёт_v2.docx")
        self.assertEqual(sorted(a.reports.values_list("version", flat=True)), [1, 2])
        a.refresh_from_db()
        self.assertEqual(a.status, "report_review")
        f = self.client.get(f"/report/file/{rv.id}/")
        self.assertEqual(f.status_code, 200)

    def test_wrong_format_refused(self):
        self.assign(status="in_progress")
        self.login("andreev")
        self.upload(name="report.txt", content=b"text")
        self.assertFalse(ReportVersion.objects.exists())

    def test_not_allowed_before_order_when_versions_exist(self):
        a = self.assign(status="admitted")
        self.login("andreev")
        self.upload()
        self.assertFalse(ReportVersion.objects.exists())
        self.assertContains(self.client.get("/report/"), "Отчёт принят")

    def test_foreign_report_file_404(self):
        a = self.assign()
        rv = ReportVersion(assignment=a, version=1, file_name="o.pdf")
        rv.file.save("o.pdf", SimpleUploadedFile("o.pdf", b"x"), save=True)
        self.login("belova")
        self.assertEqual(self.client.get(f"/report/file/{rv.id}/").status_code, 404)


class BadIdentifierTests(PortalTestCase):
    def test_student_diary(self):
        a = self.assign()
        self.login("andreev")
        self.assertEqual(self.client.get("/diary/?edit=abc").status_code, 200)
        self.assertEqual(self.client.get("/diary/?edit=999").status_code, 200)
        self.assertEqual(self.client.post("/diary/", {"action": "delete", "entry": "abc"}).status_code, 404)
        self.assertEqual(self.client.post("/diary/", {"entry": "abc", "date": "2026-06-22", "text": "x"}).status_code, 404)
        self.assertFalse(a.diary.exists())

    def test_company_forms(self):
        a = self.assign()
        self.login("kovalev")
        r = self.client.post(f"/company/assignment/{a.ext_id}/diary/", {"confirm": ["abc", "1"]})
        self.assertEqual(r.status_code, 302)
        for bad in ("abc", "00000000-0000-0000-0000-000000000000", ""):
            r = self.client.post("/company/contracts/", {"contract": bad, "scan": SimpleUploadedFile("a.pdf", b"x")})
            self.assertEqual(r.status_code, 404, bad)


class PagesSmokeTests(PortalTestCase):
    def test_student_pages(self):
        a = self.assign()
        DiaryEntry.objects.create(assignment=a, date="2026-06-22", text="Инструктаж")
        self.login("andreev")
        for url in ("/", "/places/", f"/places/{self.place(CIFRA).ext_id}/", "/applications/", "/assignment/",
                    "/assignment/print/", "/diary/", "/report/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        r = self.client.get("/")
        self.assertContains(r, "1234-с")
        self.assertContains(r, "Срок сдачи отчёта")

    def test_student_without_assignment(self):
        self.login("egorova")
        for url in ("/", "/assignment/", "/diary/", "/report/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(self.client.get("/assignment/print/").status_code, 404)
        self.assertNotContains(self.client.get("/"), "Срок сдачи отчёта")

    def test_company_pages(self):
        a = self.assign()
        self.login("kovalev")
        for url in ("/company/", "/company/contracts/", f"/company/assignment/{a.ext_id}/diary/",
                    f"/company/assignment/{a.ext_id}/review/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
