from uuid import UUID

from ninja import Router

from portal.files import file_response
from portal.models import Application, Contract, ReportVersion

from .schemas import ErrorOut

router = Router()


@router.get("/{uuid:file_id}/", response={404: ErrorOut},
            summary="Скачать файл (версия отчёта, скан договора, письмо-согласие предприятия)",
            description="UUID ищется среди версий отчётов (ReportVersion.id), договоров (Contract.ext_id) "
                        "и заявок на своё предприятие (Application.id).")
def get_file(request, file_id: UUID):
    rv = ReportVersion.objects.filter(id=file_id).first()
    if rv and rv.file:
        return file_response(rv.file, rv.file_name, allow_accel=False)
    contract = Contract.objects.filter(ext_id=file_id).first()
    if contract and contract.scan:
        return file_response(contract.scan, contract.scan_name or contract.scan.name.rsplit("/", 1)[-1],
                             allow_accel=False)
    app = Application.objects.filter(id=file_id).first()
    if app and app.consent_letter:
        return file_response(app.consent_letter, app.consent_name or app.consent_letter.name.rsplit("/", 1)[-1],
                             allow_accel=False)
    return 404, {"status": "error", "message": f"file {file_id} not found"}
