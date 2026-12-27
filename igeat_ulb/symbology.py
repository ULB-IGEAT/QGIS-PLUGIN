"""QGIS bivariate styling: true proportional symbol areas and Viridis distance."""
import math
import numpy as np
from qgis.PyQt import sip
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis, QgsClassificationQuantile, QgsDataDefinedSizeLegend,
    QgsFeatureRequest, QgsGraduatedSymbolRenderer, QgsGradientColorRamp, QgsGradientStop, QgsMarkerSymbol,
    QgsProcessingLayerPostProcessorInterface, QgsProperty, QgsRendererRange,
    QgsSizeScaleTransformer, QgsSingleSymbolRenderer, QgsStyle, QgsVariantUtils, QgsVectorLayer,
)

MAX_DIAMETER_MM = 9.0
SUPPLY_DIAMETER_MM = 5.0
SUPPLY_COLOR = "#d62728"
NUMBER_OF_CLASSES = 5


def _transformer(maximum, diameter=MAX_DIAMETER_MM):
    # Area scaling means diameter = 9 * sqrt(demand / maximum).
    # Null size of 4 mm keeps color legend swatches visible when the
    # renderer draws without a feature context. Real zero demand stays 0.
    return QgsSizeScaleTransformer(
        QgsSizeScaleTransformer.Area, 0.0, float(maximum),
        0.0, diameter, 4.0
    )


def _marker(color, weight_field=None, maximum=None, diameter=MAX_DIAMETER_MM):
    symbol = QgsMarkerSymbol.createSimple({
        "name": "circle", "color": color.name(),
        "outline_color": "#303a42", "outline_style": "solid",
        "outline_width": "0.10", "size": str(diameter),
    })
    symbol.setSizeUnit(Qgis.RenderUnit.Millimeters)
    if weight_field is not None:
        prop = QgsProperty.fromField(weight_field)
        prop.setTransformer(_transformer(maximum, diameter))
        symbol.setDataDefinedSize(prop)
    return symbol


def _nice_floor(value):
    exponent = math.floor(math.log10(value))
    power = 10.0 ** exponent
    if not power:  # protect subnormal numbers
        return value
    scale = value / power
    return (5 if scale >= 5 else 2 if scale >= 2 else 1) * power


def _legend_values(maximum):
    return sorted(set(_nice_floor(maximum * fraction) if maximum * fraction > 0 else maximum
                      for fraction in (0.10, 0.40, 1.0)))


def _distance_ranges(distances):
    """Approximate equal-frequency classes without splits inside tied values.

    Choose the feasible split nearest each target cumulative frequency:
    each returned class contains at least one distinct distance.
    """
    values, counts = np.unique(distances, return_counts=True)
    if len(values) <= 1:
        return values
    nclasses = min(NUMBER_OF_CLASSES, len(values))
    cumulative = np.cumsum(counts)[:-1]
    splits = sorted(set(int(np.argmin(np.abs(cumulative - counts.sum() * i / nclasses)))
                        for i in range(1, nclasses)))
    middles = [values[i] + (values[i + 1] - values[i]) / 2 for i in splits]
    return np.unique(np.array([values[0], *middles, values[-1]]))


def _distance_labels(breaks):
    if len(breaks) == 1:
        return [f"{breaks[0]:.10g} m"]
    min_gap = float(np.min(np.diff(breaks)))
    decimals = min(12, max(0, int(math.ceil(-math.log10(min_gap))) + 1))
    def fmt(x):
        return f"{x:,.{decimals}f}".replace(",", " ").replace(".", ",")
    # Standard legend interval labels. QGIS first matching range wins for ties.
    return [f"{fmt(a)} – {fmt(b)} m" for a, b in zip(breaks[:-1], breaks[1:])]


