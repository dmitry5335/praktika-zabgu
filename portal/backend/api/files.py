from uuid import UUID

from ninja import Router

from portal.files import file_response
from portal.models import Contract, ReportVersion

from .schemas import ErrorOut

router = Router()


@router.get("/{uuid:file_id}/", response={404: ErrorOut}, summary="Скачать файл (версия отчёта или скан договора)",
            description="UUID ищется среди версий отчётов (ReportVersion.id) и договоров (Contract.ext_id).")
def get_file(request, file_id: UUID):
    rv = ReportVersion.objects.filter(id=file_id).first()
    if rv and rv.file:
        return file_response(rv.file, rv.file_name, allow_accel=False)
    contract = Contract.objects.filter(ext_id=file_id).first()
    if contract and contract.scan:
        return file_response(contract.scan, contract.scan_name or contract.scan.name.rsplit("/", 1)[-1],
                             allow_accel=False)
    return 404, {"status": "error", "message": f"file {file_id} not found"}
