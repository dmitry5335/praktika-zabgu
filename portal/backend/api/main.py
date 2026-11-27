from django.utils import timezone
from ninja import NinjaAPI

from portal.events import iso_dt

from .auth import ExchangeToken
from .events import router as events_router
from .files import router as files_router
from .schemas import PingOut
from .sync import router as sync_router

api = NinjaAPI(
    title="Портал практики - API обмена с 1С",
    version="1.0",
    description="REST API для модуля обмена конфигурации «ПрактикаСтудентов». "
                "Все запросы - с заголовком Authorization: Bearer <ключ обмена>.",
    urls_namespace="api_v1",
    auth=ExchangeToken(),
    docs_url="/docs",
)


@api.get("/ping/", response=PingOut, tags=["Служебные"], summary="Проверка связи и ключа обмена")
def ping(request):
    return {"status": "ok", "server_time": iso_dt(timezone.now())}


api.add_router("/sync/", sync_router, tags=["1С → портал"])
api.add_router("/events/", events_router, tags=["Портал → 1С"])
api.add_router("/files/", files_router, tags=["Файлы"])
