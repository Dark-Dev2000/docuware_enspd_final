"""Route K du contrat (section 6, Jalon 4) : POST /annonces — diffusion ciblée
CLASSE / PROMOTION / AXE / FILIERE / DEPARTEMENT (Enseignant / Modérateur / Admin).

RÉSOLUTION DES DESTINATAIRES (décision d'architecte, testable avec le seed ENSPD
où les promotions sont des niveaux N1..N5 et où utilisateur porte id_promotion +
id_departement) :
- PROMOTION    -> utilisateurs ACTIF avec id_promotion == id_cible ;
- DEPARTEMENT  -> utilisateurs ACTIF avec id_departement == id_cible ;
- CLASSE       -> id_cible = id MODULE et id_promotion OBLIGATOIRE dans le body
                  (422 si absent) : destinataires = ACTIF avec id_promotion == la
                  promotion fournie (une « classe » = un module enseigné à une promotion) ;
- FILIERE      -> ACTIF dont id_departement == filiere.id_departement ET
                  promotion.niveau >= filiere.niveau_debut_division (les étudiants
                  « en filière » du département, à partir du niveau de division ;
                  filiere.niveau_debut_division NULL = filière jamais divisée ->
                  tout le département) ;
- AXE          -> mêmes destinataires que la FILIERE porteuse (limite documentée :
                  le modèle utilisateur ne porte pas l'axe de l'étudiant).
FAN-OUT : une notification par destinataire (type ANNONCE, sans id_document) ;
l'auteur ne reçoit JAMAIS sa propre annonce ; nombre_destinataires rempli.
"""
import sqlalchemy as sa
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_role
from app.core.errors import ErreurAPI
from app.models.academic import Axe, Departement, Filiere, Module, Promotion
from app.models.audit import JournalActivite
from app.models.moderation import Annonce, CibleAnnonce, Notification
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur
from app.schemas.admin import AnnonceBody, AnnonceResponse

router = APIRouter(prefix="/annonces", tags=["Annonces"])


