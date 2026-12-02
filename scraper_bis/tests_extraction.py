"""Tests de l'extraction (sans réseau ni base) : python -m scraper_bis.tests_extraction"""

from .ecriture import est_ancienne
from .extraction import dedoublonner, extraire, separer_variantes
from .modele import FicheBrute
from .unites import valeurs

CAS_UNITES = [
    ("180-320ch", "puissance", None, [180, 320]),
    ("90-175 kW / 120-240 Ch", "puissance", None, [120, 240]),
    ("107 kW / 150 ch", "puissance", None, [150]),
    ("129 kW", "puissance", None, [175.39]),
    ("3.00m - 4.00m - 5.00m", "longueur", None, [3, 4, 5]),
    ("2,9-3,5m", "longueur", None, [2.9, 3.5]),
    ("5357-5797 mm", "longueur", None, [5.357, 5.797]),
    ("13,6 t", "masse", None, [13600]),
    ("~8 tonnes", "masse", None, [8000]),
    ("jusqu'à 8800 kg", "masse", None, [8800]),
    ("3950", "masse", "kg", [3950]),
    ("121 (89)", "puissance", "ch", [121]),
    ("650 l à 1 730 l", "volume", None, [650, 1730]),
    ("8 m³", "longueur", None, []),
    ("110 l/min (load sensing)", "debit", None, [110]),
    ("6-12 km/h", "vitesse", None, [6, 12]),
    ("9'1\" (2.7 m)", "longueur", None, [2.7]),
]


def verifier_unites():
    for texte, dim, defaut, attendu in CAS_UNITES:
        obtenu = valeurs(texte, dim, defaut)
        assert [round(x, 2) for x in obtenu] == [round(x, 2) for x in attendu], (texte, obtenu, attendu)


