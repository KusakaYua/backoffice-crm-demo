import csv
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
from consult.services import csv_safe

from . import services
from .forms import CompanyForm, NotificationForm, QuickAddForm, StatusForm, TagRenameForm, TaskForm
from .models import NotificationSetting, Tag, Task

# ---- ログインと権限 ---------------------------------------------------------


def _login_key(request):
    user = (request.POST.get("username") or "").strip().lower()[:150]
    ip = request.META.get("REMOTE_ADDR", "")
    return f"tasks-login-fail:{user}:{ip}"


def get_user_model_exists(user):
    from django.contrib.auth import get_user_model

    return get_user_model().objects.filter(pk=user.pk).exists()


class ThrottledLoginView(auth_views.LoginView):
    """ログイン。同じ名前と接続元から10分に5回失敗したら、しばらく受け付けない。"""

    template_name = "registration/login.html"
    redirect_authenticated_user = True

    def get_context_data(self, **kw):
        return {**super().get_context_data(**kw), "demo_mode": settings.TASKS_DEMO_MODE}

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


# ---- 公開デモの入口（Issue #7） -------------------------------------------

DEMO_KEY = "tasks_demo_company"
_KEEP_ACROSS_LOGIN = ("owner", DEMO_KEY)  # ログインし直しても残すセッションの値（相談CRMの「自分の入力」など）


def _login_keep(request, user):
    """ログインし直すとセッションが空になるので、相談CRMの印などを引き継ぐ。"""
    from django.contrib.auth import login

    kept = {k: request.session[k] for k in _KEEP_ACROSS_LOGIN if k in request.session}
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    for k, v in kept.items():
        request.session[k] = v


@require_POST
def demo_start(request):
    """そのブラウザ専用の見本の会社を作って、編集者として入る。"""
    from consult.services import _hit, owner_key

    from . import demo

    if not settings.TASKS_DEMO_MODE:
        return HttpResponseForbidden("デモは使えません")
    now = timezone.now()
    demo.purge_expired(now)
    per, per_w = settings.TASKS_DEMO_RATE_PER_SESSION
    total, total_w = settings.TASKS_DEMO_RATE_GLOBAL
    key = owner_key(request, create=True)
    if _hit(f"demo:owner:{key}", per, per_w) or _hit("demo:global", total, total_w):
        return render(request, "registration/login.html", {"demo_limited": True, "form": None,
                                                           "demo_mode": True}, status=429)
    old = request.session.get(DEMO_KEY)
    if old:  # 前に作った見本の会社は消してから作り直す
        from .models import Company
        c = Company.objects.filter(pk=old, is_demo=True).first()
        if c:
            services.delete_company(c)
    company, editor, _viewer = demo.create_demo(now, timezone.localdate())
    request.session[DEMO_KEY] = company.pk
    _login_keep(request, editor)
    return redirect("tasks:dashboard")


@require_POST
@member_required
def demo_switch(request):
    """見本の会社の中で、編集者と法人閲覧を切り替える（見え方の違いを試すため）。"""
    company = request.membership.company
    if not company.is_demo or request.session.get(DEMO_KEY) != company.pk:
        return HttpResponseForbidden("見本の会社だけで切り替えられます")
    role = "viewer" if request.membership.can_edit else "editor"
    other = company.members.select_related("user").get(role=role).user
    _login_keep(request, other)
    return redirect("tasks:dashboard")


def _task(request, pk):
    """見える範囲のタスクだけ。他社や見えないタスクは404。"""
    return get_object_or_404(services.visible_tasks(request.membership), pk=pk)


# ---- 一覧（ダッシュボード） -------------------------------------------------


@require_GET
@member_required
def dashboard(request):
    from . import demo

    demo.purge_expired(timezone.now())
    if not get_user_model_exists(request.user):
        return redirect(settings.LOGIN_URL)
    services.purge_trash(timezone.now(), request.membership.company)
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
        undo=_undo_task(request),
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


UNDO_KEY = "tasks_last_deleted"


def _undo_task(request):
    """直前にゴミ箱へ移したタスク（一覧の「元に戻す」用）。編集者だけ。"""
    if not request.membership.can_edit:
        return None
    pk = request.session.get(UNDO_KEY)
    return services.trashed_tasks(request.membership).filter(pk=pk).first() if pk else None


@require_POST
@editor_required
def task_delete(request, pk):
    """削除はゴミ箱へ移すだけ。一覧の「元に戻す」かゴミ箱から戻せる。"""
    t = _task(request, pk)
    t.deleted_at = timezone.now()
    t.save(update_fields=["deleted_at", "updated_at"])
    request.session[UNDO_KEY] = t.pk
    return redirect("tasks:dashboard")


