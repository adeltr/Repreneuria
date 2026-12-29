"""Environnement Alembic : l'URL vient de la configuration ou de DATABASE_URL."""

from alembic import context

import repreneuria.tables  # noqa: F401
from repreneuria.coeur.bdd import Base, creer_moteur

url = context.config.get_main_option("sqlalchemy.url")
moteur = creer_moteur(url)
with moteur.connect() as connexion:
    context.configure(connection=connexion, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
moteur.dispose()
