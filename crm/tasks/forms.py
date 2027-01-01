from django import forms

from consult import demo_data

from . import services
from .models import Company, NotificationSetting, Task


def field_choices():
    return [(f, f) for f in demo_data.fields()]


class TaskForm(forms.ModelForm):
    """追加と編集で同じフォーム。法定の期限もここで自由に直せる。"""

    field = forms.ChoiceField(label="分野", choices=())
    tags_text = forms.CharField(label="タグ（「、」か空白で区切る）", required=False, max_length=200)
    due_date = forms.DateField(label="期限", required=False, widget=forms.DateInput(attrs={"type": "date"}))

    class Meta:
        model = Task
        fields = ["title", "kind", "field", "due_date", "status", "assignee", "amount", "memo", "repeat"]
        labels = {"title": "タスク名", "kind": "種類", "status": "状態", "assignee": "担当（任意）",
                  "amount": "金額（円・任意）", "memo": "社内メモ", "repeat": "繰り返し"}
        widgets = {"memo": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["field"].choices = field_choices()
        if self.instance.pk:
            self.fields["tags_text"].initial = "、".join(t.name for t in self.instance.tags.all())

    def clean(self):
        data = super().clean()
        if data.get("repeat", "none") != "none" and not data.get("due_date"):
            self.add_error("due_date", "繰り返すときは期限を入れてください")
        data["tag_names"] = services.parse_tags(data.get("tags_text", ""))
        return data


class QuickAddForm(forms.Form):
    """一覧の上の1行追加。名前と期限だけで入れられる（残りは後で編集）。"""

    title = forms.CharField(label="タスク名", max_length=120)
    due_date = forms.DateField(label="期限", required=False, widget=forms.DateInput(attrs={"type": "date"}))
    field = forms.ChoiceField(label="分野", choices=())
    repeat = forms.ChoiceField(label="繰り返し", choices=Task._meta.get_field("repeat").choices, initial="none")

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["field"].choices = field_choices()

    def clean(self):
        data = super().clean()
        if data.get("repeat", "none") != "none" and not data.get("due_date"):
            self.add_error("due_date", "繰り返すときは期限を入れてください")
        return data


class StatusForm(forms.Form):
    status = forms.ChoiceField(choices=Task._meta.get_field("status").choices)


class CompanyForm(forms.ModelForm):
    employees = forms.ChoiceField(label="従業員数（役員を除く）", choices=())
    fiscal_month = forms.TypedChoiceField(label="決算月", coerce=int, choices=[(m, f"{m}月") for m in range(1, 13)])

    class Meta:
        model = Company
        fields = ["name", "fiscal_month", "employees", "withholding_special"]
        labels = {"name": "会社名", "withholding_special": "源泉所得税の納期の特例あり"}

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["employees"].choices = [(b["code"], b["label"]) for b in demo_data.bands()]


class NotificationForm(forms.ModelForm):
    class Meta:
        model = NotificationSetting
        fields = ["enabled", "recipient"]
        labels = {"enabled": "毎週月曜の通知をオンにする", "recipient": "宛先（会社で1つ）"}

    def clean(self):
        data = super().clean()
        if data.get("enabled") and not data.get("recipient"):
            self.add_error("recipient", "通知をオンにするときは宛先を入れてください")
        return data


class TagRenameForm(forms.Form):
    name = forms.CharField(max_length=services.TAG_MAX)