async def _destinataires(
    db: AsyncSession, payload: AnnonceBody
) -> list[Utilisateur]:
    """Résout la liste des destinataires ACTIF selon la cible (404 si la cible
    référentielle est inconnue ; 422 si CLASSE sans id_promotion)."""
    cible = CibleAnnonce(payload.cible)
    conditions_base = [Utilisateur.statut_compte == StatutCompte.ACTIF]

    if cible == CibleAnnonce.PROMOTION:
        if await db.get(Promotion, payload.id_cible) is None:
            raise ErreurAPI(
                status_code=404, code="INTROUVABLE",
                message="La promotion indiquee n'existe pas.",
                details={"champ": "id_cible", "valeur": payload.id_cible},
            )
        conditions = conditions_base + [Utilisateur.id_promotion == payload.id_cible]

    elif cible == CibleAnnonce.DEPARTEMENT:
        if await db.get(Departement, payload.id_cible) is None:
            raise ErreurAPI(
                status_code=404, code="INTROUVABLE",
                message="Le departement indique n'existe pas.",
                details={"champ": "id_cible", "valeur": payload.id_cible},
            )
        conditions = conditions_base + [Utilisateur.id_departement == payload.id_cible]

    elif cible == CibleAnnonce.CLASSE:
        # id_cible = id MODULE ; id_promotion OBLIGATOIRE dans le body (422 si absent)
        if await db.get(Module, payload.id_cible) is None:
            raise ErreurAPI(
                status_code=404, code="INTROUVABLE",
                message="Le module indique n'existe pas.",
                details={"champ": "id_cible", "valeur": payload.id_cible},
            )
        if payload.id_promotion is None:
            raise ErreurAPI(
                status_code=422,
                code="VALIDATION_ERROR",
                message="Le champ id_promotion est obligatoire pour une annonce ciblee CLASSE.",
                details={"champ": "id_promotion"},
            )
        if await db.get(Promotion, payload.id_promotion) is None:
            raise ErreurAPI(
                status_code=404, code="INTROUVABLE",
                message="La promotion indiquee n'existe pas.",
                details={"champ": "id_promotion", "valeur": payload.id_promotion},
            )
        conditions = conditions_base + [Utilisateur.id_promotion == payload.id_promotion]

    else:  # FILIERE ou AXE : destinataires = « étudiants en filière » du département
        if cible == CibleAnnonce.FILIERE:
            filiere = await db.get(Filiere, payload.id_cible)
        else:
            axe = await db.get(Axe, payload.id_cible)
            if axe is None:
                raise ErreurAPI(
                    status_code=404, code="INTROUVABLE",
                    message="L'axe indique n'existe pas.",
                    details={"champ": "id_cible", "valeur": payload.id_cible},
                )
            filiere = await db.get(Filiere, axe.id_filiere)
            if filiere is None:
                raise ErreurAPI(
                    status_code=404, code="INTROUVABLE",
                    message="La filiere porteuse de cet axe n'existe plus.",
                    details={"champ": "id_cible", "valeur": payload.id_cible},
                )
        conditions = conditions_base + [Utilisateur.id_departement == filiere.id_departement]
        # à partir du niveau de division (NULL = filière jamais divisée : tout le département)
        if filiere.niveau_debut_division is not None:
            conditions.append(Promotion.niveau >= filiere.niveau_debut_division)

    if cible in (CibleAnnonce.FILIERE, CibleAnnonce.AXE):
        # filière tronc commun (id_departement NULL) : aucun destinataire
        # (égalité SQL avec NULL -> jamais vrai ; sémantique conservée explicitement)
        if filiere.id_departement is None:
            return []
        requete = (
            sa.select(Utilisateur)
            .join(Promotion, Utilisateur.id_promotion == Promotion.id)
            .where(sa.and_(*conditions))
        )
    else:
        requete = sa.select(Utilisateur).where(sa.and_(*conditions))
    return list((await db.scalars(requete)).all())


@router.post(
    "",
    response_model=AnnonceResponse,
    status_code=201,
    summary="Diffusion ciblée d'une annonce avec fan-out de notifications (l'auteur ne la reçoit pas)",
)
async def publier_annonce(
    payload: AnnonceBody,
    utilisateur_courant: Utilisateur = Depends(
        require_role(RoleUtilisateur.ENSEIGNANT, RoleUtilisateur.MODERATEUR, RoleUtilisateur.ADMINISTRATEUR)
    ),
    db: AsyncSession = Depends(get_db),
) -> AnnonceResponse:
    destinataires = await _destinataires(db, payload)
    vises = [d for d in destinataires if d.id != utilisateur_courant.id]

    annonce = Annonce(
        id_auteur=utilisateur_courant.id,
        titre=payload.titre,
        contenu=payload.contenu,
        cible=CibleAnnonce(payload.cible),
        id_cible=payload.id_cible,
        id_promotion=payload.id_promotion,
        nombre_destinataires=len(vises),
    )
    db.add(annonce)
    await db.flush()  # annonce.id

    for destinataire in vises:
        db.add(
            Notification(
                id_destinataire=destinataire.id,
                type="ANNONCE",
                titre=payload.titre,
                contenu=payload.contenu,
                id_document=None,
            )
        )
    db.add(
        JournalActivite(
            id_utilisateur=utilisateur_courant.id,
            action="PUBLICATION_ANNONCE",
            details={
                "id_annonce": annonce.id,
                "cible": payload.cible,
                "id_cible": payload.id_cible,
                "nombre_destinataires": len(vises),
            },
        )
    )
    await db.commit()
    await db.refresh(annonce)
    return AnnonceResponse(
        id=annonce.id,
        cible=annonce.cible.value,
        id_cible=annonce.id_cible,
        nombre_destinataires=annonce.nombre_destinataires,
        date_creation=annonce.date_creation,
    )