@require_GET
@editor_required
def trash(request):
    services.purge_trash(timezone.now(), request.membership.company)
    rows = [{"t": t, "purge_at": services.trash_deadline(t)} for t in services.trashed_tasks(request.membership)]
    return render(request, "tasks/trash.html", _ctx(request, rows=rows, keep_days=services.TRASH_KEEP_DAYS))


@require_POST
@editor_required
def task_restore(request, pk):
    t = get_object_or_404(services.trashed_tasks(request.membership), pk=pk)
    t.deleted_at = None
    t.save(update_fields=["deleted_at", "updated_at"])
    if request.session.get(UNDO_KEY) == pk:
        del request.session[UNDO_KEY]
    messages.info(request, f"「{t.title}」を戻しました")
    return redirect(request.POST.get("next") == "trash" and "tasks:trash" or "tasks:dashboard")


@require_POST
@editor_required
def task_purge(request, pk):
    """ゴミ箱から完全に消す。元に戻せないので、タスク名をそのまま打ち込んだときだけ消す。"""
    t = get_object_or_404(services.trashed_tasks(request.membership), pk=pk)
    if request.POST.get("confirm_title", "").strip() != t.title:
        messages.error(request, f"完全に削除しませんでした。「{t.title}」と同じ名前を打ち込んでください")
        return redirect("tasks:trash")
    t.delete()
    messages.info(request, "完全に削除しました")
    return redirect("tasks:trash")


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
    # 金額と社内メモは編集者だけが選べる。法人閲覧では指定されても入れない（Issue #4）
    can_edit = request.membership.can_edit
    opts = services.IcsOptions(assignee=request.GET.get("with_assignee") == "1",
                               memo=can_edit and request.GET.get("with_memo") == "1",
                               amount=can_edit and request.GET.get("with_amount") == "1")
    body = services.build_ics(sorted(qs, key=services.sort_key), today, opts)
    resp = HttpResponse(body, content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="tasks-{today:%Y%m%d}.ics"'
    return resp


@require_GET
@member_required
def export_csv(request):
    """いまの絞り込みの法人タスクをCSVで書き出す。法人閲覧では金額とメモの列を入れない。"""
    today = timezone.localdate()
    qs, _ = services.filter_tasks(services.visible_tasks(request.membership), request.GET, today)
    tasks = sorted(qs.prefetch_related("tags"), key=services.sort_key)
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="tasks-{today:%Y%m%d}.csv"'
    resp.write("\ufeff")  # Excelで開いて文字化けしないように
    w = csv.writer(resp)
    rows = services.csv_rows(tasks, with_private=request.membership.can_edit)
    for r in rows:
        w.writerow([csv_safe(v) for v in r])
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
        members=company.members.select_related("user").order_by("role", "id"),
        preview_subject=subject, preview_body=body, max_fails=notify.MAX_FAILS))


@require_GET
@editor_required
def export_company(request):
    """会社のデータをまとめてJSONで書き出す（編集者だけ。Issue #6）。"""
    import json

    data = services.company_export(request.membership.company, timezone.now())
    resp = HttpResponse(json.dumps(data, ensure_ascii=False, indent=1), content_type="application/json; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="company-export-{timezone.localdate():%Y%m%d}.json"'
    return resp


@require_POST
@editor_required
def account_delete(request, pk):
    """会社のアカウントを消す。確認のため名前を打ち込む。編集者が1人もいなくなる消し方はできない。"""
    from django.contrib.auth import logout

    company = request.membership.company
    m = get_object_or_404(company.members.select_related("user"), pk=pk)
    name = m.user.get_username()
    if request.POST.get("confirm_username", "").strip() != name:
        messages.error(request, f"消しませんでした。確認のため「{name}」と打ち込んでください")
        return redirect("tasks:settings")
    if m.role == "editor" and services.editors_left(company, excluding_user=m.user) == 0:
        messages.error(request, "編集者が1人もいなくなるため消せません。会社ごと消すときは「会社のデータをすべて削除」を使ってください")
        return redirect("tasks:settings")
    is_self = m.user_id == request.user.id
    m.user.delete()
    if is_self:
        logout(request)
        return redirect(settings.LOGIN_URL)
    messages.info(request, f"アカウント「{name}」を消しました")
    return redirect("tasks:settings")


@require_POST
@editor_required
def company_delete(request):
    """会社のデータをすべて消す（タスク・タグ・設定・アカウント）。会社名をそのまま打ち込んだときだけ。戻せない。"""
    from django.contrib.auth import logout

    company = request.membership.company
    if request.POST.get("confirm_company", "").strip() != company.name:
        messages.error(request, "消しませんでした。確認のため会社名をそのまま打ち込んでください")
        return redirect("tasks:settings")
    logout(request)
    services.delete_company(company)
    return render(request, "tasks/company_deleted.html", status=200)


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
