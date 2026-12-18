from datetime import timedelta
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden, QueryDict
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from consult import demo_data

from . import services
from .forms import CompanyForm, NotificationForm, QuickAddForm, StatusForm, TagRenameForm, TaskForm
from .models import NotificationSetting, Tag, Task

# ---- ログインと権限 ---------------------------------------------------------


def _login_key(request):
    user = (request.POST.get("username") or "").strip().lower()[:150]
    ip = request.META.get("REMOTE_ADDR", "")
    return f"tasks-login-fail:{user}:{ip}"


class ThrottledLoginView(auth_views.LoginView):
    """ログイン。同じ名前と接続元から10分に5回失敗したら、しばらく受け付けない。"""

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def post(self, request, *a, **kw):
        limit, window = settings.TASKS_LOGIN_FAIL_LIMIT
        if cache.get(_login_key(request), 0) >= limit:
            return render(request, self.template_name, {"locked": True, "form": self.get_form_class()(request)}, status=429)
        return super().post(request, *a, **kw)

    def form_invalid(self, form):
        key = _login_key(self.request)
        limit, window = settings.TASKS_LOGIN_FAIL_LIMIT
        cache.add(key, 0, window)
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, window)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(_login_key(self.request))
        return super().form_valid(form)


def member_required(view):
    """ログイン済みで、どこかの会社に入っている人だけ。"""

    @wraps(view)
    def wrapper(request, *a, **kw):
        if not request.user.is_authenticated:
            return redirect(f"{settings.LOGIN_URL}?{urlencode({'next': request.get_full_path()})}")
        m = getattr(request.user, "membership", None)
        if m is None:
            return HttpResponseForbidden("会社に入っていないアカウントです")
        request.membership = m
        return view(request, *a, **kw)

    return wrapper


def editor_required(view):
    """編集者だけ。法人閲覧は閲覧専用なので403。"""

    @wraps(view)
    @member_required
    def wrapper(request, *a, **kw):
        if not request.membership.can_edit:
            return render(request, "tasks/forbidden.html", _ctx(request), status=403)
        return view(request, *a, **kw)

    return wrapper


def _ctx(request, **kw):
    m = request.membership
    return {"m": m, "company": m.company, "can_edit": m.can_edit, **kw}


def _task(request, pk):
    """見える範囲のタスクだけ。他社や見えないタスクは404。"""
    return get_object_or_404(services.visible_tasks(request.membership), pk=pk)


# ---- 一覧（ダッシュボード） -------------------------------------------------


@require_GET
@member_required
def dashboard(request):
    today = timezone.localdate()
    base = services.visible_tasks(request.membership)
    qs, chosen = services.filter_tasks(base, request.GET, today)
    tasks = sorted(qs.prefetch_related("tags"), key=services.sort_key)
    rows = []
    for t in tasks:
        u = demo_data.urgency(t.due_date, today)
        rows.append({"t": t, "u": u, "days": (t.due_date - today).days if t.due_date else None,
                     "info": services.item_info(t), "tags": list(t.tags.all()),
                     "amount": f"{t.amount:,}" if t.amount is not None else None})
    open_all = base.exclude(status="done")
    summary = {"open": open_all.count(),
               "urgent": open_all.filter(due_date__lte=today + timedelta(days=30)).count()}
    query = urlencode(chosen)
    return render(request, "tasks/dashboard.html", _ctx(
        request, rows=rows, chosen=chosen, query=query, summary=summary, today=today,
        fields=demo_data.fields(), near_choices=services.NEAR_CHOICES, status_filters=services.STATUS_FILTERS,
        assignees=sorted(set(base.exclude(assignee="").values_list("assignee", flat=True))),
        tags=Tag.objects.filter(company=request.membership.company),
        quick=QuickAddForm() if request.membership.can_edit else None,
        status_choices=Task._meta.get_field("status").choices,
        has_legal=base.filter(kind="legal").exists(),
    ))


# ---- 追加・編集・削除 -------------------------------------------------------


FILTER_KEYS = ("field", "assignee", "status", "tag", "near")


def _back_to_list(request):
    """一覧へ戻る。フォームの back に入れた絞り込みだけを引き継ぐ（それ以外の値は捨てる）。"""
    back = QueryDict(request.POST.get("back", ""))
    keep = {k: back[k] for k in FILTER_KEYS if back.get(k)}
    url = reverse("tasks:dashboard")
    return redirect(f"{url}?{urlencode(keep)}" if keep else url)