def apply_demand_style(layer, weight_field, distance_field):
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        raise ValueError("Couche de demande non valide.")
    fields = layer.fields()
    if weight_field not in fields.names() or distance_field not in fields.names():
        raise ValueError("Les champs de demande ou de distance font défaut.")
    # Read actual output values; works for file-based and temporary outputs,
    # including drivers' numeric precision and collisions with input fields.
    request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
    request.setSubsetOfAttributes([weight_field, distance_field], fields)
    weights, distances = [], []
    for feature in layer.getFeatures(request):
        w, d = feature[weight_field], feature[distance_field]
        if QgsVariantUtils.isNull(w) or QgsVariantUtils.isNull(d):
            continue
        w, d = float(w), float(d)
        if w > 0 and math.isfinite(w) and math.isfinite(d):
            weights.append(w)
            distances.append(d)
    if not weights:
        raise ValueError("Aucune demande positive avec une distance moyenne finie.")
    maximum = max(weights)
    breaks = _distance_ranges(np.asarray(distances, dtype=float))
    labels = _distance_labels(breaks)
    ramp = QgsStyle.defaultStyle().colorRamp("Viridis")
    if ramp is None:
        # Exact samples from QGIS 3.40's standard Viridis ramp at every
        # position used by one to five distance classes.
        ramp = QgsGradientColorRamp(
            QColor("#440154"), QColor("#fde725"), False,
            [QgsGradientStop(x, QColor(c)) for x, c in (
                (0.25, "#3b528b"), (1/3, "#31688e"), (0.5, "#21908d"),
                (2/3, "#35b779"), (0.75, "#5dc963")
            )]
        )
    ramp.invert()  # Low distance is yellow, high distance is purple.
    neutral = QColor("#a7adb3")
    source = _marker(neutral, weight_field, maximum)
    ranges = []
    count = len(labels)
    for i, label in enumerate(labels):
        color = ramp.color(i / (count - 1) if count > 1 else 0.5)
        lo, hi = float(breaks[i]), float(breaks[min(i+1, len(breaks)-1)])
        ranges.append(QgsRendererRange(lo, hi, _marker(color, weight_field, maximum), label))
    renderer = QgsGraduatedSymbolRenderer(distance_field, ranges)
    renderer.setSourceSymbol(source)
    renderer.setSourceColorRamp(ramp)
    renderer.setClassificationMethod(QgsClassificationQuantile())

    size_legend = QgsDataDefinedSizeLegend()
    size_legend.setLegendType(QgsDataDefinedSizeLegend.LegendSeparated)
    size_legend.setTitle("Demande — quantité")
    size_legend.setSymbol(_marker(neutral))
    size_legend.setSizeScaleTransformer(_transformer(maximum))
    size_legend.setClasses([
        QgsDataDefinedSizeLegend.SizeClass(v, f"{v:.10g}".replace(".", ","))
        for v in _legend_values(maximum)
    ])
    renderer.setDataDefinedSizeLegend(size_legend)

    # Draw larger circles first so smaller neighbouring points remain visible.
    renderer.setOrderBy(QgsFeatureRequest.OrderBy([
        QgsFeatureRequest.OrderByClause(weight_field, False)
    ]))
    renderer.setOrderByEnabled(True)
    layer.setRenderer(renderer)
    layer.setFieldAlias(fields.indexFromName(weight_field), "Demande")
    layer.setFieldAlias(fields.indexFromName(distance_field), "Distance moyenne (m)")
    layer.triggerRepaint()
    layer.emitStyleChanged()
    return renderer


def apply_supply_style(layer, weight_field):
    """Single red symbol; diameter proportional to sqrt(model supply)."""
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
        raise ValueError("Couche d'offre non valide.")
    fields = layer.fields()
    if weight_field not in fields.names():
        raise ValueError("Le champ de capacité de l'offre fait défaut.")
    request = QgsFeatureRequest().setFlags(QgsFeatureRequest.NoGeometry)
    request.setSubsetOfAttributes([weight_field], fields)
    maximum = 0.0
    for feature in layer.getFeatures(request):
        value = feature[weight_field]
        if not QgsVariantUtils.isNull(value):
            v = float(value)
            if math.isfinite(v):
                maximum = max(maximum, v)
    if maximum <= 0:
        raise ValueError("Aucune offre positive.")
    red = QColor(SUPPLY_COLOR)
    symbol = _marker(red, weight_field, maximum, SUPPLY_DIAMETER_MM)
    renderer = QgsSingleSymbolRenderer(symbol)
    size_legend = QgsDataDefinedSizeLegend()
    size_legend.setLegendType(QgsDataDefinedSizeLegend.LegendSeparated)
    size_legend.setTitle("Offre — capacité du modèle")
    size_legend.setSymbol(_marker(red, diameter=SUPPLY_DIAMETER_MM))
    size_legend.setSizeScaleTransformer(_transformer(maximum, SUPPLY_DIAMETER_MM))
    size_legend.setClasses([
        QgsDataDefinedSizeLegend.SizeClass(v, f"{v:.10g}".replace(".", ","))
        for v in _legend_values(maximum)
    ])
    renderer.setDataDefinedSizeLegend(size_legend)
    renderer.setOrderBy(QgsFeatureRequest.OrderBy([
        QgsFeatureRequest.OrderByClause(weight_field, False)
    ]))
    renderer.setOrderByEnabled(True)
    layer.setRenderer(renderer)
    layer.setFieldAlias(fields.indexFromName(weight_field), "Offre — capacité du modèle")
    layer.triggerRepaint()
    layer.emitStyleChanged()
    return renderer


class ResultStylePostProcessor(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, weight_field, distance_field=None):
        super().__init__()
        self.weight_field = weight_field
        self.distance_field = distance_field

    def postProcessLayer(self, layer, context, feedback):
        try:
            if self.distance_field is None:
                apply_supply_style(layer, self.weight_field)
                feedback.pushInfo("Légende automatique : cercles rouges proportionnels à l'offre.")
            else:
                apply_demand_style(layer, self.weight_field, self.distance_field)
                feedback.pushInfo("Légende automatique : cercles proportionnels à la demande ; "
                                  "distance moyenne (m), Viridis inversée, cinq quantiles au maximum.")
            project = context.project()
            if project:
                node = project.layerTreeRoot().findLayer(layer.id())
                if node:
                    node.setExpanded(True)
        except Exception as exc:
            feedback.pushWarning(f"Résultats calculés, mais symbologie non appliquée : {exc}")


# Keep Python subclasses alive across the C++ handoff; SIP ownership alone
# does not retain the Python virtual-method wrapper. Prune destroyed objects.
_live_processors = []


def register_postprocessor(context, destination, weight_field, distance_field=None):
    _live_processors[:] = [p for p in _live_processors if not sip.isdeleted(p)]
    processor = ResultStylePostProcessor(weight_field, distance_field)
    context.layerToLoadOnCompletionDetails(destination).setPostProcessor(processor)
    _live_processors.append(processor)
