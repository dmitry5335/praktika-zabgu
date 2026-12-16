import json
import re
import shutil
import tempfile
from io import StringIO

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from portal import events
from portal.management.commands.demo_data import U
from portal.models import (Application, Assignment, Contract, Group, OutboxEvent, Place, ReportVersion, Student,
                           User)

TOKEN = "test-exchange-token"
AUTH = {"HTTP_AUTHORIZATION": f"Bearer {TOKEN}"}
MEDIA = tempfile.mkdtemp(prefix="praktika-test-media-")


@override_settings(EXCHANGE_TOKEN=TOKEN, MEDIA_ROOT=MEDIA, USE_X_ACCEL=False)
class ApiTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        call_command("demo_data", stdout=StringIO())

    def post(self, path, body, **extra):
        headers = dict(AUTH)
        headers.update(extra)
        return self.client.post(f"/api/v1/{path}", data=json.dumps(body), content_type="application/json", **headers)

    def get(self, path, **extra):
        headers = dict(AUTH)
        headers.update(extra)
        return self.client.get(f"/api/v1/{path}", **headers)

    def make_assignment(self, status="in_order", login="andreev", place_key="ООО «Цифровые решения»"):
        app = Application.objects.create(student=Student.objects.get(user__username=login),
                                         practice=Place.objects.get(ext_id=U("place:" + place_key)).practice,
                                         place=Place.objects.get(ext_id=U("place:" + place_key)))
        r = self.post("sync/assignments/", {"items": [{
            "id": U("asg:" + login), "application": str(app.id), "number": "НП-0001",
            "student": U("st:" + login), "practice": U("practice:ПИ-23-2026"), "place": U("place:" + place_key),
            "contract": U("contract:ПП-0007"), "university_supervisor": U("us:petrova"),
            "company_supervisor": U("cs:kovalev"), "task": "Разработать отчёт", "task_approved": True,
            "order_number": "1234-с", "order_date": "2026-06-15", "order_signed": True, "status": status,
            "grade": None, "defense_date": None}]})
        self.assertEqual(r.status_code, 200, r.content)
        return Assignment.objects.get(ext_id=U("asg:" + login))


