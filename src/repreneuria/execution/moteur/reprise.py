"""Points de reprise de LangGraph dans PostgreSQL.

Le module officiel impose `psycopg`, sous LGPL, que la règle 12 exclut. Seul le dernier point
de chaque exécution est gardé : l'historique est déjà dans `execution_etape`.
"""

from collections.abc import Iterator, Sequence
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
)
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from sqlalchemy import select

from repreneuria.execution.moteur.contexte import COURANT, Contexte
from repreneuria.execution.tables import PointReprise


class PointsDeReprise(BaseCheckpointSaver[int]):
    """Garde le point en mémoire pendant l'exécution.

    LangGraph sauvegarde depuis plusieurs fils ; une session de base n'en supporte qu'un. Le
    lanceur lit donc le point avant (`charger`) et l'écrit après (`enregistrer`), dans la même
    transaction que les traces et les actions.
    """

    def __init__(self) -> None:
        # Liste fermée : aucun type Python arbitraire n'est recréé depuis la base.
        super().__init__(serde=JsonPlusSerializer(allowed_msgpack_modules=[]))

    # --- base

    def charger(self, contexte: Contexte) -> None:
        ligne = self._ligne(contexte)
        contexte.point = (
            self.serde.loads_typed((ligne.format, ligne.contenu)) if ligne is not None else None
        )

    def enregistrer(self, contexte: Contexte) -> None:
        if contexte.point is None:
            return
        genre, octets = self.serde.dumps_typed(contexte.point)
        ligne = self._ligne(contexte)
        if ligne is None:
            ligne = PointReprise(
                entreprise_id=contexte.entreprise_id, execution_id=contexte.execution_id
            )
            contexte.session.add(ligne)
        ligne.format, ligne.contenu = genre, octets
        contexte.session.flush()

    def effacer(self, contexte: Contexte) -> None:
        if (ligne := self._ligne(contexte)) is not None:
            contexte.session.delete(ligne)

    @staticmethod
    def _ligne(contexte: Contexte) -> PointReprise | None:
        requete = select(PointReprise).where(
            PointReprise.entreprise_id == contexte.entreprise_id,
            PointReprise.execution_id == contexte.execution_id,
        )
        return contexte.session.scalars(requete).one_or_none()

    # --- interface de LangGraph, en mémoire

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        c = COURANT.get()
        with c.verrou:
            if c.point is None:
                return None
            point = c.point["point"]
            return CheckpointTuple(
                config={
                    "configurable": {
                        "thread_id": config["configurable"]["thread_id"],
                        "checkpoint_ns": "",
                        "checkpoint_id": point["id"],
                    }
                },
                checkpoint=point,
                metadata=c.point["meta"],
                parent_config=None,
                pending_writes=[(t, canal, v) for t, _, canal, v in c.point["ecritures"]],
            )

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        point = self.get_tuple(config) if config else None
        return iter([point] if point else [])

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        c = COURANT.get()
        with c.verrou:
            en_avance = c.ecritures.pop(checkpoint["id"], [])
            c.point = {"point": checkpoint, "meta": dict(metadata), "ecritures": en_avance}
        return {
            "configurable": {
                "thread_id": config["configurable"]["thread_id"],
                "checkpoint_ns": "",
                "checkpoint_id": checkpoint["id"],
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        c = COURANT.get()
        identifiant = str(config["configurable"].get("checkpoint_id"))
        with c.verrou:
            if c.point is not None and c.point["point"]["id"] == identifiant:
                ecritures = c.point["ecritures"]
            else:
                # Écrites par un autre fil avant leur point : gardées jusqu'à son arrivée.
                ecritures = c.ecritures.setdefault(identifiant, [])
            for rang, (canal, valeur) in enumerate(writes):
                cle = (task_id, WRITES_IDX_MAP.get(canal, rang))
                deja = next((e for e in ecritures if (e[0], e[1]) == cle), None)
                if deja is None:
                    ecritures.append([*cle, canal, valeur])
                elif cle[1] < 0:
                    deja[2:] = [canal, valeur]

    def delete_thread(self, thread_id: str) -> None:
        c = COURANT.get()
        with c.verrou:
            c.point = None
