import re

from django import forms
from django.conf import settings

from .models import GRADE_CHOICES, DiaryEntry

REPORT_EXT = (".pdf", ".docx")
SCAN_EXT = (".pdf", ".jpg", ".jpeg", ".png")


def check_file(f, allowed):
    name = f.name.lower()
    if not name.endswith(allowed):
        raise forms.ValidationError("Допустимые форматы: " + ", ".join(allowed))
    if f.size > settings.MAX_UPLOAD_SIZE:
        raise forms.ValidationError("Файл больше 20 МБ")
    return f


class ApplicationForm(forms.Form):
    comment = forms.CharField(label="Комментарий для кафедры", required=False, max_length=1000,
                              widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Почему вас интересует это место (необязательно)"}))


class OwnPlaceForm(forms.Form):
    company_name = forms.CharField(label="Наименование предприятия", max_length=150,
                                   widget=forms.TextInput(attrs={"placeholder": "ООО «Название»"}))
    company_inn = forms.CharField(label="ИНН", max_length=12, widget=forms.TextInput(
        attrs={"placeholder": "10 или 12 цифр", "inputmode": "numeric"}))
    company_address = forms.CharField(label="Адрес", max_length=250)
    company_unit = forms.CharField(label="Подразделение, направление работ (по желанию)", max_length=150,
                                   required=False)
    supervisor_name = forms.CharField(label="Руководитель от предприятия (ФИО)", max_length=150)
    supervisor_position = forms.CharField(label="Должность руководителя", max_length=100)
    supervisor_phone = forms.CharField(label="Телефон руководителя", max_length=20, required=False,
                                       widget=forms.TextInput(attrs={"placeholder": "+7 914 000-00-00"}))
    supervisor_email = forms.EmailField(label="E-mail руководителя", required=False)
    comment = forms.CharField(label="Комментарий для кафедры (по желанию)", required=False, max_length=1000,
                              widget=forms.Textarea(attrs={"rows": 3, "placeholder": "Как нашли предприятие, чем будете заниматься"}))
    consent_letter = forms.FileField(label="Письмо-согласие предприятия (по желанию: PDF, JPG, PNG до 20 МБ)",
                                     required=False, widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png"}))

    def clean_company_inn(self):
        inn = re.sub(r"\s+", "", self.cleaned_data["company_inn"])
        if not inn.isdigit() or len(inn) not in (10, 12):
            raise forms.ValidationError("ИНН должен состоять из 10 цифр (организация) или 12 цифр (ИП)")
        return inn

    def clean_supervisor_phone(self):
        phone = self.cleaned_data["supervisor_phone"].strip()
        if phone and (not re.fullmatch(r"[\d\s()+\-]+", phone) or len(re.sub(r"\D", "", phone)) < 6):
            raise forms.ValidationError("Телефон: только цифры, пробелы, скобки, + и -, не меньше 6 цифр")
        return phone

    def clean_consent_letter(self):
        f = self.cleaned_data.get("consent_letter")
        return check_file(f, SCAN_EXT) if f else None

    def clean(self):
        data = super().clean()
        if (not data.get("supervisor_phone") and not data.get("supervisor_email")
                and "supervisor_email" not in self.errors and "supervisor_phone" not in self.errors):
            self.add_error("supervisor_phone", "Укажите телефон или e-mail руководителя от предприятия")
        return data


class DiaryEntryForm(forms.ModelForm):
    class Meta:
        model = DiaryEntry
        fields = ["date", "text"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "text": forms.Textarea(attrs={"rows": 3, "placeholder": "Что сделано за день"}),
        }

    def __init__(self, *args, assignment=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.assignment = assignment
        if assignment is not None:
            p = assignment.practice
            self.fields["date"].widget.attrs.update(min=f"{p.start_date:%Y-%m-%d}", max=f"{p.end_date:%Y-%m-%d}")

    def clean_date(self):
        d = self.cleaned_data["date"]
        p = self.assignment.practice
        if not (p.start_date <= d <= p.end_date):
            raise forms.ValidationError(f"Дата должна быть в пределах практики: {p.start_date:%d.%m.%Y} - {p.end_date:%d.%m.%Y}")
        other = DiaryEntry.objects.filter(assignment=self.assignment, date=d).exclude(pk=self.instance.pk).first()
        if other and other.confirmed:
            raise forms.ValidationError("Запись за этот день уже подтверждена руководителем, изменить её нельзя")
        return d


class ReportUploadForm(forms.Form):
    file = forms.FileField(label="Файл отчёта (PDF или DOCX, до 20 МБ)",
                           widget=forms.ClearableFileInput(attrs={"accept": ".pdf,.docx"}))

    def clean_file(self):
        return check_file(self.cleaned_data["file"], REPORT_EXT)


class ScanUploadForm(forms.Form):
    scan = forms.FileField(label="Скан подписанного договора (PDF, JPG, PNG, до 20 МБ)")

    def clean_scan(self):
        return check_file(self.cleaned_data["scan"], SCAN_EXT)


class ReviewForm(forms.Form):
    text = forms.CharField(label="Отзыв (характеристика) о прохождении практики",
                           widget=forms.Textarea(attrs={"rows": 8}))
    recommended_grade = forms.TypedChoiceField(label="Рекомендуемая оценка", choices=GRADE_CHOICES, coerce=int)
