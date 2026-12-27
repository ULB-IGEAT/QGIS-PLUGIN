"""Native QGIS Processing interface for the GravitR engine."""
from dataclasses import dataclass
from pathlib import Path
import math
from time import perf_counter
import numpy as np
from qgis.PyQt.QtCore import QVariant
from qgis.PyQt.QtGui import QIcon
from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsFeature, QgsFeatureSink, QgsField,
    QgsFields, QgsProcessing, QgsProcessingAlgorithm, QgsProcessingException,
    QgsProcessingOutputNumber, QgsProcessingOutputString,
    QgsProcessingParameterBoolean, QgsProcessingParameterCrs,
    QgsProcessingParameterDefinition, QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFeatureSource, QgsProcessingParameterField,
    QgsProcessingParameterFile, QgsProcessingParameterNumber,
    QgsVariantUtils, QgsWkbTypes,
)
from .engine import Cancelled, check_cancel, distance_matrix, gravity, validate_size
from .matrix_io import read_matrix
from .symbology import apply_demand_style, apply_supply_style, register_postprocessor
from .results import organize_results


@dataclass
class PointRecord:
    feature: QgsFeature
    ident: str
    weight: float
    xy: tuple


def read_points(source, value_field, id_field, transform, feedback):
    records, used = [], set()
    for feature in source.getFeatures():
        check_cancel(feedback.isCanceled)
        fid = feature.id()
        value = feature[value_field]
        if QgsVariantUtils.isNull(value):
            raise ValueError(f"{source.sourceName()} — entité {fid} : poids NULL.")
        try:
            weight = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{source.sourceName()} — entité {fid} : poids non numérique.") from None
        if not math.isfinite(weight) or weight < 0:
            raise ValueError(f"{source.sourceName()} — entité {fid} : poids négatif ou non fini.")
        raw_id = feature[id_field] if id_field else fid
        if QgsVariantUtils.isNull(raw_id) or not str(raw_id).strip():
            raise ValueError(f"{source.sourceName()} — entité {fid} : identifiant vide.")
        ident = str(raw_id)
        if ident in used:
            raise ValueError(f"{source.sourceName()} : identifiant dupliqué : {ident}.")
        used.add(ident)
        geom = feature.geometry()
        if geom.isNull() or geom.isEmpty() or geom.isMultipart():
            raise ValueError(f"{source.sourceName()} — entité {fid} : un point simple non vide est requis.")
        p = geom.asPoint()
        if transform is not None:
            p = transform.transform(p)
        if not math.isfinite(p.x()) or not math.isfinite(p.y()):
            raise ValueError(f"{source.sourceName()} — entité {fid} : coordonnées non finies.")
        records.append(PointRecord(feature, ident, weight, (p.x(), p.y())))
    if not records:
        raise ValueError(f"{source.sourceName()} : aucune entité.")
    return records


def result_fields(original):
    fields = QgsFields(original)
    specs = [("gr_id", QVariant.String), ("gr_target", QVariant.Double),
             ("gr_flow", QVariant.Double), ("gr_gap", QVariant.Double),
             ("gr_mean_m", QVariant.Double), ("gr_real_m", QVariant.Double)]
    used = {name.casefold() for name in fields.names()}
    for name, kind in specs:
        candidate = name
        i = 1
        while candidate.casefold() in used:
            suffix = str(i)
            candidate = name[:10-len(suffix)] + suffix
            i += 1
        used.add(candidate.casefold())
        fields.append(QgsField(candidate, kind))
    return fields


def write_points(sink, fields, records, target, flow, mean, real, feedback, start, span):
    idx = 0
    for pos, record in enumerate(records):
        check_cancel(feedback.isCanceled)
        if record.weight > 0:
            t, f, m, r = (float(arr[idx]) for arr in (target, flow, mean, real))
            idx += 1
        else:
            t = f = 0.0
            m = r = None
        feature = QgsFeature(fields)
        feature.setGeometry(record.feature.geometry())
        feature.setAttributes(record.feature.attributes() + [record.ident, t, f, f-t, m, r])
        if not sink.addFeature(feature, QgsFeatureSink.FastInsert):
            raise QgsProcessingException("Impossible d'écrire une entité de résultat.")
        if pos % 100 == 0:
            feedback.setProgress(start + span * (pos+1) / len(records))
    
    if not sink.flushBuffer():
        raise QgsProcessingException("Impossible de finaliser la sortie.")