def verifier_extraction():
    outil = extraire(FicheBrute(
        marque="Agrisem", nom="Rouleau T-Sem", categorie="déchaumeur", variante="Porté 3m",
        specs={"Largeur de travail": "3.00m", "Largeur de transport": "3.00m",
               "Puissance mini/maxi": "180-320ch", "Poids": "5220kg", "Type": "Porté fixe",
               "Attelage": "Cat. 3", "Nombre de disques": "17"},
    ))
    c = outil.champs
    assert c["largeurTravailMinM"] == 3 and c["largeurTravailMaxM"] == 3, c
    assert c["puissanceRequiseMinCh"] == 180 and c["puissanceRequiseMaxCh"] == 320, c
    assert c["poidsVideKg"] == 5220 and c["typeAttelage"] == "PORTE", c
    assert c["categorieAttelage"] == "3", c
    assert "Nombre de disques" in outil.non_reconnus

    tracteur = extraire(FicheBrute(
        marque="Fendt", nom="724 Vario", categorie="tracteur",
        specs={"Puissance max": "174 kW / 237 ch", "Moteur": "Deutz 6 cylindres Stage V",
               "Poids à vide": "7 820 kg", "Largeur": "2,55 m", "Vitesse max": "50 km/h"},
    ))
    t = tracteur.champs
    assert t["puissanceMoteurCh"] == 237 and t["normeAntipollution"] == "Stage V", t
    assert t["poidsVideKg"] == 7820 and t["largeurTransportM"] == 2.55 and t["vitesseMaxRouteKmh"] == 50, t
    assert "puissanceRequiseMinCh" not in t and "typeAttelage" not in t, t

    traine = extraire(FicheBrute(marque="Kuhn", nom="Optimer XL 600", categorie="déchaumeur", variante="Traîné 6m",
                                 specs={"Largeur de travail": "6 m"}))
    assert traine.champs["typeAttelage"] == "TRAINE", traine.champs

    ambigu = extraire(FicheBrute(marque="X", nom="Y", categorie="semoir", specs={"Poids": "8270kg - 9360kg"}))
    assert "poidsVideKg" not in ambigu.champs and ambigu.ecartes, ambigu

    fiches = separer_variantes(FicheBrute(
        marque="Agrisem", nom="Rouleau", categorie="déchaumeur", variante="Porté 4m | Porté 5m | Porté 6m",
        specs={"Largeur de travail": "4.00m - 5.00m - 6.00m", "Puissance mini/maxi": "200-300ch - 280-380ch - 350-450ch",
               "Largeur de transport": "3.00m"},
    ))
    assert [f.variante for f in fiches] == ["Porté 4m", "Porté 5m", "Porté 6m"]
    e = extraire(fiches[2]).champs
    assert e["largeurTravailMinM"] == 6 and e["puissanceRequiseMinCh"] == 350 and e["largeurTransportM"] == 3, e

    a = extraire(FicheBrute(marque="Agrisem", nom="Rouleau", gamme="Série 5", categorie="déchaumeur", specs={"Poids": "1 t"}))
    b = extraire(FicheBrute(marque="Agrisem", nom="Rouleau", gamme="Série 12", categorie="déchaumeur", specs={"Poids": "2 t"}))
    c = extraire(FicheBrute(marque="Agrisem", nom="Herse", categorie="déchaumeur", specs={}))
    d = extraire(FicheBrute(marque="Agrisem", nom="Herse", categorie="déchaumeur", specs={"Poids": "1 t"}))
    res, signales = dedoublonner([a, b, c, d])
    assert sorted(e.brute.nom for e in res) == ["Herse", "Série 12 Rouleau", "Série 5 Rouleau"], [e.brute.nom for e in res]
    assert len(signales) == 1 and next(e for e in res if e.brute.nom == "Herse").champs, signales

    # Formats vus sur kuhn.fr (collecte du 15/10)
    kuhn = extraire(FicheBrute(
        marque="Kuhn", nom="Venta 3030", categorie="Semis",
        specs={"Puissance maxi tracteur (kW/ch)": "44/60", "Puissance mini nécessaire (kW/ch)": "37/50",
               "Poids (kg) env (NSH)": "675", "Poids (kg) env (T)": "550", "Attelage": "Std 2",
               "Equipement hydraulique requis": "1 DE pour le troisième point hydraulique",
               "Poids total autorisé (kg)": "3500", "Largeur de coupe (pouces)": "120"},
    )).champs
    assert kuhn["puissanceRequiseMaxCh"] == 60 and kuhn["puissanceRequiseMinCh"] == 50, kuhn
    assert kuhn["poidsVideKg"] == 675 and kuhn["ptacKg"] == 3500, kuhn
    assert kuhn["categorieAttelage"] == "2" and kuhn["distributeursDERequis"] == 1, kuhn
    assert kuhn["largeurTravailMinM"] == 3.05, kuhn

    from .normalisation import famille
    assert famille("Travail du sol") == "TRAVAIL_DU_SOL" and famille("Paillage") == "ELEVAGE"
    assert famille("Protection des cultures") == "PROTECTION_CULTURES" and famille("Semis") == "SEMIS_PLANTATION"


def verifier_anciennes():
    def fiche(specs=None, annee_debut="", annee_fin=""):
        return FicheBrute("M", "n", "Tracteurs", specs if specs is not None else {},
                          annee_debut=annee_debut, annee_fin=annee_fin)

    # Une année seule
    assert est_ancienne(fiche({"annee": "1993"}))
    assert est_ancienne(fiche({"annee": 1999}))
    assert est_ancienne(fiche({"annee": "2009"}))
    assert not est_ancienne(fiche({"annee": "2010"}))
    assert not est_ancienne(fiche({"annee": "2023"}))
    # Une période : c'est la dernière année qui compte
    assert est_ancienne(fiche({"annee": "1989-1995"}))
    assert est_ancienne(fiche({"annee": "2005-2009"}))
    assert not est_ancienne(fiche({"annee": "2007-2012"}))
    assert not est_ancienne(fiche({"annee": "2009 – 2013"}))
    assert not est_ancienne(fiche({"annee": "de 2009 à 2013"}))
    assert not est_ancienne(fiche({"annee": "2009/2010"}))
    # Production en cours : jamais ancien, quelle que soit l'année de début
    assert not est_ancienne(fiche({"annee": "2005 – aujourd'hui"}))
    assert not est_ancienne(fiche({"annee": "2005 – aujourd\u2019hui"}))
    assert not est_ancienne(fiche({"annee": "1989 – aujourd'hui (selon modèle)"}))
    assert not est_ancienne(fiche({"annee": "2000 – aujourd'hui (versions successives)"}))
    assert not est_ancienne(fiche({"annee": "2003 - present"}))
    assert not est_ancienne(fiche({"annee": "2004 – en cours"}))
    assert est_ancienne(fiche({"annee": "2003 – 2008"}))
    # Fin de production
    assert est_ancienne(fiche(annee_fin="1998"))
    assert not est_ancienne(fiche(annee_fin="2015"))
    # Données contradictoires : la plus récente l'emporte
    assert not est_ancienne(fiche({"annee": "2012"}, annee_fin="1998"))
    # Pas d'année exploitable : jamais ancien
    assert not est_ancienne(fiche({"annee": "n/a"}))
    assert not est_ancienne(fiche({"annee": ""}))
    assert not est_ancienne(fiche({"annee": "21774 lbs"}))
    assert not est_ancienne(fiche())
    # Lancé avant 2010 mais encore au catalogue : reste du neuf.
    assert not est_ancienne(fiche(annee_debut="1995"))
    assert not est_ancienne(fiche({"annee": ""}, annee_debut="1995"))


