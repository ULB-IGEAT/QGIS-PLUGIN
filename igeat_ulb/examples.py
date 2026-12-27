"""Load exact example data converted from gravitr 0.9 R datasets."""
from pathlib import Path
from qgis.core import QgsProject, QgsVectorLayer, QgsMarkerSymbol, QgsFillSymbol, QgsProviderRegistry

EXAMPLE_PATH = Path(__file__).parent / "data" / "examples.gpkg"
LAYERS = {
    "supply": "Crèches — offre (GravitR)",
    "demand": "Enfants — demande (GravitR)",
    "ratio_map": "Secteurs statistiques — ratio local (GravitR)",
}


def existing_examples(project=None):
    project = project or QgsProject.instance()
    found = {}
    for layer in project.mapLayers().values():
        key = layer.customProperty("igeat_ulb/example", "")
        if key in LAYERS and layer.isValid() and layer.providerType() == "ogr":
            uri = QgsProviderRegistry.instance().decodeUri("ogr", layer.source())
            if (uri.get("layerName") == key and uri.get("path")
                    and Path(uri["path"]).resolve() == EXAMPLE_PATH.resolve()):
                found[key] = layer
    return found


def example_parameters(layers):
    if not {"supply", "demand"}.issubset(layers):
        return {}
    return {"SUPPLY":layers["supply"], "SUPPLY_FIELD":"supply", "SUPPLY_ID":"example_id",
            "DEMAND":layers["demand"], "DEMAND_FIELD":"demand", "DEMAND_ID":"id",
            "CRS":"EPSG:31370"}


def load_examples(project=None):
    project = project or QgsProject.instance()
    layers = existing_examples(project)
    pending = {}
    for key, name in LAYERS.items():
        if key in layers:
            continue
        layer = QgsVectorLayer(f"{EXAMPLE_PATH.as_posix()}|layername={key}", name, "ogr")
        if not layer.isValid():
            raise ValueError(f"Impossible d'ouvrir la couche d'exemple : {name}")
        layer.setCustomProperty("igeat_ulb/example", key)
        layer.setReadOnly(True)
        if key == "supply":
            layer.renderer().setSymbol(QgsMarkerSymbol.createSimple({
                "name":"circle", "color":"#b44245", "outline_color":"#ffffff", "outline_width":"0.18", "size":"2.8"}))
        elif key == "demand":
            layer.renderer().setSymbol(QgsMarkerSymbol.createSimple({
                "name":"circle", "color":"#365c8c", "outline_color":"#ffffff", "outline_width":"0.12", "size":"2.1"}))
        else:
            layer.renderer().setSymbol(QgsFillSymbol.createSimple({
                "color":"#e6e9ef", "outline_color":"#8991a5", "outline_width":"0.15"}))
        pending[key] = layer
    if pending:
        root = project.layerTreeRoot()
        group = root.findGroup("GravitR — exemple des crèches")
        if group is None:
            group = root.insertGroup(0, "GravitR — exemple des crèches")
        for key in ("ratio_map","demand","supply"):
            if key in pending:
                layer = pending[key]
                project.addMapLayer(layer, False)
                group.insertLayer(0, layer)
                layers[key] = layer
    return layers
