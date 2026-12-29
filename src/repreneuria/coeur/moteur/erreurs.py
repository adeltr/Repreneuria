"""Erreurs explicites du moteur."""


class ErreurMoteur(ValueError):
    """Toute erreur de calcul ou de règle levée par le moteur."""


class ErreurFormule(ErreurMoteur):
    pass


class CycleDetecte(ErreurMoteur):
    pass


class ValeurManquante(ErreurMoteur):
    pass


class LevierNonValide(ErreurMoteur):
    """Invariant 4 : seul un levier validé par un humain entre dans une simulation."""