def verifier_csv():
    import os
    import tempfile

    from .depuis_csv import depuis_csv

    entete = ("N°,Catégorie,Marque,Modèle,Puissance (ch),Années de production,Moteur,Transmission / système,"
              "Caractéristiques clés,Origine de la marque,Lien avec la Belgique / remarque\n")
    lignes = [
        "1,Tracteur,Deutz-Fahr,4070E,65,2015 – aujourd'hui,Moteur X,Mécanique,Simple,Allemagne,N°4 en Belgique",
        "2,Télescopique BTP,Merlo,TF 33,env. 100,2010 – aujourd'hui,,,Chantier,Italie,",
        "3,Robot de traite,Lely,Astronaut,Électrique,2015 – aujourd'hui,,,Traite,Pays-Bas,",
        "4,Tonne à lisier,Joskin,Modulo2,Tracteur env. 80 ch,2002 – aujourd'hui,,Pompe,5 000 L,Belgique,",
        "5,Arracheuse automotrice,Holmer,T4-30,env. 626 (460 kW),2013 – 2021,Mercedes,Auto,Trémie,Allemagne,",
        "6,Semoir,Amazone,ADP,—,— (à vérifier),,,Semoir,Allemagne,",
        "7,Truc inconnu,Joskin,Machin,env. 90 (à vérifier),—,,,,Belgique,",
    ]
    with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8-sig") as f:
        f.write(entete + "\n".join(lignes) + "\n")
        chemin = f.name
    try:
        fiches, bilan = depuis_csv(chemin)
        par_nom = {x.nom: x for x in fiches}
        # Non agricole écarté, marque déjà scrapée (Amazone) ignorée
        assert set(par_nom) == {"4070E", "Modulo2", "T4-30", "Machin"}, set(par_nom)
        assert sum(len(v) for v in bilan.ecartees.values()) == 2
        assert bilan.marques_ignorees["Amazone"] == 1
        # Marque gardée telle qu'écrite, puissance et années lues selon leur sens
        d = par_nom["4070E"]
        assert d.marque == "Deutz-Fahr" and d.categorie == "Tracteur"
        assert d.specs["Puissance (ch)"] == "65 ch" and d.annee_debut == "2015" and d.annee_fin == "" and d.statut == "active"
        assert "N°4 en Belgique" in d.description and "Belgique" not in " ".join(d.specs)
        # Outil : puissance REQUISE
        assert par_nom["Modulo2"].specs["Puissance tracteur requise (ch)"] == "80 ch"
        assert "Puissance (ch)" not in par_nom["Modulo2"].specs
        # Période terminée : fin de production et statut, kW entre parenthèses ignorés
        h = par_nom["T4-30"]
        assert h.specs["Puissance (ch)"] == "626 ch" and h.annee_fin == "2021" and h.statut == "discontinued"
        # Catégorie inconnue → Autre ; valeur « à vérifier » signalée
        assert par_nom["Machin"].categorie == "Autre" and "Truc inconnu" in bilan.categories_inconnues
        assert any("Machin" in x for x in bilan.a_verifier)
        # Avec garder_marques_scrapees, Amazone est importé
        assert "ADP" in {x.nom for x in depuis_csv(chemin, True)[0]}
    finally:
        os.unlink(chemin)


if __name__ == "__main__":
    verifier_unites()
    verifier_extraction()
    verifier_anciennes()
    verifier_csv()
    print("Tous les tests passent.")
