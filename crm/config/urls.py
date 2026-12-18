"""URL。Djangoの管理画面は入れない（仕様 7章）。"""
from django.urls import path

from consult import views

urlpatterns = [
    path("", views.index, name="index"),
    path("consult/new/", views.consult_new, name="consult_new"),
    path("consult/<int:pk>/sent/", views.sent, name="sent"),
    path("inbox/", views.inbox, name="inbox"),
    path("inbox/export.csv", views.inbox_csv, name="inbox_csv"),
    path("inbox/<int:pk>/update/", views.update, name="update"),
]
