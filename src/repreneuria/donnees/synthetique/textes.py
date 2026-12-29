"""Documents, entretiens et questionnaire tirés de la vérité terrain, avec ses défauts.

Des gabarits, pas un modèle de langage : le résultat est reproductible, mais plus régulier
que de vrais documents.
"""

import random
from collections.abc import Mapping, Sequence

from repreneuria.donnees.synthetique.profil import Profil, TacheProfil

DUREE_PROCEDURE_COMMANDE = 8  # contradiction C1 : la vérité est de 19 minutes
DEVIS_PAR_JOUR_ANNONCES = 50  # contradiction C3 : la vérité est de 36

ANCIENNES_TACHES = (
    "Classer les bordereaux papier",
    "Envoyer les télécopies du matin",
    "Tenir le cahier des appels",
    "Remplir le registre des visites",
)
DIFFICULTES = (
    "Le plus pénible, c'est de ressaisir ce qui existe déjà ailleurs.",
    "On perd du temps à chercher la bonne version du fichier.",
    "Quand un collègue est absent, il faut deviner où il en était.",
    "Les demandes arrivent de partout : téléphone, courriel, couloir.",
    "Honnêtement, on fait au mieux, il n'y a pas vraiment de règle écrite.",
)
OUVERTURES = ("Alors,", "Eh bien,", "En gros,", "Disons que", "Pour faire simple,")


def _part_vague(part: float) -> str:
    seuils = (
        (0.12, "un petit peu de temps"),
        (0.22, "peut-être une demi-journée par semaine, un peu plus"),
        (0.32, "un quart de mon temps, à la louche"),
        (0.42, "un bon tiers de la semaine"),
        (0.56, "à peu près la moitié du temps"),
    )
    return next((texte for borne, texte in seuils if part <= borne), "la plus grande partie")


def _frequence_vague(frequence: int, effectif: int) -> str:
    par_jour = frequence / effectif / 225
    if par_jour >= 1.5:
        return f"{round(par_jour)} fois par jour environ"
    if par_jour >= 0.7:
        return "à peu près tous les jours"
    if par_jour >= 0.15:
        return "chaque semaine"
    if par_jour >= 0.035:
        return "tous les mois"
    return "quelques fois dans l'année"


def _minuscule(texte: str) -> str:
    return texte[0].lower() + texte[1:]


def procedures(profil: Profil) -> dict[str, str]:
    """Une procédure par processus écrit. La dernière étape manque quand il y en a plusieurs."""
    textes = {}
    ecrits = (c for c, (_, _, ecrit, _) in profil.processus.items() if ecrit)
    for numero, cle in enumerate(ecrits, start=1):
        nom = profil.processus[cle][0]
        etapes = [
            (role, tache)
            for role, taches in profil.taches.items()
            for tache in taches
            if tache[2] == cle
        ]
        lignes = []
        for i, (role, tache) in enumerate(etapes[:-1] or etapes, start=1):
            duree = ""
            if tache[0].startswith("Saisir les commandes"):
                duree = f" Durée prévue : {DUREE_PROCEDURE_COMMANDE} minutes par commande."
            lignes.append(f"{i}. **{tache[0]}** — {profil.roles[role].intitule}.{duree}")
        outils = ", ".join(profil.outils[o][0] for o in profil.outils_par_processus[cle])
        textes[f"procedures/PR-{numero:02d}-{cle}.md"] = (
            f"# Procédure PR-{numero:02d} — {nom}\n\n"
            f"Version 1, {2016 + numero}. Outils : {outils}.\n\n" + "\n".join(lignes) + "\n"
        )
    return textes


def organigramme(profil: Profil) -> str:
    """Périmé : quelques rattachements ont changé depuis (contradiction C2)."""
    superieurs = {
        cle: profil.ancien_organigramme.get(cle, role.superieur)
        for cle, role in profil.roles.items()
    }

    def branche(cle: str, niveau: int) -> list[str]:
        role = profil.roles[cle]
        lignes = [f"{'  ' * niveau}- {role.intitule} ({role.effectif})"]
        for enfant, parent in superieurs.items():
            if parent == cle:
                lignes += branche(enfant, niveau + 1)
        return lignes

    racine = next(cle for cle, parent in superieurs.items() if parent is None)
    corps = "\n".join(branche(racine, 0))
    return f"# Organigramme — mis à jour en {profil.date_organigramme}\n\n{corps}\n"


