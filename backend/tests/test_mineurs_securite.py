"""Lot F (revue 2026-12-24) — mineurs sécurité : SSRF xhtml2pdf + exécutable déguisé.
Reproduction AVANT correctif (constats [LOCAL] du rapport du testeur) :

- « xhtml2pdf 0.2.29 incorpore des images du dossier de l'appli ; 0.2.16, encore
  autorisé par pyproject (>=0.2.16), atteint le réseau interne ». Correctif attendu :
  épingle >=0.2.29 ET aucune ressource externe/localement résolue dans les PDF générés
  (balises img/link/script/iframe/object/embed/base + url() CSS retirées à la
  conversion) ;
- « un ZIP contenant un .exe, renommé .docx, est accepté » : le MIME réel d'un ZIP est
  application/zip, toléré pour les OOXML. Correctif attendu : analyse du CONTENU —
  en-têtes d'exécutables (PE MZ / ELF) refusés partout, un .docx/.pptx/.xlsx doit être
  un ZIP OOXML valide ([Content_Types].xml présent).

Base de test uniquement (ged_enspd_test).
"""
import io
import struct
import threading
import time
import uuid
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

MOT_DE_PASSE = "MotDePasse#2026"

REPERTOIRE_BACKEND = Path(__file__).resolve().parents[1]


