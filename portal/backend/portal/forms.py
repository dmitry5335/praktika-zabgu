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
    file = forms.FileField(label="Файл отчёта (PDF или DOCX, до 20 МБ)")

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
