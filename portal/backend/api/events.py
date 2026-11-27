from ninja import Router

from portal.events import iso_dt
from portal.models import OutboxEvent

from .schemas import AckIn, EventsPageOut, StatusOut

router = Router()


@router.get("/", response=EventsPageOut, summary="Новые события портала (после номера after)")
def list_events(request, after: int = 0, limit: int = 100):
    limit = max(1, min(limit, 500))
    events = [{"id": e.id, "type": e.type, "created_at": iso_dt(e.created_at), "data": e.data}
              for e in OutboxEvent.objects.filter(id__gt=after).order_by("id")[:limit]]
    return {"status": "ok", "last_id": events[-1]["id"] if events else after, "events": events}


@router.post("/ack/", response=StatusOut, summary="Подтвердить обработку событий до last_id включительно")
def ack_events(request, body: AckIn):
    OutboxEvent.objects.filter(id__lte=body.last_id, delivered=False).update(delivered=True)
    return {"status": "ok"}
