"""Routes Notifications du contrat (section 6, Jalon 3) :
GET /notifications — boîte de réception de l'utilisateur courant, tri date_creation DESC,
filtre optionnel lues=true/false, page + compteur de non-lues (toutes, hors filtre) ;
PATCH /notifications/{id}/read — marque une notification lue. Une notification inconnue
ou appartenant à un AUTRE utilisateur -> 404 INTROUVABLE (pas de fuite d'existence).
"""
import sqlalchemy as sa
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.errors import ErreurAPI
from app.models.moderation import Notification
from app.models.utilisateur import Utilisateur
from app.schemas.moderation import (
    NotificationItem,
    NotificationListResponse,
    NotificationLueResponse,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get(
    "",
    response_model=NotificationListResponse,
    summary="Boite de reception de l'utilisateur courant (tri date_creation DESC, compteur de non-lues)",
)
async def lister_notifications(
    lues: bool | None = Query(
        None,
        description="true : seulement lues ; false : seulement non-lues ; absent : tout",
    ),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationListResponse:
    conditions = [Notification.id_destinataire == utilisateur_courant.id]
    if lues is not None:
        conditions.append(Notification.lue.is_(lues))
    filtre = sa.and_(*conditions)

    total = await db.scalar(sa.select(sa.func.count(Notification.id)).where(filtre))
    # le compteur de non-lues est TOUJOURS global (hors filtre lues)
    non_lues = await db.scalar(
        sa.select(sa.func.count(Notification.id)).where(
            Notification.id_destinataire == utilisateur_courant.id,
            Notification.lue.is_(False),
        )
    )
    items = (
        await db.scalars(
            sa.select(Notification)
            .where(filtre)
            .order_by(Notification.date_creation.desc(), Notification.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    return NotificationListResponse(
        items=[NotificationItem.model_validate(notification) for notification in items],
        total=total,
        page=page,
        page_size=page_size,
        non_lues=non_lues,
    )


@router.patch(
    "/{id_notification}/read",
    response_model=NotificationLueResponse,
    summary="Marque une notification comme lue (404 si inconnue ou appartenant a un autre utilisateur)",
)
async def marquer_notification_lue(
    id_notification: int,
    utilisateur_courant: Utilisateur = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationLueResponse:
    notification = await db.get(Notification, id_notification)
    # 404 aussi pour la notification d'un AUTRE utilisateur : pas de fuite d'existence
    if notification is None or notification.id_destinataire != utilisateur_courant.id:
        raise ErreurAPI(
            status_code=404,
            code="INTROUVABLE",
            message="Cette notification n'existe pas.",
            details={"id_notification": id_notification},
        )
    notification.lue = True
    await db.commit()
    return NotificationLueResponse(id=notification.id, lue=True)
