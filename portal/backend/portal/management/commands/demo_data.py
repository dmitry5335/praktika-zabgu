import uuid

from django.core.management.base import BaseCommand, CommandError

from api.sync import sync_dicts

NS = uuid.UUID("0c5d8a3e-7b21-4f60-9d2a-6e4b1c3f7a90")


def U(key):
    return str(uuid.uuid5(NS, key))


STUDENTS = [
    ("Андреев Илья Сергеевич", "2301001", "andreev"),
    ("Белова Анна Олеговна", "2301002", "belova"),
    ("Воронов Кирилл Дмитриевич", "2301003", "voronov"),
    ("Григорьева Мария Андреевна", "2301004", "grigorieva"),
    ("Данилов Артём Игоревич", "2301005", "danilov"),
    ("Егорова Полина Викторовна", "2301006", "egorova"),
]

ORGS = [
    ("ООО «Цифровые решения»", "7536000001", "г. Чита, ул. Ленина, 1", "Разработка и сопровождение 1С",
     "Доработка конфигураций 1С, отчёты на СКД, обмен данными", 3,
     "Ковалёв Сергей Петрович", "Начальник отдела разработки", "kovalev", ("ПП-0007", "active")),
    ("ООО «Сибирский интегратор»", "7536000002", "г. Чита, ул. Бутина, 42", "Веб-разработка на Python",
     "Разработка веб-сервисов на Django, REST API, тестирование", 2,
     "Лебедева Ольга Ивановна", "Руководитель группы", "lebedeva", None),
    ("МАУ «Городской информационный центр»", "7536000003", "г. Чита, ул. Амурская, 15",
     "Техническая поддержка и администрирование", "Сопровождение пользователей, администрирование сети и серверов", 2,
     "Орлов Виктор Павлович", "Начальник ИТ-отдела", "orlov", ("ПП-0005", "active")),
    ("ЗабГУ, кафедра ПИМ", "7534000000", "г. Чита, ул. Александро-Заводская, 30",
     "Разработка учебных программных средств", "Разработка учебных приложений и электронных курсов кафедры", 1,
     "Смирнов Алексей Николаевич", "Старший преподаватель", "smirnov_k", ("ПИМ-0001", "active")),
]


class Command(BaseCommand):
    help = "Загрузить тестовые данные раздела 6 спецификации (для показа портала без 1С)"

    def push(self, kind, items):
        code, body = sync_dicts(kind, items)
        if code != 200:
            raise CommandError(f"{kind}: {body}")
        self.stdout.write(f"{kind}: created {body['created']}, updated {body['updated']}")

    def handle(self, *args, **opts):
        group = U("group:ПИ-23")
        practice = U("practice:ПИ-23-2026")
        self.push("groups", [{"id": group, "name": "ПИ-23", "direction": "09.03.03 Прикладная информатика",
                              "profile": "Прикладная информатика в экономике", "course": 3}])
        self.push("organizations", [{"id": U("org:" + o[0]), "name": o[0], "inn": o[1], "address": o[2]}
                                    for o in ORGS])
        self.push("university-supervisors", [
            {"id": U("us:petrova"), "full_name": "Петрова Наталья Викторовна", "position": "доцент кафедры ПИМ",
             "email": "petrova@example.com"},
            {"id": U("us:smirnov"), "full_name": "Смирнов Алексей Николаевич",
             "position": "старший преподаватель кафедры ПИМ", "email": "smirnov@example.com"}])
        self.push("company-supervisors", [
            {"id": U("cs:" + o[8]), "organization": U("org:" + o[0]), "full_name": o[6], "position": o[7],
             "email": f"{o[8]}@example.com", "login": o[8], "password": "Company2026!"} for o in ORGS])
        self.push("students", [
            {"id": U("st:" + s[2]), "full_name": s[0], "group": group, "record_book": s[1],
             "email": f"{s[2]}@example.com", "phone": "+7914000%04d" % (i + 1), "login": s[2],
             "password": "Practice2026!"} for i, s in enumerate(STUDENTS)])
        self.push("practices", [{
            "id": practice, "name": "Производственная практика ПИ-23, 2026", "kind": "production",
            "type": "технологическая (проектно-технологическая)", "year": "2025/2026", "course": 3,
            "start_date": "2026-06-22", "end_date": "2026-07-19", "report_deadline": "2026-09-11",
            "enrollment_open": True, "groups": [group]}])
        self.push("places", [{
            "id": U("place:" + o[0]), "organization": U("org:" + o[0]), "practice": practice, "title": o[3],
            "description": o[4], "address": o[2], "slots": o[5], "free_slots": o[5],
            "supervisor": U("cs:" + o[8]), "published": True} for o in ORGS])
        self.push("contracts", [{
            "id": U("contract:" + o[9][0]), "number": o[9][0], "date": "2026-01-15", "organization": U("org:" + o[0]),
            "start_date": "2026-01-01", "end_date": "2026-12-31", "status": o[9][1]} for o in ORGS if o[9]])
        self.stdout.write(self.style.SUCCESS("Тестовые данные загружены. Студенты: пароль Practice2026!, "
                                             "руководители от предприятий: Company2026!"))
