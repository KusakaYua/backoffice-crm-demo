from django.urls import path

from . import views

app_name = "tasks"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("demo/start/", views.demo_start, name="demo_start"),
    path("demo/switch/", views.demo_switch, name="demo_switch"),
    path("add/", views.quick_add, name="quick_add"),
    path("new/", views.task_new, name="new"),
    path("<int:pk>/edit/", views.task_edit, name="edit"),
    path("<int:pk>/delete/", views.task_delete, name="delete"),
    path("<int:pk>/status/", views.task_status, name="status"),
    path("import-legal/", views.import_legal, name="import_legal"),
    path("export.ics", views.export_ics, name="export_ics"),
    path("export.csv", views.export_csv, name="export_csv"),
    path("trash/", views.trash, name="trash"),
    path("<int:pk>/restore/", views.task_restore, name="restore"),
    path("<int:pk>/purge/", views.task_purge, name="purge"),
    path("settings/", views.settings_view, name="settings"),
    path("settings/export.json", views.export_company, name="export_company"),
    path("settings/accounts/<int:pk>/delete/", views.account_delete, name="account_delete"),
    path("settings/delete-company/", views.company_delete, name="company_delete"),
    path("tags/<int:pk>/rename/", views.tag_rename, name="tag_rename"),
    path("tags/<int:pk>/delete/", views.tag_delete, name="tag_delete"),
]
