from django.contrib.auth.views import LogoutView
from django.urls import path
from . import views
urlpatterns = [
    path("",views.dashboard,name="dashboard"),path("connexion/",views.Login.as_view(),name="login"),
    path("deconnexion/",LogoutView.as_view(),name="logout"),path("explorateur/",views.explorer,name="explorer"),
    path("documents/importer/",views.edit,name="upload"),path("documents/<int:pk>/",views.detail,name="detail"),
    path("documents/<int:pk>/modifier/",views.edit,name="edit"),path("documents/<int:pk>/actions/<slug:op>/",views.action,name="action"),
    path("documents/<int:pk>/fichiers/<int:vid>/",views.file_view,name="file"),
    path("partage/externe/<uuid:token>/",views.external,name="external"),path("gestion/<slug:kind>/",views.manage,name="manage"),
    path("journal/",views.journal,name="journal")]