class AuthTests(ApiTestCase):
    def test_ping_without_token_401(self):
        r = self.client.get("/api/v1/ping/")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json(), {"detail": "Unauthorized"})

    def test_ping_wrong_token_401(self):
        r = self.client.get("/api/v1/ping/", HTTP_AUTHORIZATION="Bearer wrong")
        self.assertEqual(r.status_code, 401)

    def test_ping_ok(self):
        r = self.get("ping/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")
        self.assertRegex(r.json()["server_time"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")

    def test_sync_requires_token(self):
        r = self.client.post("/api/v1/sync/groups/", data='{"items": []}', content_type="application/json")
        self.assertEqual(r.status_code, 401)

    def test_docs_and_schema_open(self):
        self.assertEqual(self.client.get("/api/v1/docs").status_code, 200)
        schema = self.client.get("/api/v1/openapi.json").json()
        for path in ("/api/v1/ping/", "/api/v1/sync/groups/", "/api/v1/sync/reports/", "/api/v1/events/",
                     "/api/v1/events/ack/", "/api/v1/files/{file_id}/"):
            self.assertIn(path, schema["paths"])


class SyncTests(ApiTestCase):
    def test_group_create_then_update_idempotent(self):
        gid = "1b0e6a52-7c1d-11f1-9a3b-00155d012301"
        body = {"items": [{"id": gid, "name": "ПИ-24", "direction": "09.03.03", "profile": "", "course": 2}]}
        r1 = self.post("sync/groups/", body)
        self.assertEqual(r1.json(), {"status": "ok", "created": 1, "updated": 0})
        body["items"][0]["name"] = "ПИ-24б"
        r2 = self.post("sync/groups/", body)
        self.assertEqual(r2.json(), {"status": "ok", "created": 0, "updated": 1})
        self.assertEqual(Group.objects.filter(ext_id=gid).count(), 1)
        self.assertEqual(Group.objects.get(ext_id=gid).name, "ПИ-24б")

    def test_every_sync_endpoint_accepts_repeat(self):
        rv_app = Application.objects.create(student=Student.objects.get(user__username="belova"),
                                            practice=Place.objects.first().practice, place=Place.objects.first())
        payloads = {
            "organizations": {"id": U("org:ООО «Цифровые решения»"), "name": "ООО «Цифровые решения»"},
            "university-supervisors": {"id": U("us:petrova"), "full_name": "Петрова Наталья Викторовна"},
            "company-supervisors": {"id": U("cs:kovalev"), "organization": U("org:ООО «Цифровые решения»"),
                                    "full_name": "Ковалёв Сергей Петрович", "login": "kovalev"},
            "students": {"id": U("st:andreev"), "full_name": "Андреев Илья Сергеевич", "group": U("group:ПИ-23"),
                         "login": "andreev"},
            "practices": {"id": U("practice:ПИ-23-2026"), "name": "Практика", "kind": "production",
                          "start_date": "2026-06-22", "end_date": "2026-07-19", "groups": [U("group:ПИ-23")]},
            "places": {"id": U("place:ООО «Цифровые решения»"), "organization": U("org:ООО «Цифровые решения»"),
                       "practice": U("practice:ПИ-23-2026"), "title": "1С", "slots": 3, "free_slots": 2},
            "contracts": {"id": U("contract:ПП-0007"), "number": "ПП-0007", "organization": U("org:ООО «Цифровые решения»"),
                          "status": "active"},
            "applications": {"id": str(rv_app.id), "status": "rejected", "reject_reason": "Нет мест"},
        }
        for kind, item in payloads.items():
            r = self.post(f"sync/{kind}/", {"items": [item]})
            self.assertEqual(r.status_code, 200, (kind, r.content))
            self.assertEqual(r.json()["created"], 0, kind)
            self.assertEqual(r.json()["updated"], 1, kind)
        rv_app.refresh_from_db()
        self.assertEqual((rv_app.status, rv_app.reject_reason), ("rejected", "Нет мест"))
        self.assertEqual(Place.objects.get(ext_id=U("place:ООО «Цифровые решения»")).free_slots, 2)

    def test_bad_reference_400_and_rollback(self):
        new_id = "e4b2aaaa-0000-4000-8000-000000000001"
        r = self.post("sync/places/", {"items": [
            {"id": new_id, "organization": U("org:ООО «Цифровые решения»"), "practice": U("practice:ПИ-23-2026"),
             "title": "Новое место", "slots": 1, "free_slots": 1},
            {"id": "e4b2aaaa-0000-4000-8000-000000000002", "organization": "6f1c0000-0000-4000-8000-000000000000",
             "practice": U("practice:ПИ-23-2026"), "title": "Битая ссылка", "slots": 1, "free_slots": 1}]})
        self.assertEqual(r.status_code, 400)
        body = r.json()
        self.assertEqual(body["status"], "error")
        self.assertEqual(body["index"], 1)
        self.assertEqual(body["message"], "organization 6f1c0000-0000-4000-8000-000000000000 not found")
        self.assertFalse(Place.objects.filter(ext_id=new_id).exists(), "пакет должен откатиться целиком")

    def test_invalid_enum_422(self):
        r = self.post("sync/contracts/", {"items": [{"id": U("contract:ПП-0007"), "status": "signed_somehow",
                                                     "organization": U("org:ООО «Цифровые решения»")}]})
        self.assertEqual(r.status_code, 422)
        self.assertIn("status", json.dumps(r.json(), ensure_ascii=False))

    def test_unknown_application_400(self):
        r = self.post("sync/applications/", {"items": [{"id": "3f9a8c4e-1d2b-4c55-9e7a-0b1c2d3e4f50",
                                                        "status": "approved"}]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("application", r.json()["message"])

    def test_student_account_password_and_login(self):
        self.assertTrue(self.client.login(username="andreev", password="Practice2026!"))
        self.client.logout()
        r = self.post("sync/students/", {"items": [{"id": U("st:andreev"), "full_name": "Андреев Илья Сергеевич",
                                                    "group": U("group:ПИ-23"), "login": "andreev_i"}]})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="andreev").exists())
        self.assertTrue(self.client.login(username="andreev_i", password="Practice2026!"))
        u = User.objects.get(username="andreev_i")
        self.assertEqual((u.role, u.full_name), ("student", "Андреев Илья Сергеевич"))

    def test_new_student_without_password_unusable(self):
        sid = "5a7d1f20-7c1d-11f1-9a3b-00155d012399"
        r = self.post("sync/students/", {"items": [{"id": sid, "full_name": "Новиков Н. Н.", "group": U("group:ПИ-23"),
                                                    "login": "novikov"}]})
        self.assertEqual(r.json()["created"], 1)
        self.assertFalse(User.objects.get(username="novikov").has_usable_password())

    def test_duplicate_login_400(self):
        r = self.post("sync/students/", {"items": [{"id": "5a7d1f20-7c1d-11f1-9a3b-00155d012398", "full_name": "X",
                                                    "group": U("group:ПИ-23"), "login": "kovalev"}]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("login kovalev already used", r.json()["message"])

    def test_deleted_place_with_applications_is_hidden(self):
        place = Place.objects.get(ext_id=U("place:ООО «Цифровые решения»"))
        Application.objects.create(student=Student.objects.get(user__username="andreev"), practice=place.practice,
                                   place=place)
        r = self.post("sync/places/", {"items": [{"id": str(place.ext_id), "deleted": True}]})
        self.assertEqual(r.status_code, 200)
        place.refresh_from_db()
        self.assertFalse(place.published)

    def test_deleted_free_object_is_removed(self):
        gid = "1b0e6a52-7c1d-11f1-9a3b-00155d012302"
        self.post("sync/groups/", {"items": [{"id": gid, "name": "ПИ-99"}]})
        self.post("sync/groups/", {"items": [{"id": gid, "deleted": True}]})
        self.assertFalse(Group.objects.filter(ext_id=gid).exists())

    def test_assignment_and_report_review(self):
        a = self.make_assignment()
        self.assertEqual((a.order_number, a.status, a.company_supervisor.full_name),
                         ("1234-с", "in_order", "Ковалёв Сергей Петрович"))
        self.assertEqual(a.application.student.user.username, "andreev")
        rv = ReportVersion(assignment=a, version=1, file_name="Отчёт.pdf")
        rv.file.save("o.pdf", ContentFile(b"%PDF-1.4 test"), save=True)
        r = self.post("sync/reports/", {"items": [{"id": str(rv.id), "status": "rework", "comment": "Добавить СКД",
                                                   "reviewed_at": "2026-09-03T14:20:00", "reviewer": U("us:petrova")}]})
        self.assertEqual(r.status_code, 200, r.content)
        rv.refresh_from_db()
        self.assertEqual((rv.status, rv.comment, rv.reviewer.full_name), ("rework", "Добавить СКД",
                                                                          "Петрова Наталья Викторовна"))
        local = timezone.localtime(rv.reviewed_at)
        self.assertEqual((local.hour, local.minute), (14, 20))
        r = self.post("sync/assignments/", {"items": [{
            "id": str(a.ext_id), "student": U("st:andreev"), "practice": U("practice:ПИ-23-2026"),
            "place": U("place:ООО «Цифровые решения»"), "status": "completed", "grade": 5,
            "defense_date": "2026-09-25"}]})
        self.assertEqual(r.json()["updated"], 1)
        a.refresh_from_db()
        self.assertEqual((a.grade, a.status, str(a.defense_date)), (5, "completed", "2026-09-25"))

    def test_grade_out_of_range_422(self):
        r = self.post("sync/assignments/", {"items": [{"id": U("asg:x"), "student": U("st:andreev"),
                                                       "practice": U("practice:ПИ-23-2026"),
                                                       "place": U("place:ООО «Цифровые решения»"), "grade": 7}]})
        self.assertEqual(r.status_code, 422)


class EventsTests(ApiTestCase):
    def test_after_limit_and_ack(self):
        e1 = events.emit("application.created", {"id": "a"})
        e2 = events.emit("application.withdrawn", {"id": "a"})
        e3 = events.emit("diary.updated", {"assignment": "b", "entries": []})
        r = self.get(f"events/?after={e1.id - 1}&limit=2").json()
        self.assertEqual([e["id"] for e in r["events"]], [e1.id, e2.id])
        self.assertEqual(r["last_id"], e2.id)
        self.assertRegex(r["events"][0]["created_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")
        r = self.get(f"events/?after={e2.id}").json()
        self.assertEqual([e["type"] for e in r["events"]], ["diary.updated"])
        r = self.get(f"events/?after={e3.id}").json()
        self.assertEqual((r["events"], r["last_id"]), ([], e3.id))
        ack = self.post("events/ack/", {"last_id": e2.id})
        self.assertEqual(ack.json(), {"status": "ok"})
        self.assertEqual(list(OutboxEvent.objects.filter(delivered=True).values_list("id", flat=True)), [e1.id, e2.id])

    def test_events_require_token(self):
        self.assertEqual(self.client.get("/api/v1/events/").status_code, 401)


class FilesTests(ApiTestCase):
    def test_report_file_download(self):
        a = self.make_assignment()
        rv = ReportVersion(assignment=a, version=1, file_name="Отчёт_Андреев.pdf")
        rv.file.save("x.pdf", ContentFile(b"%PDF-1.4 report"), save=True)
        r = self.get(f"files/{rv.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 report")
        self.assertIn("attachment;", r["Content-Disposition"])
        self.assertIn("filename*=UTF-8''%D0%9E%D1%82%D1%87%D1%91%D1%82_", r["Content-Disposition"])

    def test_contract_scan_download(self):
        c = Contract.objects.get(ext_id=U("contract:ПП-0007"))
        c.scan.save("scan.pdf", ContentFile(b"scan"), save=False)
        c.scan_name = "Договор ПП-0007.pdf"
        c.save()
        r = self.get(f"files/{c.ext_id}/")
        self.assertEqual(b"".join(r.streaming_content), b"scan")

    def test_consent_letter_download(self):
        app = Application.objects.create(student=Student.objects.get(user__username="andreev"),
                                         practice=Place.objects.get(ext_id=U("place:ООО «Цифровые решения»")).practice,
                                         kind="own", company_name="ООО «Тест»", company_inn="7536123456")
        app.consent_letter.save("letter.pdf", ContentFile(b"%PDF-1.4 letter"), save=False)
        app.consent_name = "Письмо-согласие.pdf"
        app.save()
        r = self.get(f"files/{app.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.4 letter")
        self.assertIn("filename*=UTF-8''%D0%9F%D0%B8%D1%81%D1%8C%D0%BC%D0%BE", r["Content-Disposition"])

    def test_own_application_decision_via_api(self):
        app = Application.objects.create(student=Student.objects.get(user__username="andreev"),
                                         practice=Place.objects.get(ext_id=U("place:ООО «Цифровые решения»")).practice,
                                         kind="own", company_name="ООО «Цифровые решения»", company_inn="7536000001")
        place = U("place:ООО «Цифровые решения»")
        r = self.post("sync/applications/", {"items": [{"id": str(app.id), "status": "approved", "place": place}]})
        self.assertEqual(r.status_code, 200, r.content)
        app.refresh_from_db()
        self.assertEqual((app.status, str(app.place.ext_id)), ("approved", place))
        r = self.post("sync/places/", {"items": [{"id": place, "organization": U("org:ООО «Цифровые решения»"),
                                                  "practice": U("practice:ПИ-23-2026"), "title": "X",
                                                  "student": "11111111-2222-4333-8444-555555555555"}]})
        self.assertEqual(r.status_code, 400)
        self.assertIn("student", r.json()["message"])

    def test_unknown_file_404_and_token(self):
        self.assertEqual(self.get("files/00000000-0000-4000-8000-000000000000/").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/files/00000000-0000-4000-8000-000000000000/").status_code, 401)


class FormatTests(ApiTestCase):
    def test_iso_helpers(self):
        dt = timezone.make_aware(timezone.datetime(2026, 6, 2, 9, 31, 12, 555))
        self.assertEqual(events.iso_dt(dt), "2026-06-02T09:31:12")
        self.assertIsNone(events.iso_dt(None))
        self.assertTrue(re.match(r"^\d{4}-\d\d-\d\d$", events.iso_date(timezone.localdate())))
