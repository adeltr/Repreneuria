"""Environnement Alembic : l'URL vient de la configuration ou de DATABASE_URL."""

from alembic import context

from repreneuria.coeur.bdd import Base, creer_moteur
from repreneuria.coeur.modeles import tables as tables_modeles  # noqa: F401
from repreneuria.coeur.organisation import tables  # noqa: F401  (déclare les tables)

url = context.config.get_main_option("sqlalchemy.url")
moteur = creer_moteur(url)
with moteur.connect() as connexion:
    context.configure(connection=connexion, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
moteur.dispose()
