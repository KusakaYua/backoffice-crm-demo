"""URL。Djangoの管理画面は入れない（仕様 7章）。"""
from django.contrib.auth import views as auth_views
from django.urls import include, path

from consult import views
from tasks import views as task_views

urlpatterns = [
    path("", views.index, name="index"),
    path("about/external/", views.external, name="external"),  # 外部送信の説明（Issue #11）
    path("consult/new/", views.consult_new, name="consult_new"),
    path("consult/<int:pk>/sent/", views.sent, name="sent"),
    path("inbox/", views.inbox, name="inbox"),
    path("inbox/export.csv", views.inbox_csv, name="inbox_csv"),
    path("inbox/<int:pk>/update/", views.update, name="update"),
    # 法人タスク（月1,000円版の試作。Issue #3）。ログインが要る
    path("tasks/", include("tasks.urls")),
    path("accounts/login/", task_views.ThrottledLoginView.as_view(), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
]