@require_POST
@editor_required
def quick_add(request):
    form = QuickAddForm(request.POST)
    if not form.is_valid():
        for errs in form.errors.values():
            for e in errs:
                messages.error(request, f"追加できませんでした：{e}")
        return _back_to_list(request)
    d = form.cleaned_data
    Task.objects.create(company=request.membership.company, owner=request.user, title=d["title"],
                        due_date=d["due_date"], field=d["field"], repeat=d["repeat"])
    return _back_to_list(request)


@editor_required
def task_new(request):
    form = TaskForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            t = form.save(commit=False)
            t.company = request.membership.company
            t.owner = request.user
            t.save()
            services.set_tags(t, form.cleaned_data["tag_names"])
        return redirect("tasks:dashboard")
    return render(request, "tasks/task_form.html", _ctx(request, form=form, new=True))


@editor_required
def task_edit(request, pk):
    t = _task(request, pk)
    was_done = t.status == "done"
    form = TaskForm(request.POST or None, instance=t)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            t = form.save(commit=False)
            becoming_done = t.status == "done" and not was_done
            if becoming_done:
                services.complete(t)
            else:
                t.save()
            services.set_tags(t, form.cleaned_data["tag_names"])
        return redirect("tasks:dashboard")
    return render(request, "tasks/task_form.html", _ctx(request, form=form, task=t, info=services.item_info(t)))


@require_POST
@editor_required
def task_delete(request, pk):
    _task(request, pk).delete()
    return redirect("tasks:dashboard")


@require_POST
@editor_required
def task_status(request, pk):
    """一覧の行から状態だけを変える。完了にすると、繰り返しなら次の回ができる。"""
    t = _task(request, pk)
    form = StatusForm(request.POST)
    if not form.is_valid():
        return HttpResponse("状態の値が正しくありません", status=400)
    new = form.cleaned_data["status"]
    if new == "done" and t.status != "done":
        services.complete(t)
    else:
        t.status = new
        t.save(update_fields=["status", "updated_at"])
    return _back_to_list(request)


@require_POST
@editor_required
def import_legal(request):
    services.import_legal(request.membership.company, timezone.localdate(), owner=request.user)
    return redirect("tasks:dashboard")


# ---- カレンダー転記 ---------------------------------------------------------


@require_GET
@member_required
def export_ics(request):
    today = timezone.localdate()
    qs, _ = services.filter_tasks(services.visible_tasks(request.membership), request.GET, today)
    opts = services.IcsOptions(assignee=request.GET.get("with_assignee") == "1",
                               memo=request.GET.get("with_memo") == "1",
                               amount=request.GET.get("with_amount") == "1")
    body = services.build_ics(sorted(qs, key=services.sort_key), today, opts)
    resp = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="tasks-{today:%Y%m%d}.ics"'
    return resp


# ---- 設定（編集者だけ） -----------------------------------------------------


@editor_required
def settings_view(request):
    company = request.membership.company
    ns, _ = NotificationSetting.objects.get_or_create(company=company)
    which = request.POST.get("which")
    cform = CompanyForm(request.POST if which == "company" else None, instance=company, prefix="c")
    nform = NotificationForm(request.POST if which == "notify" else None, instance=ns, prefix="n")
    if request.method == "POST":
        if which == "company" and cform.is_valid():
            cform.save()
            return redirect("tasks:settings")
        if which == "notify" and nform.is_valid():
            obj = nform.save(commit=False)
            if obj.enabled:
                obj.fail_count = 0  # オンに戻したら失敗の数え直し
            obj.save()
            return redirect("tasks:settings")
    from . import notify
    subject, body = notify.build_digest(company, timezone.localdate())
    return render(request, "tasks/settings.html", _ctx(
        request, cform=cform, nform=nform, ns=ns, tags=Tag.objects.filter(company=company),
        preview_subject=subject, preview_body=body, max_fails=notify.MAX_FAILS))


@require_POST
@editor_required
def tag_rename(request, pk):
    tag = get_object_or_404(Tag, pk=pk, company=request.membership.company)
    form = TagRenameForm(request.POST)
    if form.is_valid():
        name = form.cleaned_data["name"].strip()
        other = Tag.objects.filter(company=tag.company, name=name).exclude(pk=tag.pk).first()
        if other:  # 同じ名前があれば1つにまとめる
            for t in tag.tasks.all():
                t.tags.add(other)
            tag.delete()
        elif name:
            tag.name = name
            tag.save()
    return redirect("tasks:settings")


@require_POST
@editor_required
def tag_delete(request, pk):
    get_object_or_404(Tag, pk=pk, company=request.membership.company).delete()
    return redirect("tasks:settings")