def _png_distinctif(largeur: int, hauteur: int) -> bytes:
    """PNG RGB uniforme aux dimensions-signatures (marqueur /Width dans le PDF)."""
    def chunk(type_, donnees):
        bloc = struct.pack(">I", len(donnees)) + type_ + donnees
        return bloc + struct.pack(">I", zlib.crc32(type_ + donnees) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", largeur, hauteur, 8, 2, 0, 0, 0)
    idat = zlib.compress((b"\x00" + b"\xff\x00\x00" * largeur) * hauteur)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


# ------------------------------------------------------------------ piège HTTP local
class _PiegeHTTP(BaseHTTPRequestHandler):
    requetes_recues: list[str] = []

    def do_GET(self):  # noqa: N802 (API http.server)
        _PiegeHTTP.requetes_recues.append(self.path)
        self.send_response(404)
        self.end_headers()

    def log_message(self, *args):  # silence
        return


@pytest.fixture
def piege_http():
    serveur = HTTPServer(("127.0.0.1", 0), _PiegeHTTP)
    port = serveur.server_address[1]
    _PiegeHTTP.requetes_recues = []
    thread = threading.Thread(target=serveur.serve_forever, daemon=True)
    thread.start()
    yield port
    serveur.shutdown()
    thread.join(timeout=2)


def _docx_factice_contenant_exe() -> bytes:
    """ZIP renommé .docx contenant un exécutable Windows (en-tête MZ)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr("malware.exe", b"MZ\x90\x00" + b"A" * 512)  # en-tête PE
        archive.writestr("notes.txt", "contenu arbitraire")
    return tampon.getvalue()


def _zip_sans_structure_ooxml() -> bytes:
    """ZIP ORDINAIRE (pas d'exe : libmagic le voit application/zip) renommé .docx —
    variant REPRODUCTIBLE dans le sandbox (le libmagic du Docker allégé voit aussi
    l'exe comme du simple zip)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr("fichier1.txt", "du texte ordinaire")
        archive.writestr("fichier2.txt", "encore du texte")
    return tampon.getvalue()


def _vrai_docx() -> bytes:
    """Document OOXML minimal mais VALIDE (structure [Content_Types].xml)."""
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            "<?xml version='1.0'?><Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
            "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/>"
            "<Default Extension='xml' ContentType='application/xml'/>"
            "<Override PartName='/word/document.xml' ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'/>"
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            "<?xml version='1.0'?><Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
            "<Relationship Id='rId1' Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument' Target='word/document.xml'/>"
            "</Relationships>",
        )
        archive.writestr(
            "word/document.xml",
            "<?xml version='1.0'?><w:document xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main'>"
            "<w:body><w:p><w:r><w:t>TD d'algorithmique</w:t></w:r></w:p></w:body></w:document>",
        )
    return tampon.getvalue()


# ------------------------------------------------------------------ xhtml2pdf / SSRF
@pytest.mark.asyncio
async def test_mineur_pdf_ne_charge_ressources_externes(client, creer_compte, creer_staff, piege_http):
    """La création directe ne doit JAMAIS résoudre des ressources du réseau/local :
    le piège HTTP local ne doit recevoir AUCUNE requête."""
    admin = await creer_staff("99A00019", "admin.mf@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133770", "enseignant.mf@enspd-udo.cm")
    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    # LE DEFECT (avant correctif) : xhtml2pdf charge l'image externe -> requête au piège.
    html = (
        "<p>Page de garde du cours</p>"
        f'<img src="http://127.0.0.1:{piege_http}/trap.png" alt="piege"/>'
        f'<link rel="stylesheet" href="http://127.0.0.1:{piege_http}/style.css"/>'
    )
    r = await client.post(
        "/api/documents/create",
        headers=enseignant["entetes"],
        json={
            "titre": "Cours avec image externe",
            "description": None,
            "contenu": html,
            "id_type": 1,
            "id_module": module["id"],
            "id_promotion": 1,
            "id_axe": None,
            "visibilite": "PUBLIC",
        },
    )
    assert r.status_code == 201, r.text

    time.sleep(0.5)  # laisse le piège enregistrer une éventuelle requête
    assert _PiegeHTTP.requetes_recues == [], (
        f"Mineur reproduit : xhtml2pdf a résolu des ressources externes "
        f"({_PiegeHTTP.requetes_recues}) — SSRF possible depuis la création directe."
    )


@pytest.mark.asyncio
async def test_mineur_pdf_ressource_locale_interdite(client, creer_compte, creer_staff):
    """xhtml2pdf 0.2.29 LAISSE LIRE les fichiers du dossier de l'application
    (<img src='storage/...'> est résolu dans l'arbre backend/ — constat du rapport).
    Correctif attendu : les balises ressources sont retirées à la conversion —
    l'image du dossier app ne doit plus apparaître dans le PDF généré."""
    admin = await creer_staff("99A00020", "admin.mf2@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133771", "enseignant.mf2@enspd-udo.cm")
    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    module = next(m for m in refs["modules"] if m["code"].startswith("TCO"))

    # image-signature 333x7 déposée DANS l'arbre de l'application (storage/)
    nom_image = f"piege_{uuid.uuid4().hex}.png"
    chemin_image = REPERTOIRE_BACKEND / "storage" / nom_image
    chemin_image.write_bytes(_png_distinctif(333, 7))
    try:
        r = await client.post(
            "/api/documents/create",
            headers=enseignant["entetes"],
            json={
                "titre": "TD ressources locales",
                "description": None,
                "contenu": (
                    "<p>TD local</p>"
                    f"<img src='storage/{nom_image}' alt='locale'/>"
                ),
                "id_type": 1,
                "id_module": module["id"],
                "id_promotion": 1,
                "id_axe": None,
                "visibilite": "PUBLIC",
            },
        )
        assert r.status_code == 201, r.text
        id_version = r.json()["version"]["id"] if "version" in r.json() else r.json()["id"]

        # télécharger le PDF généré et vérifier que l'image du dossier app
        # n'y est PAS incorporée (marqueur /Width 333)
        telechargement = await client.get(
            f"/api/versions/{id_version}/download", headers=admin["entetes"]
        )
        assert telechargement.status_code == 200, telechargement.text
        contenu_pdf = telechargement.content
        assert b"/Width 333" not in contenu_pdf, (
            "Mineur reproduit : l'image du dossier de l'application est incorporée "
            "dans le PDF généré (lecture de fichiers locaux autorisée par xhtml2pdf)."
        )
    finally:
        chemin_image.unlink(missing_ok=True)


# ------------------------------------------------------------------ exe déguisé
@pytest.mark.asyncio
async def test_mineur_exe_renomme_docx_refuse(client, creer_compte, creer_staff):
    """Un ZIP contenant un .exe, renommé .docx, doit être refusé 415."""
    admin = await creer_staff("99A00021", "admin.mf3@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133772", "enseignant.mf3@enspd-udo.cm")
    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()

    # un type de document qui autorise l'extension docx
    types_avec_docx = [
        t["id"] for t in refs["types_documents"] if "docx" in t["extensions"]
    ]
    assert types_avec_docx, "Seed attendu : au moins un type autorisant .docx"
    id_type_docx = types_avec_docx[0]

    corps = {
        "titre": "Dépôt suspect",
        "description": "",
        "id_type": id_type_docx,
        "id_module": next(m["id"] for m in refs["modules"] if m["code"].startswith("TCO")),
        "id_promotion": 1,
        "id_axe": None,
        "visibilite": "PUBLIC",
    }

    # LE DEFECT (avant correctif) : 201 — le ZIP déguisé passe le contrôle MIME (zip).
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=corps,
        files={"fichier": ("piège.docx", _docx_factice_contenant_exe(), "")},
    )
    assert r.status_code == 415, (
        f"Mineur reproduit : un ZIP contenant un .exe, renommé .docx, est accepté "
        f"({r.status_code} {r.text[:120]})."
    )

    # variant REPRODUCTIBLE dans le sandbox : zip ORDINAIRE (libmagic -> application/zip)
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data=corps,
        files={"fichier": ("déguisé.docx", _zip_sans_structure_ooxml(), "")},
    )
    assert r.status_code == 415, (
        f"Mineur reproduit : un ZIP ordinaire sans structure OOXML, renommé .docx, "
        f"est accepté ({r.status_code} {r.text[:120]})."
    )


@pytest.mark.asyncio
async def test_mineur_vrai_docx_toujours_accepte(client, creer_compte, creer_staff):
    """Contrôle : un VRAI docx OOXML valide reste accepté (pas de faux positif)."""
    admin = await creer_staff("99A00022", "admin.mf4@enspd-udo.cm", role="ADMINISTRATEUR")
    enseignant = await creer_compte("G133773", "enseignant.mf4@enspd-udo.cm")
    refs = (await client.get("/api/referentiels", headers=admin["entetes"])).json()
    id_type_docx = next(
        t["id"] for t in refs["types_documents"] if "docx" in t["extensions"]
    )
    r = await client.post(
        "/api/documents",
        headers=enseignant["entetes"],
        data={
            "titre": "TD d'algorithmique (docx valide)",
            "description": "",
            "id_type": id_type_docx,
            "id_module": next(m["id"] for m in refs["modules"] if m["code"].startswith("TCO")),
            "id_promotion": 1,
            "id_axe": None,
            "visibilite": "PUBLIC",
        },
        files={"fichier": ("td.docx", _vrai_docx(), "")},
    )
    assert r.status_code == 201, r.text
