"""Indexation plein texte — M8 (revue 2026-12-24).

Trois défauts du rapport du testeur :
- « reseaux » ne trouvait pas « Réseaux » : la config « french » de PostgreSQL CONSERVE
  les accents et l'extension `unaccent` n'existe pas dans l'installation portable ->
  la normalisation NFKD (é -> e, ç -> c...) est appliquée CÔTÉ PYTHON, à l'écriture de
  l'index (dépôt, création directe, OCR, migration 0006) comme à la lecture
  (GET /documents/search).
- pas de mot PARTIEL : la requête passe par `to_tsquery('french', token:*)` — chaque
  token nettoyé est matché en PRÉFIXE (websearch_to_tsquery ne sait pas faire).
- le CODE du module (ex. « GL-BDA ») est ajouté au texte indexé.

Toute écriture de search_vector (dépôt, création, OCR) DOIT passer par texte_index()
pour rester cohérente avec la requête de la recherche.
"""
import re
import unicodedata


def sans_accents(texte: str) -> str:
    """NFKD -> retrait des signes diacritiques combinants (é->e, ç->c, à->a)."""
    decomp = unicodedata.normalize("NFKD", texte or "")
    return "".join(car for car in decomp if not unicodedata.combining(car))


def texte_index(
    titre: str | None,
    description: str | None,
    code_module: str | None,
    texte_ocr: str | None = None,
) -> str:
    """Texte normalisé SANS accents indexé dans document.search_vector :
    titre || description || code du module || texte OCR (le worker OCR écrase ensuite
    avec le texte reconnu)."""
    morceaux = [titre, description, code_module, texte_ocr]
    return sans_accents(" ".join(m for m in morceaux if m))


_MOTIF_TOKEN = re.compile(r"[0-9A-Za-zÀ-ÿ]+")


def tokens_requete(q: str) -> list[str]:
    """Tokens SÛRS pour to_tsquery : lettres/chiffres uniquement (accents retirés,
    ponctuation exclue — protège des erreurs de syntaxe to_tsquery sur une saisie
    libre contenant & | ! ( ) etc.)."""
    mots = _MOTIF_TOKEN.findall(q or "")
    resultats = []
    for mot in mots:
        normalise = sans_accents(mot)
        if normalise:
            resultats.append(normalise)
    return resultats


def requete_prefixe(q: str) -> str:
    """Corps de to_tsquery : chaque token devient `token:*`, combinés par ET.
    Ex. « Réseaux informatiques » -> 'reseau:* & informatique:*'."""
    return " & ".join(f"{token}:*" for token in tokens_requete(q))