def fiches_de_poste(profil: Profil, alea: random.Random) -> dict[str, str]:
    """Chaque fiche oublie la dernière tâche du rôle et en garde une ancienne (C4)."""
    textes = {}
    for cle in profil.fiches_de_poste:
        role = profil.roles[cle]
        taches = [t[0] for t in profil.taches[cle][:-1]] + [alea.choice(ANCIENNES_TACHES)]
        superieur = profil.roles[role.superieur].intitule if role.superieur else "—"
        liste = "\n".join(f"- {t}" for t in taches)
        textes[f"fiches_de_poste/{cle}.md"] = (
            f"# Fiche de poste — {role.intitule}\n\n"
            f"Service : {profil.unites[role.unite][0]}. Rattachement : {superieur}. "
            f"Rédigée en {alea.randint(2015, 2020)}.\n\n## Missions\n\n{liste}\n"
        )
    return textes


def _reponse_tache(profil: Profil, cle: str, tache: TacheProfil, alea: random.Random) -> str:
    libelle, part, processus, _, frequence = tache
    outil = profil.outils[alea.choice(profil.outils_par_processus[processus])][0]
    combien = _frequence_vague(frequence, profil.roles[cle].effectif)
    if libelle.startswith("Chiffrer et rédiger les devis"):
        combien = f"on en sort bien {DEVIS_PAR_JOUR_ANNONCES} par jour à nous tous"
    return (
        f"Je dois {_minuscule(libelle)}, {combien}. Ça me prend {_part_vague(part)}. "
        f"Je fais ça avec : {outil}."
    )


def entretiens(profil: Profil, alea: random.Random) -> dict[str, str]:
    """Chacun raconte ses tâches à sa façon. Hors personnes clés, une tâche est oubliée."""
    textes = {}
    noms = iter(profil.noms)
    for cle, nombre in profil.entretiens.items():
        role = profil.roles[cle]
        for rang in range(1, nombre + 1):
            nom = next(noms)
            taches = list(profil.taches[cle])
            alea.shuffle(taches)
            if not role.cle and len(taches) > 2:
                taches.remove(min(taches, key=lambda t: t[1]))
            echanges = [
                "**Q :** Quel est votre rôle dans l'entreprise ?",
                f"**R :** {alea.choice(OUVERTURES)} je suis {nom}, {_minuscule(role.intitule)}, "
                f"{profil.unites[role.unite][0]}. Ça fait {alea.randint(2, 22)} ans.",
            ]
            for i, tache in enumerate(taches):
                question = "Que faites-vous au quotidien ?" if i == 0 else "Et ensuite ?"
                reponse = _reponse_tache(profil, cle, tache, alea)
                echanges += [f"**Q :** {question}", f"**R :** {reponse}"]
            echanges += [
                "**Q :** Qu'est-ce qui vous fait perdre du temps ?",
                f"**R :** {alea.choice(DIFFICULTES)}",
                "**Q :** Y a-t-il quelque chose que vous êtes seul à savoir faire ?",
                "**R :** Oui, à peu près tout ce que je viens de dire. Ce n'est écrit nulle part."
                if role.cle
                else "**R :** Non, les collègues savent le faire aussi.",
            ]
            corps = "\n\n".join(echanges)
            textes[f"{cle}-{rang}.md"] = f"# Entretien — {role.intitule}\n\n{corps}\n"
    return textes


def questionnaire(profil: Profil, alea: random.Random) -> list[list[str | int]]:
    """Réponses anonymes. Celles des commerciaux sont volontairement dispersées (C5)."""
    lignes: list[list[str | int]] = []
    for cle, role in profil.roles.items():
        bruit = 0.8 if cle == "commercial" else 0.12
        for repondant in range(1, max(1, round(role.effectif * 0.8)) + 1):
            poids = [t[1] * alea.lognormvariate(0, bruit) for t in profil.taches[cle]]
            for tache, part in zip(profil.taches[cle], en_centiemes(poids), strict=True):
                lignes.append([role.intitule, repondant, tache[0], part])
    return lignes


def en_centiemes(poids: Sequence[float]) -> list[int]:
    """Entiers dont la somme fait exactement 100."""
    total = sum(poids)
    exacts = [100 * p / total for p in poids]
    entiers = [int(x) for x in exacts]
    ordre = sorted(range(len(poids)), key=lambda i: entiers[i] - exacts[i])
    for i in ordre[: 100 - sum(entiers)]:
        entiers[i] += 1
    return entiers


def noms_fictifs(profil: Profil) -> Mapping[str, str]:
    """Nom de chaque personne entendue, par entretien : la pseudonymisation d'E4 s'y mesure."""
    cles = [f"{c}-{i}" for c, n in profil.entretiens.items() for i in range(1, n + 1)]
    return dict(zip(cles, profil.noms, strict=False))
