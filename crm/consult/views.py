import csv
from urllib.parse import urlencode

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import demo_data, services
from .forms import ConsultForm, ContextForm, UpdateForm
from .context import SAMPLE_QUERY
from .models import Consultation


def _common():
    return {
        "keep_hours": settings.CONSULT_KEEP_SECONDS // 3600,
        "body_max": settings.CONSULT_BODY_MAX,
    }


@require_GET
def index(request):
    """公開デモの入口。一言説明、だれが何に困っているか、何をしたか、デモへの道、相談への道（Issue #7）。"""
    return render(request, "consult/home.html", {
        **_common(),
        "calendar_url": settings.PUBLIC_CALENDAR_URL,
        "contact_url": settings.PUBLIC_CONTACT_URL,
        "consult_sample": reverse("consult_new") + "?" + urlencode(SAMPLE_QUERY),
    })


@require_GET
def external(request):
    """外部送信の説明（Issue #11）。測定IDが無い間は「計測していない」と出す。"""
    return render(request, "consult/external.html", _common())


def consult_new(request):
    """カレンダーの「相談する」から開くフォーム。決算月・従業員数・項目・種類は入った状態にする。"""
    services.purge_expired()
    today = timezone.localdate()
    ctx = ContextForm(request.POST if request.method == "POST" else request.GET)
    if not ctx.is_valid():
        # URLの値が範囲外・一覧に無い項目のときは受け付けない
        return render(request, "consult/bad_request.html", _common(), status=400)
    c = ctx.cleaned_data
    it = c["item_obj"]
    deadline = demo_data.next_due(it, c["fiscal_month"], today)

    if request.method == "POST":
        form = ConsultForm(request.POST)
        if form.is_valid():
            owner = services.owner_key(request, create=True)
            if services.rate_limited(owner):
                return render(request, "consult/rate_limited.html", _common(), status=429)
            d = form.cleaned_data
            obj = Consultation.objects.create(
                owner_key=owner, fiscal_month=d["fiscal_month"], employees=d["employees"],
                item_id=it["id"], item_title=it["title"], kind=d["kind"], deadline=deadline,
                nickname=d["nickname"], body=d["body"], field=it["field"],
                body_hints=",".join(demo_data.body_hints(d["body"], it["field"])),
            )
            return redirect("sent", pk=obj.pk)
    else:
        form = ConsultForm(initial={k: c[k] for k in ("fiscal_month", "employees", "item", "kind")})

    preview = services.to_row(Consultation(
        fiscal_month=c["fiscal_month"], employees=c["employees"], item_id=it["id"], item_title=it["title"],
        kind=c["kind"], deadline=deadline, field=it["field"]), None, today)
    return render(request, "consult/new.html", {**_common(), "form": form, "item": it, "preview": preview,
                                                "fiscal_month": c["fiscal_month"]})


@require_GET
def sent(request, pk):
    """送った直後の画面。付いたラベルを見せる。"""
    owner = services.owner_key(request)
    c = Consultation.objects.filter(pk=pk, is_sample=False, owner_key=owner).first() if owner else None
    if c is None:
        raise Http404
    row = services.to_row(c, None, timezone.localdate())
    return render(request, "consult/sent.html", {**_common(), "row": row})


@require_GET
def inbox(request):
    services.purge_expired()
    owner = services.owner_key(request)
    today = timezone.localdate()
    rows = services.rows_for(owner, today)
    summary = {"total": len(rows), "urgent": sum(r.urgency.code == "red" for r in rows)}

    rows, f = services.filter_rows(rows, request.GET)
    query = urlencode({k: v for k, v in f.items() if v})
    return render(request, "consult/inbox.html", {
        **_common(), "rows": rows, "summary": summary, "fields": demo_data.fields(),
        "urgencies": [("red", "急ぎ"), ("yellow", "90日以内"), ("gray", "91日以上・期限なし")],
        "f_field": f["field"], "f_urgency": f["urgency"], "f_mine": f["mine"], "query": query,
        "status_choices": UpdateForm.base_fields["status"].choices,
    })


@require_POST
def update(request, pk):
    """状態・分野ラベル・担当・メモを変える。見本データへの変更はこのブラウザだけに残る。"""
    owner = services.owner_key(request, create=True)
    c = services.get_visible(owner, pk)
    if c is None:
        raise Http404
    form = UpdateForm(request.POST)
    if form.is_valid():
        services.update(owner, c, **form.cleaned_data)
    back = request.POST.get("back", "")
    url = reverse("inbox")
    if back.startswith("?") and "\n" not in back and "\r" not in back:
        url += back
    return redirect(url + f"#c{c.pk}")


@require_GET
def inbox_csv(request):
    """絞り込み中の相談一覧をCSVで書き出す。見本データと、このブラウザで送った相談だけが入る。"""
    services.purge_expired()
    owner = services.owner_key(request)
    today = timezone.localdate()
    rows, _ = services.filter_rows(services.rows_for(owner, today), request.GET)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="consultations-{today:%Y%m%d}.csv"'
    resp.write("\ufeff")  # Excel で文字化けしないよう、先頭に BOM を付ける
    w = csv.writer(resp)
    w.writerow(services.CSV_COLUMNS)
    w.writerows(services.csv_records(rows))
    return resp