class AllocationAlgorithm(QgsProcessingAlgorithm):
    def name(self):
        return "allocation"

    def displayName(self):
        return "Modèle gravitaire d'accessibilité"

    def group(self):
        return "Accessibilité spatiale"

    def groupId(self):
        return "accessibilite"

    def icon(self):
        return QIcon(str(Path(__file__).with_name("logo_gravitr.png")))

    def createInstance(self):
        return AllocationAlgorithm()

    def createCustomParametersWidget(self, parent=None):
        from .dialog import GravitRDialog
        return GravitRDialog(self, parent=parent)

    def shortHelpString(self):
        return (
            "<p>Portage du modèle gravitaire de GravitR 0.9 (IGEAT-ULB), "
            "avec ajustement de Furness. Choisissez deux couches de points et leurs champs numériques.</p>"
            "<p><b>Distances</b> : euclidiennes dans un SCR projeté en mètres (Lambert 72 par défaut ; "
            "choisir un SCR adapté à la zone étudiée). La distance minimale remplace toute distance inférieure. "
            "Une matrice CSV externe peut être fournie dans les paramètres avancés.</p>"
            "<p><b>Équilibrage</b> : par défaut, le code R est suivi, avec priorité finale à la demande. "
            "Si les totaux diffèrent, les deux marges ne peuvent pas être satisfaites. "
            "L'option de mise à l'échelle de l'offre rend les totaux identiques, sans modifier la couche d'origine.</p>"
            "<p><b>Sorties</b> : couches de points et attributs d'origine, enrichis de gr_id (identifiant), "
            "gr_target (marge ciblée), gr_flow (flux total), gr_gap (flux moins cible), "
            "gr_mean_m (distance moyenne au sens du code R, divisée par la cible), "
            "gr_real_m (distance moyenne pondérée par les flux effectivement alloués). "
            "Les points de poids nul sont conservés sans distance moyenne.</p>"
            "<p>Les résultats sont placés dans un nouveau groupe : offre en cercles rouges proportionnels à la capacité du modèle, au-dessus de la demande en cercles proportionnels et Viridis inversée (distance faible jaune, élevée mauve, jusqu’à cinq quantiles).</p>"
            "<p>Le journal indique la convergence et l'écart de marge. La table des flux n'est pas créée par défaut ; on peut la générer en choisissant une sortie. "
            "Le modèle utilise au maximum 5 millions de couples actifs. "
            "Aucune donnée n'est envoyée à un service externe.</p>"
            '<p><a href="https://github.com/ULB-IGEAT/gravitr">Code source et documentation GravitR</a></p>'
        )

    def initAlgorithm(self, config=None):
        def add(parameter, help_text=None, advanced=False):
            if help_text:
                parameter.setHelp(help_text)
            if advanced:
                parameter.setFlags(parameter.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
            self.addParameter(parameter)

        point = [QgsProcessing.TypeVectorPoint]
        add(QgsProcessingParameterFeatureSource("SUPPLY", "Offre — couche de points", point))
        add(QgsProcessingParameterField("SUPPLY_FIELD", "Offre — champ de capacité",
              parentLayerParameterName="SUPPLY", type=QgsProcessingParameterField.Numeric))
        add(QgsProcessingParameterFeatureSource("DEMAND", "Demande — couche de points", point))
        add(QgsProcessingParameterField("DEMAND_FIELD", "Demande — champ de population / besoin",
              parentLayerParameterName="DEMAND", type=QgsProcessingParameterField.Numeric))
        add(QgsProcessingParameterCrs("CRS", "SCR du calcul des distances (mètres)", "EPSG:31370"),
            "Choisir un système projeté adapté à la région. Les géométries de sortie gardent le SCR d'origine.")
        add(QgsProcessingParameterNumber("MIN_DIST", "Distance minimale (m)",
            QgsProcessingParameterNumber.Double, 400.0, False, 0.000001))
        add(QgsProcessingParameterNumber("POWER", "Puissance de la distance",
            QgsProcessingParameterNumber.Double, 2.0, False, 0.0))
        add(QgsProcessingParameterBoolean("BALANCE", "Mettre l'offre à l'échelle du total de la demande", False),
            "Option ajoutée au modèle R : multiplie toutes les capacités par demande totale / offre totale.")
        add(QgsProcessingParameterField("SUPPLY_ID", "Identifiant unique de l'offre",
            parentLayerParameterName="SUPPLY", optional=True), "Par défaut : identifiant interne QGIS.", True)
        add(QgsProcessingParameterField("DEMAND_ID", "Identifiant unique de la demande",
            parentLayerParameterName="DEMAND", optional=True), "Par défaut : identifiant interne QGIS.", True)
        add(QgsProcessingParameterFile("MATRIX", "Matrice des distances externe (CSV)", extension="csv", optional=True),
            "CSV long UTF-8 : supply_id,demand_id,distance_m. Un couple par ligne, distance en mètres. "
            "Chaque couple actif doit exister. Indiquer les champs d'identifiants appropriés.", True)
        add(QgsProcessingParameterNumber("MAX_ITER", "Nombre maximal d'itérations",
            QgsProcessingParameterNumber.Integer, 100, False, 1, 100000), advanced=True)
        for key, label, default in [("DELTA", "Seuil d'écart de marge (delta)", .001),
                                    ("MIN_IMPROVEMENT", "Amélioration relative minimale", .0001)]:
            p = QgsProcessingParameterNumber(key, label, QgsProcessingParameterNumber.Double, default, False, 0)
            p.setMetadata({"widget_wrapper": {"decimals": 8}})
            add(p, advanced=True)
        add(QgsProcessingParameterFeatureSink("OUT_DEMAND", "Résultats — demande et distance moyenne",
                                               QgsProcessing.TypeVectorPoint))
        add(QgsProcessingParameterFeatureSink("OUT_SUPPLY", "Résultats — offre",
                                               QgsProcessing.TypeVectorPoint))
        add(QgsProcessingParameterFeatureSink("OUT_FLOWS", "Table des flux (facultative)",
            QgsProcessing.TypeVector, optional=True, createByDefault=False),
            "Un enregistrement par couple actif : identifiants, distance, flux, distance pondérée. "
            "Non générée par défaut ; choisir une sortie temporaire ou un fichier pour l'activer.")
        for key, label in [("ITERATIONS", "Itérations"), ("DELTA_ROW", "Écart total de marge d'offre"),
                           ("SUPPLY_TOTAL", "Offre totale d'origine"), ("DEMAND_TOTAL", "Demande totale"),
                           ("SUPPLY_TARGET_TOTAL", "Offre totale ciblée")]:
            self.addOutput(QgsProcessingOutputNumber(key, label))
        self.addOutput(QgsProcessingOutputString("CONVERGED", "Convergence (oui/non)"))
        self.addOutput(QgsProcessingOutputString("STOP_REASON", "Motif de l'arrêt"))

    def processAlgorithm(self, parameters, context, feedback):
        self._output_layers = {}
        self._styles = []
        try:
            return self._run(parameters, context, feedback)
        except Cancelled:
            feedback.pushWarning("Calcul annulé ; si l'écriture avait commencé, des sorties peuvent être incomplètes.")
            return {}
        except (ValueError, OSError, ArithmeticError) as exc:
            raise QgsProcessingException(str(exc)) from exc

    def _run(self, p, context, feedback):
        supply = self.parameterAsSource(p, "SUPPLY", context)
        demand = self.parameterAsSource(p, "DEMAND", context)
        if supply is None or demand is None:
            raise QgsProcessingException("Deux couches de points valides sont requises.")
        csv_path = self.parameterAsFile(p, "MATRIX", context)
        crs = self.parameterAsCrs(p, "CRS", context)
        if not csv_path and (not crs.isValid() or crs.type() != Qgis.CrsType.Projected
                            or crs.mapUnits() != Qgis.DistanceUnit.Meters):
            raise ValueError("Le SCR de calcul doit être projeté et exprimé en mètres.")
        sources = []
        feedback.setProgressText("Lecture des couches…")
        for source, code in ((supply, "SUPPLY"), (demand, "DEMAND")):
            if QgsWkbTypes.geometryType(source.wkbType()) != QgsWkbTypes.PointGeometry:
                raise ValueError("Les deux entrées doivent être des couches de points.")
            if not source.sourceCrs().isValid():
                raise ValueError(f"{source.sourceName()} : SCR absent ou invalide.")
            value_field = self.parameterAsString(p, code + "_FIELD", context)
            id_field = self.parameterAsString(p, code + "_ID", context)
            if source.fields().lookupField(value_field) < 0 or (id_field and source.fields().lookupField(id_field) < 0):
                raise ValueError(f"{source.sourceName()} : champ introuvable.")
            transform = None if csv_path else QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext())
            sources.append(read_points(source, value_field, id_field, transform, feedback))
        s_records, d_records = sources
        s_active = [r for r in s_records if r.weight > 0]
        d_active = [r for r in d_records if r.weight > 0]
        validate_size(len(s_active), len(d_active))
        if len(s_active) != len(s_records) or len(d_active) != len(d_records):
            feedback.pushInfo("Poids nuls exclus de Furness : "
                f"{len(s_records)-len(s_active)} offre, {len(d_records)-len(d_active)} demande. "
                "Points conservés en sortie avec flux nul et distance NULL.")
        s_ids, d_ids = [r.ident for r in s_active], [r.ident for r in d_active]
        s = np.array([r.weight for r in s_active])
        d = np.array([r.weight for r in d_active])
        s_total, d_total = float(s.sum()), float(d.sum())
        balance = self.parameterAsBool(p, "BALANCE", context)
        delta = self.parameterAsDouble(p, "DELTA", context)
        feedback.pushInfo(f"Offre totale : {s_total:.12g} | Demande totale : {d_total:.12g}")
        if balance:
            feedback.pushInfo(f"Offre mise à l'échelle par le facteur {d_total/s_total:.12g}.")
        elif abs(s_total-d_total) > delta:
            feedback.pushWarning("Les marges totales sont différentes. Les deux contraintes sont incompatibles ; "
                "le modèle R impose la demande en dernier. Les résultats d'offre sont à interpréter avec gr_gap.")
        feedback.setProgressText("Construction de la matrice des distances…")
        minimum = self.parameterAsDouble(p, "MIN_DIST", context)
        if csv_path:
            dist = read_matrix(csv_path, s_ids, d_ids, minimum, feedback.isCanceled,
                               lambda fraction: feedback.setProgress(5+35*fraction))
        else:
            dist = distance_matrix([r.xy for r in s_active], [r.xy for r in d_active],
                                   minimum, feedback.isCanceled,
                                   lambda fraction: feedback.setProgress(5+35*fraction))
        feedback.setProgressText("Ajustement de Furness…")
        max_iter = self.parameterAsInt(p, "MAX_ITER", context)

        def iteration(n, residual):
            if n <= 10 or n % 10 == 0:
                feedback.pushInfo(f"Itération {n} | delta_row = {residual:.12g}")
            feedback.setProgress(40 + 40*n/max_iter)

        result = gravity(s, d, dist, self.parameterAsDouble(p, "POWER", context), max_iter, delta,
                         self.parameterAsDouble(p, "MIN_IMPROVEMENT", context), balance,
                         feedback.isCanceled, iteration)
        feedback.pushInfo(f"Arrêt : {result.stop_reason} | {result.iterations} itération(s) | "
                          f"delta_row = {result.delta_row:.12g}")
        if not result.converged:
            feedback.pushWarning("Convergence non atteinte. Les résultats sont fournis, mais les écarts "
                                 "de marges doivent être vérifiés avant interprétation.")
        check_cancel(feedback.isCanceled)
        feedback.setProgressText("Écriture des résultats…")
        feedback.setProgress(80)
        outputs = {}
        styles = []
        for role, src, records, target, flow, mean, real, start in [
            ("OUT_DEMAND", demand, d_records, result.demand_target, result.demand_allocated,
             result.demand_mean, result.demand_actual_mean, 80),
            ("OUT_SUPPLY", supply, s_records, result.supply_target, result.supply_allocated,
             result.supply_mean, result.supply_actual_mean, 86)
        ]:
            fields = result_fields(src.fields())
            if fields.names()[-6:] != ["gr_id", "gr_target", "gr_flow", "gr_gap", "gr_mean_m", "gr_real_m"]:
                feedback.pushInfo(f"{role} : champs ajoutés (noms adaptés) {fields.names()[-6:]}")
            sink, dest = self.parameterAsSink(p, role, context, fields, src.wkbType(), src.sourceCrs())
            if sink is None:
                raise QgsProcessingException("Impossible de créer la couche " + role)
            write_points(sink, fields, records, target, flow, mean, real, feedback, start, 6)
            outputs[role] = dest
            # Actual output field names, including any input-field collision suffix.
            styles.append((dest, fields.names()[-5],
                           fields.names()[-2] if role == "OUT_DEMAND" else None))
            del sink
        # QGIS omits a skipped optional output. Only write the table when
        # the user explicitly chooses a destination.
        if p.get("OUT_FLOWS"):
            flow_start = perf_counter()
            flow_count = len(s_ids) * len(d_ids)
            feedback.setProgressText(f"Écriture de la table des flux ({flow_count} lignes)…")
            feedback.pushInfo(f"Création de la table des flux : {flow_count} couples actifs.")
            fields = QgsFields()
            for name, t in [("supply_id", QVariant.String), ("demand_id", QVariant.String),
                            ("distance_m", QVariant.Double), ("flow", QVariant.Double), ("weighted_distance", QVariant.Double)]:
                fields.append(QgsField(name, t))
            sink, dest = self.parameterAsSink(p, "OUT_FLOWS", context, fields, QgsWkbTypes.NoGeometry)
            if sink is None:
                raise QgsProcessingException("Impossible de créer la table des flux.")
            # Batch provider writes: the standard example has 575,976 rows.
            batch = []
            for i, sid in enumerate(s_ids):
                for j, did in enumerate(d_ids):
                    if j % 256 == 0:
                        check_cancel(feedback.isCanceled)
                    val, cost = float(result.flows[i, j]), float(dist[i, j])
                    f = QgsFeature(fields)
                    f.setAttributes([sid, did, cost, val, val * cost])
                    batch.append(f)
                    if len(batch) >= 4096:
                        if not sink.addFeatures(batch, QgsFeatureSink.FastInsert):
                            raise QgsProcessingException("Impossible d'écrire la table des flux.")
                        batch.clear()
                feedback.setProgress(92+8*(i+1)/len(s_ids))
            if batch and not sink.addFeatures(batch, QgsFeatureSink.FastInsert):
                raise QgsProcessingException("Impossible d'écrire la table des flux.")
            if not sink.flushBuffer():
                raise QgsProcessingException("Impossible de finaliser la sortie.")
            outputs["OUT_FLOWS"] = dest
            del sink
            feedback.pushInfo(f"Table des flux créée en {perf_counter() - flow_start:.2f} s.")
        outputs.update(ITERATIONS=result.iterations, DELTA_ROW=result.delta_row,
                       SUPPLY_TOTAL=s_total, DEMAND_TOTAL=d_total,
                       SUPPLY_TARGET_TOTAL=float(result.supply_target.sum()),
                       CONVERGED="oui" if result.converged else "non", STOP_REASON=result.stop_reason)
        self._output_layers = {k: v for k, v in outputs.items()
                               if k in ("OUT_DEMAND", "OUT_SUPPLY", "OUT_FLOWS")}
        self._styles = styles
        feedback.setProgress(100)
        return outputs

    def postProcessAlgorithm(self, context, feedback):
        """Group loaded outputs and style on the QGIS context thread."""
        if feedback.isCanceled():
            return {}
        organize_results(context, getattr(self, "_output_layers", {}))
        for dest, weight, distance in getattr(self, "_styles", []):
            if context.willLoadLayerOnCompletion(dest):
                register_postprocessor(context, dest, weight, distance)
            else:
                # In-memory outputs from processing.run() also retain the renderer.
                layer = context.getMapLayer(dest)
                if layer is not None:
                    try:
                        if distance is None:
                            apply_supply_style(layer, weight)
                        else:
                            apply_demand_style(layer, weight, distance)
                    except Exception as exc:
                        feedback.pushWarning(f"Résultats calculés, mais symbologie non appliquée : {exc}")
        return {}
