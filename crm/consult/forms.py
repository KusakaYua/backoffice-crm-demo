from django import forms
from django.conf import settings

from . import demo_data
from .models import STATUS_CHOICES


class ContextForm(forms.Form):
    """カレンダーからURLで渡される値。決めた範囲の外は弾く。"""

    fiscal_month = forms.IntegerField(min_value=1, max_value=12)
    employees = forms.CharField(max_length=10)
    item = forms.CharField(max_length=10)
    kind = forms.ChoiceField(choices=list(demo_data.KIND_LABELS.items()))

    def clean_employees(self):
        v = self.cleaned_data["employees"]
        if demo_data.band(v) is None:
            raise forms.ValidationError("従業員数の区分が正しくありません")
        return v

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        allowed = {i["id"]: i for i in demo_data.acceptable_items(data["employees"], data["kind"])}
        it = allowed.get(data["item"])
        if it is None:
            raise forms.ValidationError("この項目・相談の種類は受け付けていません（カレンダーの一覧にある項目だけ受け付けます）")
        data["item_obj"] = it
        return data


class ConsultForm(ContextForm):
    """相手が書くのは呼び名（任意）と相談内容だけ。"""

    nickname = forms.CharField(label="呼び名（任意）", required=False, max_length=settings.CONSULT_NICKNAME_MAX,
                               widget=forms.TextInput(attrs={"placeholder": "例：経理の田中（仮名で）", "autocomplete": "off"}))
    body = forms.CharField(label="相談内容", max_length=settings.CONSULT_BODY_MAX,
                           widget=forms.Textarea(attrs={"rows": 6, "maxlength": settings.CONSULT_BODY_MAX}))

    def clean_body(self):
        v = self.cleaned_data["body"].strip()
        if not v:
            raise forms.ValidationError("相談内容を入れてください")
        return v


class UpdateForm(forms.Form):
    status = forms.ChoiceField(choices=STATUS_CHOICES)
    field = forms.ChoiceField(choices=[])
    assignee = forms.CharField(required=False, max_length=30)
    memo = forms.CharField(required=False, max_length=300)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["field"].choices = [(f, f) for f in demo_data.fields()]
