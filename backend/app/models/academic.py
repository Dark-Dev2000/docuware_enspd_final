"""Referentiel academique ENSPD : departement, filiere, axe, promotion, module (contrat section 5.2).

- Chaque niveau de ciblage porte `quota_max_moderateurs` (defaut 2).
- `axe` reference `filiere` et precise `niveau_debut_division` (3, 4 ou 5).
"""
import sqlalchemy as sa
from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Departement(Base):
    __tablename__ = "departement"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    quota_max_moderateurs: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("2"), default=2
    )


class Filiere(Base):
    __tablename__ = "filiere"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    # NULL pour les troncs communs (TCO / SCO) qui ne depend d'aucun departement
    id_departement: Mapped[int | None] = mapped_column(ForeignKey("departement.id"), nullable=True)
    # Niveau a partir duquel la filiere se divise en axes (3, 4 ou 5) ; NULL si jamais divisee
    niveau_debut_division: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quota_max_moderateurs: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("2"), default=2
    )


class Axe(Base):
    __tablename__ = "axe"
    __table_args__ = (UniqueConstraint("id_filiere", "code", name="uq_axe_id_filiere_code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), nullable=False)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    id_filiere: Mapped[int] = mapped_column(ForeignKey("filiere.id"), nullable=False)
    niveau_debut_division: Mapped[int] = mapped_column(Integer, nullable=False)  # 3 / 4 / 5
    quota_max_moderateurs: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("2"), default=2
    )


class Promotion(Base):
    __tablename__ = "promotion"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    libelle: Mapped[str] = mapped_column(String(150), nullable=False)
    niveau: Mapped[int] = mapped_column(Integer, nullable=False)  # 1 a 5
    annee_academique: Mapped[str] = mapped_column(String(9), nullable=False)  # ex. 2025-2026


class Module(Base):
    __tablename__ = "module"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    id_filiere: Mapped[int | None] = mapped_column(ForeignKey("filiere.id"), nullable=True)
    id_axe: Mapped[int | None] = mapped_column(ForeignKey("axe.id"), nullable=True)

    __table_args__ = (sa.UniqueConstraint("id_axe", "code", name="uq_module_id_axe_code"),)
