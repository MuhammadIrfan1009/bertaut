from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.accounts.dependencies import Actor, get_current_actor
from app.modules.cv.schemas import (
    CVDocumentCreateRequest,
    CVDocumentListResponse,
    CVDocumentOut,
    CVDocumentUpdateRequest,
    CVExportAcceptedResponse,
    CVExportDownloadResponse,
    CVOptimizeRequest,
    CVOptimizeResponse,
    CVTailorRequest,
    CVTemplateListResponse,
)
from app.modules.cv.service import (
    _doc_to_out,
    create_cv_document,
    enqueue_cv_export,
    get_cv_export_download,
    get_owned_cv_or_raise,
    get_verified_cv_export_bytes,
    list_cv_documents,
    list_cv_templates,
    optimize_cv_document,
    run_cv_export_task,
    tailor_cv_document,
    update_cv_document,
)

router = APIRouter(tags=["cv-studio"])


@router.get("/cv-templates", response_model=CVTemplateListResponse)
def get_cv_templates(db: Session = Depends(get_db)) -> CVTemplateListResponse:
    return list_cv_templates(db)


@router.post("/cv-documents", response_model=CVDocumentOut, status_code=status.HTTP_201_CREATED)
def post_cv_document(
    payload: CVDocumentCreateRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CVDocumentOut:
    return create_cv_document(db, actor, payload)


@router.get("/cv-documents", response_model=CVDocumentListResponse)
def get_cv_documents(
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CVDocumentListResponse:
    return list_cv_documents(db, actor)


@router.get("/cv-documents/{doc_id}", response_model=CVDocumentOut)
def get_cv_document(
    doc_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CVDocumentOut:
    doc = get_owned_cv_or_raise(db, doc_id, actor)
    return _doc_to_out(doc)


@router.patch("/cv-documents/{doc_id}", response_model=CVDocumentOut)
def patch_cv_document(
    doc_id: str,
    payload: CVDocumentUpdateRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CVDocumentOut:
    return update_cv_document(db, actor, doc_id, payload)


@router.post(
    "/cv-documents/{doc_id}/tailor",
    response_model=CVDocumentOut,
    status_code=status.HTTP_201_CREATED,
)
def post_tailor_cv_document(
    doc_id: str,
    payload: CVTailorRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CVDocumentOut:
    return tailor_cv_document(db, actor, doc_id, payload)


@router.post("/cv-documents/{doc_id}/optimize", response_model=CVOptimizeResponse)
def post_optimize_cv_document(
    doc_id: str,
    payload: CVOptimizeRequest,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
) -> CVOptimizeResponse:
    return optimize_cv_document(db, actor, doc_id, payload)


@router.post(
    "/cv-documents/{doc_id}/export",
    response_model=CVExportAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def post_export_cv_document(
    doc_id: str,
    background_tasks: BackgroundTasks,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CVExportAcceptedResponse:
    accepted = enqueue_cv_export(db, settings, actor, doc_id)
    background_tasks.add_task(
        run_cv_export_task,
        db.get_bind(),
        settings,
        doc_id,
        accepted.task_id,
    )
    return accepted


@router.get("/cv-documents/{doc_id}/export/download", response_model=CVExportDownloadResponse)
def get_cv_export_download_url(
    doc_id: str,
    actor: Actor = Depends(get_current_actor),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CVExportDownloadResponse:
    return get_cv_export_download(db, settings, actor, doc_id)


@router.get("/cv-documents/{doc_id}/export/file")
def get_cv_export_file(
    doc_id: str,
    expires: int = Query(...),
    signature: str = Query(...),
    v: int | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    pdf_bytes = get_verified_cv_export_bytes(
        db=db,
        settings=settings,
        doc_id=doc_id,
        expires=expires,
        signature=signature,
        version_no=v,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="bertaut-cv-{doc_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )
