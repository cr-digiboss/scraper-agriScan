"""Import du tableau « Catalogue machines agricoles Belgique » (CSV).

Colonnes attendues : N°, Catégorie, Marque, Modèle, Puissance (ch), Années de production,
Moteur, Transmission / système, Caractéristiques clés, Origine de la marque,
Lien avec la Belgique / remarque.

Le tableau est converti en fiches brutes (FicheBrute) puis suit le pipeline habituel
(extraction, écriture « à vérifier », rapport). Choix de conversion :

- les catégories non agricoles (télescopiques BTP, robots de traite, raclage) sont écartées ;
- les marques que le scraper collecte déjà sont ignorées par défaut : leurs fiches ont des
  specs détaillées et un autre nommage des modèles, un import créerait des doublons
  (--garder-marques-scrapees pour les importer quand même) ;
- « Puissance (ch) » est lue selon son sens : « Tracteur env. 80 ch » est la puissance
  REQUISE d'un outil, « env. 250 » celle du moteur d'une machine motorisée ;
- « 2013 – 2021 » donne une année de fin (et le statut « discontinued » si elle est
  passée), « 2015 – aujourd'hui » une production en cours ;
- la colonne « Lien avec la Belgique » est une remarque commerciale : elle va dans la
  description, pas dans les specs.
"""

from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .modele import FicheBrute
from .normalisation import sans_accents

# Catégories écartées : pas des machines agricoles (clé sans accents, minuscules).
CATEGORIES_ECARTEES = {
    "telescopique btp": "chantier / BTP",
    "robot de traite": "équipement de traite, pas une machine agricole",
    "raclage": "équipement de bâtiment d'élevage",
}

ELEVAGE = "Élevage & stabulation"  # catégorie qui existe déjà dans le catalogue

# Libellé du tableau → (catégorie, sous-catégorie) du catalogue. La catégorie est celle
# des fiches existantes (Tracteurs, Semoirs, Déchaumeurs…) pour les rejoindre.
CATEGORIES: dict[str, tuple[str, str]] = {
    "tracteur": ("Tracteur", ""),
    "telescopique agricole": ("Télescopique", ""),
    "telescopique rotatif": ("Télescopique", "Rotatif"),
    "telescopique electrique": ("Télescopique", "Électrique"),
    "chargeur articule": ("Chargeur", "Chargeur articulé"),
    "chargeur de cour (hoftrac)": ("Chargeur", "Chargeur de cour"),
    "chargeur sur pneus": ("Chargeur", "Chargeur sur pneus"),
    "mini-chargeuse": ("Chargeur", "Mini-chargeuse"),
    "chargeuse de betteraves": ("Récolte", "Chargeuse de betteraves"),
    "semoir": ("Semoir", ""),
    "semoir monograine": ("Semoir", "Monograine"),
    "planteuse": ("Planteuse", ""),
    "dechaumeur": ("Déchaumeur", ""),
    "herse rotative": ("Travail du sol", "Herse rotative"),
    "charrue": ("Charrue", ""),
    "cultivateur": ("Travail du sol", "Cultivateur"),
    "preparation du sol": ("Travail du sol", "Préparation du sol"),
    "decompacteur": ("Travail du sol", "Décompacteur"),
    "strip-till": ("Travail du sol", "Strip-till"),
    "broyeur": ("Broyeur", ""),
    "bineuse": ("Bineuse", ""),
    "pulverisateur": ("Pulvérisateur", ""),
    "pulverisateur traine": ("Pulvérisateur", "Traîné"),
    "pulverisateur automoteur": ("Pulvérisateur", "Automoteur"),
    "epandeur d'engrais": ("Épandeur", "Épandeur d'engrais"),
    "epandeur a fumier": ("Épandeur", "Épandeur à fumier"),
    "tonne a lisier": ("Épandeur", "Tonne à lisier"),
    "materiel d'epandage lisier": ("Épandeur", "Matériel d'épandage de lisier"),
    "gestion des effluents": ("Épandeur", "Gestion des effluents"),
    "benne / remorque": ("Transport", "Benne / remorque"),
    "betaillere": ("Transport", "Bétaillère"),
    "melangeuse": (ELEVAGE, "Mélangeuse"),
    "melangeuse automotrice": (ELEVAGE, "Mélangeuse automotrice"),
    "desileuse": (ELEVAGE, "Désileuse"),
    "alimentation automatisee": (ELEVAGE, "Alimentation automatisée"),
    "alimentation": (ELEVAGE, "Alimentation"),
    "elevage des veaux": (ELEVAGE, "Élevage des veaux"),
    "confort animal": (ELEVAGE, "Confort animal"),
    "pâturage": (ELEVAGE, "Pâturage"),
    "paturage": (ELEVAGE, "Pâturage"),
    "autochargeuse": ("Fenaison", "Autochargeuse"),
    "materiel prairie": ("Fenaison", "Matériel prairie"),
    "moissonneuse-batteuse": ("Moissonneuse", ""),
    "arracheuse betteraves (automotrice)": ("Récolte", "Arracheuse automotrice"),
    "arracheuse automotrice": ("Récolte", "Arracheuse automotrice"),
    "porteur automoteur": ("Autre", "Porteur automoteur"),
}

COLONNES = ["Catégorie", "Marque", "Modèle"]
_EN_COURS = re.compile(r"aujourd|pr[ée]sent|actuel|en cours", re.I)


@dataclass
class Bilan:
    lignes: int = 0
    converties: int = 0
    ecartees: dict[str, list[str]] = field(default_factory=dict)  # raison → « marque modèle »
    marques_ignorees: Counter = field(default_factory=Counter)
    categories_inconnues: Counter = field(default_factory=Counter)
    a_verifier: list[str] = field(default_factory=list)
    sans_puissance: int = 0
    sans_annee: int = 0

    def resume(self) -> str:
        lignes = [
            f"{self.lignes} lignes lues, {self.converties} fiches converties.",
        ]
        for raison, noms in self.ecartees.items():
            lignes.append(f"Écartées ({raison}) : {len(noms)}")
        if self.marques_ignorees:
            detail = ", ".join(f"{m} ({n})" for m, n in sorted(self.marques_ignorees.items()))
            lignes.append(f"Ignorées, marque déjà collectée par le scraper : {detail}")
        if self.categories_inconnues:
            detail = ", ".join(f"{c} ({n})" for c, n in self.categories_inconnues.items())
            lignes.append(f"Catégories sans correspondance (rangées dans « Autre ») : {detail}")
        lignes.append(f"Sans puissance exploitable : {self.sans_puissance} ; sans année : {self.sans_annee}")
        lignes.append(f"Valeurs marquées « à vérifier » dans le tableau : {len(self.a_verifier)}")
        return "\n".join(lignes)

    def markdown(self) -> str:
        out = ["# Conversion du tableau CSV", "", "```", self.resume(), "```", ""]
        for raison, noms in self.ecartees.items():
            out += [f"## Écartées : {raison} ({len(noms)})", ""] + [f"- {n}" for n in noms] + [""]
        if self.a_verifier:
            out += [f"## Valeurs « à vérifier » dans le tableau ({len(self.a_verifier)})", ""]
            out += [f"- {n}" for n in self.a_verifier] + [""]
        return "\n".join(out)


def _cle(texte: str) -> str:
    return sans_accents(texte or "").lower().strip()


def _vide(valeur: str) -> bool:
    v = (valeur or "").strip()
    return not v or v in {"—", "-", "–"} or v.lower().startswith(("— ", "à vérifier"))


def _puissance(valeur: str) -> tuple[str, str] | None:
    """(libellé de spec, valeur) ou None. « Tracteur env. 80 ch » = puissance requise."""
    v = (valeur or "").strip()
    if _vide(v) or "lectrique" in v.lower():
        return None
    requise = v.lower().startswith("tracteur")
    sans_kw = re.sub(r"\(\s*\d+\s*kW\s*\)", "", v, flags=re.I)  # « 626 (460 kW) » → 626
    nombres = re.findall(r"\d+", sans_kw)
    if not nombres:
        return None
    texte = f"{nombres[0]}-{nombres[1]} ch" if requise and len(nombres) >= 2 else f"{nombres[0]} ch"
    return ("Puissance tracteur requise (ch)" if requise else "Puissance (ch)"), texte


def _annees(valeur: str) -> tuple[str, str, str]:
    """(année de début, année de fin, statut) à partir de « 2013 – 2021 » ou « 2015 – aujourd'hui »."""
    annees = re.findall(r"\b(?:19|20)\d{2}\b", valeur or "")
    if not annees:
        return "", "", "active"
    debut = annees[0]
    if _EN_COURS.search(valeur) or len(annees) < 2:
        return debut, "", "active"
    fin = annees[-1]
    return debut, fin, "discontinued" if int(fin) < date.today().year else "active"


def depuis_csv(chemin: str, garder_marques_scrapees: bool = False) -> tuple[list[FicheBrute], Bilan]:
    from .sources import MARQUES, NOMS_MARQUES

    deja = {_cle(info["nom"]): info["nom"] for info in MARQUES.values()}
    bilan = Bilan()
    fiches: list[FicheBrute] = []
    source = f"fichier:{Path(chemin).name}"

    with open(chemin, encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f)
        manquantes = [c for c in COLONNES if c not in (lecteur.fieldnames or [])]
        if manquantes:
            raise ValueError(f"Colonnes absentes du CSV : {', '.join(manquantes)}")

        for ligne in lecteur:
            bilan.lignes += 1
            categorie_brute = (ligne.get("Catégorie") or "").strip()
            brut = (ligne.get("Marque") or "").strip()
            # Le tableau écrit déjà les marques correctement (« Deutz-Fahr ») : on ne les
            # recompose pas, sauf si le scraper a un nom officiel pour elles.
            marque = NOMS_MARQUES.get(brut.lower(), brut)
            modele = (ligne.get("Modèle") or "").strip()
            etiquette = f"{marque} {modele} ({categorie_brute})"
            if not marque or not modele:
                bilan.ecartees.setdefault("ligne sans marque ou sans modèle", []).append(etiquette)
                continue

            cle_cat = _cle(categorie_brute)
            if cle_cat in CATEGORIES_ECARTEES:
                bilan.ecartees.setdefault(f"non agricole, {CATEGORIES_ECARTEES[cle_cat]}", []).append(etiquette)
                continue
            if not garder_marques_scrapees and _cle(marque) in deja:
                bilan.marques_ignorees[marque] += 1
                continue

            if cle_cat in CATEGORIES:
                categorie, sous = CATEGORIES[cle_cat]
            else:
                categorie, sous = "Autre", categorie_brute
                bilan.categories_inconnues[categorie_brute] += 1

            specs: dict[str, str] = {}
            puissance = _puissance(ligne.get("Puissance (ch)") or "")
            if puissance:
                specs[puissance[0]] = puissance[1]
            else:
                bilan.sans_puissance += 1

            annees_txt = (ligne.get("Années de production") or "").strip()
            debut, fin, statut = _annees(annees_txt)
            if annees_txt and not _vide(annees_txt):
                specs["annee"] = annees_txt
            else:
                bilan.sans_annee += 1

            for libelle, colonne in (("Moteur", "Moteur"), ("Transmission", "Transmission / système")):
                v = (ligne.get(colonne) or "").strip()
                if not _vide(v):
                    specs[libelle] = v

            for colonne in ("Puissance (ch)", "Années de production"):
                if "vérifier" in (ligne.get(colonne) or "").lower():
                    bilan.a_verifier.append(f"{etiquette} : {colonne} = {ligne[colonne].strip()}")

            description = (ligne.get("Caractéristiques clés") or "").strip()
            remarque = (ligne.get("Lien avec la Belgique / remarque") or "").strip()
            if remarque:
                description = f"{description}. {remarque}" if description else remarque

            fiches.append(FicheBrute(
                marque=marque,
                nom=modele,
                categorie=categorie,
                sous_categorie=sous,
                specs=specs,
                description=description[:500],
                source_url=source,
                methode="CRAWL_HTML",
                statut=statut,
                annee_debut=debut,
                annee_fin=fin,
            ))
            bilan.converties += 1
    return fiches, bilan
