"""Organize only the generated layers using QGIS's native results loader."""
BASE_GROUP = "Résultats GravitR"

# QGIS 3.x loads ascending sort keys, inserting each new node at position 0.
# Hence the bottom layer is loaded first, then demand and finally supply.
SORT_KEYS = {"OUT_FLOWS": 1, "OUT_DEMAND": 2, "OUT_SUPPLY": 3}


def organize_results(context, outputs):
    """Schedule each loaded output in a fresh dedicated results group.

    Leave existing layers and their visibility untouched. Respect the user's
    global Processing results-group setting if it is configured.
    """
    scheduled = [context.layerToLoadOnCompletionDetails(dest)
                 for role, dest in outputs.items()
                 if role in SORT_KEYS and context.willLoadLayerOnCompletion(dest)]
    projects = [details.project or context.project() for details in scheduled]
    occupied = {d.groupName for d in context.layersToLoadOnCompletion().values()
                if d.groupName}
    name = BASE_GROUP
    number = 2
    while name in occupied or any(p and p.layerTreeRoot().findGroup(name) for p in projects):
        name = f"{BASE_GROUP} ({number})"
        number += 1
    for role, dest in outputs.items():
        if role in SORT_KEYS and context.willLoadLayerOnCompletion(dest):
            details = context.layerToLoadOnCompletionDetails(dest)
            details.groupName = name
            details.layerSortKey = SORT_KEYS[role]
    return name if scheduled else None
