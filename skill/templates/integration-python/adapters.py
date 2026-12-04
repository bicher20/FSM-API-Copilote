"""LES DEUX SEULS ENDROITS À ADAPTER AU CODE DU CLIENT (le reste est générique).

Plan neutre (format interne de cette intégration) :
  {"assignments": [{"job_id", "resource_id", "start", "end"}],     # start/end : ISO 8601
   "unassigned":  [{"job_id", "reason"}],
   "kpis": {...summary Nomadia...}, "usage": {...}}
"""


def legacy_to_neutral(legacy_result):
    """Convertit le résultat de l'ANCIENNE planification en plan neutre — utilisé UNIQUEMENT pour comparer en
    mode shadow. Renvoyer None tant que ce n'est pas implémenté : la comparaison est alors ignorée (le reste
    du mode shadow fonctionne : KPIs Nomadia, latence, erreurs, crédits)."""
    # TODO(client) — exemple :
    # return {"assignments": [{"job_id": str(x.intervention_id), "resource_id": str(x.technicien_id),
    #                          "start": x.debut.isoformat(), "end": x.fin.isoformat()} for x in legacy_result],
    #         "unassigned": []}
    return None


def neutral_to_client(plan):
    """Convertit le plan Nomadia dans le format que le reste de l'application attend (mode 'on'). Par défaut,
    renvoie le plan neutre tel quel : À ADAPTER pour que les appelants existants n'aient rien à changer."""
    # TODO(client) — retourner exactement le type que renvoie l'ancienne logique.
    return plan
