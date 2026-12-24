"""Table `utilisateur` (contrat section 5.1)."""
import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class RoleUtilisateur(str, enum.Enum):
    ETUDIANT = "ETUDIANT"
    ENSEIGNANT = "ENSEIGNANT"
    MODERATEUR = "MODERATEUR"
    ADMINISTRATEUR = "ADMINISTRATEUR"


class StatutCompte(str, enum.Enum):
    ACTIF = "ACTIF"
    SUSPENDU = "SUSPENDU"
    EN_ATTENTE_EMAIL = "EN_ATTENTE_EMAIL"
    # C4 (revue 2026-12-24, arbitre « les deux ») : e-mail vérifié mais en attente de
    # validation MANUELLE par l'administration (profils ENSEIGNANT uniquement).
    EN_ATTENTE_VALIDATION = "EN_ATTENTE_VALIDATION"


class Utilisateur(Base):
    __tablename__ = "utilisateur"

    id: Mapped[int] = mapped_column(primary_key=True)
    matricule: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    email_verifie: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false"), default=False
    )
    nom: Mapped[str] = mapped_column(String(100), nullable=False)
    prenom: Mapped[str] = mapped_column(String(100), nullable=False)
    mot_de_passe_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[RoleUtilisateur] = mapped_column(
        SAEnum(RoleUtilisateur, name="role_utilisateur", native_enum=True), nullable=False
    )
    statut_compte: Mapped[StatutCompte] = mapped_column(
        SAEnum(StatutCompte, name="statut_compte", native_enum=True),
        nullable=False,
        default=StatutCompte.EN_ATTENTE_EMAIL,
    )
    id_promotion: Mapped[int | None] = mapped_column(ForeignKey("promotion.id"), nullable=True)
    id_departement: Mapped[int | None] = mapped_column(ForeignKey("departement.id"), nullable=True)
    # M4 (revue 2026-12-24, arbitre) : rôle d'origine conservé à la nomination d'un
    # modérateur — la révocation (route E) RESTAURE ce rôle (ENSEIGNANT -> ENSEIGNANT,
    # ETUDIANT -> ETUDIANT) au lieu de remettre systématiquement ETUDIANT.
    # NULL pour les comptes créés avant la migration 0006 (fallback : ETUDIANT).
    role_avant_nomination: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # M5e (revue 2026-12-24) : jti du refresh token COURANT — rotation à chaque
    # /auth/refresh ; réutilisation d'un refresh déjà consommé = 401 TOKEN_INVALIDE.
    refresh_jti_courant: Mapped[str | None] = mapped_column(String(32), nullable=True)
    date_creation: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    perimetres_moderateur: Mapped[list["PerimetreModerateur"]] = relationship(  # noqa: F821
        back_populates="utilisateur"
    )
