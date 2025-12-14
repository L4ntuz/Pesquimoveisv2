from django.contrib import admin
from django.urls import path

from imoveis.views import (
    BuscarCEP,
    pagina_busca_cep,
    buscar_inteligente,
    dashboard,
)

urlpatterns = [
    path("admin/", admin.site.urls),

    # Página principal – formulário de busca
    path("", pagina_busca_cep, name="busca_cep"),

    # API JSON de CEP
    path("api/cep/<str:cep>/", BuscarCEP.as_view(), name="api_cep"),

    # Autocomplete
    path("buscar-inteligente/", buscar_inteligente, name="buscar_inteligente"),

    # Dashboard (você pode incrementar depois)
    path("dashboard/", dashboard, name="dashboard"),
]
