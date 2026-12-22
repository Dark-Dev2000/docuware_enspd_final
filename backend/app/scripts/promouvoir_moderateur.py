"""SCRIPT DE PROMOTION (HORS CONTRAT D'API — usage tests / E2E uniquement, Jalon 3).

Passe un utilisateur au role MODERATEUR (statut_compte=ACTIF, email_verifie=true) et
lui cree un PerimetreModerateur ACTIF (actif=true, date_fin_mandat NULL).

Commande EXACTE, lancee depuis `backend/` (mecanique `-m` identique au worker OCR :
le cwd `backend/` est place en tete de sys.path et le package `app` est importable) :

    python -m app.scripts.promouvoir_moderateur \
        --matricule <matricule> \
        --type-perimetre AXE|FILIERE|TRONC_COMMUN|DEPARTEMENT \
        --id-cible <id> \
        [--niveau N] [--axe ID]

Le script ne doit PAS etre place hors du package `app` (backend/scripts/ echouerait avec
ModuleNotFoundError). Les fixtures pytest creent leurs moderateurs DIRECTEMENT en base
et n'utilisent PAS ce script.
"""
import argparse
import asyncio

import sqlalchemy as sa

from app.core.db import SessionLocale
from app.models.moderation import PerimetreModerateur, TypePerimetre
from app.models.utilisateur import RoleUtilisateur, StatutCompte, Utilisateur


def _arguments() -> argparse.Namespace:
    parseur = argparse.ArgumentParser(
        description=(
            "Promeut un utilisateur en MODERATEUR (statut ACTIF, e-mail verifie) et lui "
            "affecte un perimetre de moderation actif."
        )
    )
    parseur.add_argument("--matricule", required=True, help="Matricule ENSPD de l'utilisateur cible")
    parseur.add_argument(
        "--type-perimetre",
        required=True,
        choices=[t.value for t in TypePerimetre],
        help="Type de perimetre de moderation",
    )
    parseur.add_argument(
        "--id-cible", required=True, type=int, help="Id cible selon le type (tronc commun / departement / filiere / axe)"
    )
    parseur.add_argument("--niveau", type=int, default=None, help="Niveau du perimetre (REQUIS pour TRONC_COMMUN)")
    parseur.add_argument(
        "--axe", type=int, default=None, help="Id d'axe optionnel (colonne perimetre_moderateur.id_axe)"
    )
    return parseur.parse_args()


async def _promouvoir(args: argparse.Namespace) -> int:
    type_perimetre = TypePerimetre(args.type_perimetre)
    if type_perimetre == TypePerimetre.TRONC_COMMUN and args.niveau is None:
        print("ERREUR : --niveau est requis pour un perimetre TRONC_COMMUN (contrat : niveau du tronc commun).")
        return 1

    async with SessionLocale() as session:
        utilisateur = await session.scalar(
            sa.select(Utilisateur).where(Utilisateur.matricule == args.matricule)
        )
        if utilisateur is None:
            print(f"ERREUR : aucun utilisateur avec le matricule {args.matricule!r}.")
            return 1

        utilisateur.role = RoleUtilisateur.MODERATEUR
        utilisateur.statut_compte = StatutCompte.ACTIF
        utilisateur.email_verifie = True

        perimetre = PerimetreModerateur(
            id_utilisateur=utilisateur.id,
            type_perimetre=type_perimetre,
            id_cible=args.id_cible,
            id_axe=args.axe,
            niveau=args.niveau,
            actif=True,
        )
        session.add(perimetre)
        await session.commit()
        await session.refresh(perimetre)

        print(
            f"OK : {utilisateur.prenom} {utilisateur.nom} ({utilisateur.matricule}) est "
            f"MODERATEUR (compte ACTIF, e-mail verifie)."
        )
        print(
            f"Perimetre actif cree : id={perimetre.id}, type={perimetre.type_perimetre.value}, "
            f"id_cible={perimetre.id_cible}, niveau={perimetre.niveau}, id_axe={perimetre.id_axe}."
        )
        return 0


def main() -> None:
    code_sortie = asyncio.run(_promouvoir(_arguments()))
    raise SystemExit(code_sortie)


if __name__ == "__main__":
    main()
