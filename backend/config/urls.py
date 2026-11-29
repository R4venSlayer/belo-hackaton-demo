from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerSplitView

from apps.cuentas.views import salud

api = [
    path("salud", salud, name="salud"),
    path("schema", SpectacularAPIView.as_view(), name="schema"),
    # Split: el JavaScript de Swagger va en un archivo aparte (la CSP prohíbe scripts en línea)
    path("docs", SpectacularSwaggerSplitView.as_view(url_name="schema"), name="docs"),
    path("", include("apps.cuentas.urls")),
    path("", include("apps.proveedor.urls")),
    path("", include("apps.gestion.urls")),
    path("", include("apps.envios.urls")),
    path("", include("apps.riesgo.urls")),
    path("", include("apps.ia.urls")),
    path("", include("apps.telegram.urls")),
    path("", include("apps.credito.urls")),
    path("", include("apps.inversiones.urls")),
]

urlpatterns = [
    # APPEND_SLASH=False: /admin no redirige solo, así que se hace explícito
    path("admin", RedirectView.as_view(url="/admin/", permanent=False)),
    path("admin/", admin.site.urls),
    path("api/", include(api)),
]

# 404 y 500 en JSON bajo /api (docs/DECISIONES.md S2)
handler404 = "apps.cuentas.errores.no_encontrado"
handler500 = "apps.cuentas.errores.error_interno"
