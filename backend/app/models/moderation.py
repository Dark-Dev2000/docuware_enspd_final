"""Table `perimetre_moderateur` (contrat section 5.3)."""
import enum
from datetime import date

from sqlalchemy import Boolean, Date, ForeignKey, Integer, String, text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class TypePerimetre(str, enum.Enum):
    TRONC_COMMUN = "TRONC_COMMUN"
    DEPARTEMENT = "DEPARTEMENT"
    FILIERE = "FILIERE"
    AXE = "AXE"


class PerimetreModerateur(Base):
    __tablename__ = "perimetre_moderateur"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_utilisateur: Mapped[int] = mapped_column(ForeignKey("utilisateur.id"), nullable=False)
    type_perimetre: Mapped[TypePerimetre] = mapped_column(
        SAEnum(TypePerimetre, name="type_perimetre", native_enum=True), nullable=False
    )
    # Cible generique selon type_perimetre (id du tronc commun / departement / filiere / axe)
    id_cible: Mapped[int] = mapped_column(Integer, nullable=False)
    id_axe: Mapped[int | None] = mapped_column(ForeignKey("axe.id"), nullable=True)
    niveau: Mapped[int | None] = mapped_column(Integer, nullable=True)
    date_designation: Mapped[date] = mapped_column(
        Date, nullable=False, server_default=func.current_date()
    )
    date_fin_mandat: Mapped[date | None] = mapped_column(Date, nullable=True)
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"), default=True)

    utilisateur = relationship("Utilisateur", back_populates="perimetres_moderateur")
