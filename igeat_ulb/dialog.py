"""Standard QGIS Processing dialog with an integrated example loader."""
from qgis.PyQt.QtWidgets import QPushButton, QHBoxLayout, QWidget, QSizePolicy
from qgis.core import QgsApplication, Qgis
from qgis.utils import iface

from processing.gui.AlgorithmDialog import AlgorithmDialog
from .examples import load_examples, example_parameters


class GravitRDialog(AlgorithmDialog):
    def getParametersPanel(self, alg, parent):
        panel = super().getParametersPanel(alg, parent)
        # Insert a full-width button before the native scroll area, so it
        # remains visible even when the user expands or scrolls parameters.
        self.example_button = QPushButton(
            "Charger les données d’exemple — Crèches bruxelloises", panel
        )
        self.example_button.setObjectName("igeatLoadExamples")
        self.example_button.setIcon(QgsApplication.getThemeIcon("/mActionAddLayer.svg"))
        self.example_button.setMinimumHeight(44)
        self.example_button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        font = self.example_button.font()
        font.setBold(True)
        self.example_button.setFont(font)
        self.example_button.setToolTip(
            "Charge les points d’offre et de demande ainsi que les secteurs statistiques, "
            "puis présélectionne les champs d’exemple."
        )
        self.example_button.clicked.connect(self.load_example)
        container = QWidget(panel)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(self.example_button)
        panel_layout = panel.layout()
        if hasattr(panel_layout, "insertWidget"):
            panel_layout.insertWidget(0, container)
        else:
            panel.addExtraWidget(container)
        return panel

    def load_example(self):
        try:
            layers = load_examples()
            params = example_parameters(layers)
            # Do not keep a custom distance matrix from a previous input.
            params["MATRIX"] = ""
            self.setParameters(params)
            if iface is not None:
                iface.setActiveLayer(layers["demand"])
                iface.zoomToActiveLayer()
            self.messageBar().pushMessage(
                "GravitR", "Exemple chargé : les couches et les champs sont prêts.",
                level=Qgis.MessageLevel.Success, duration=5
            )
        except Exception as exc:
            self.messageBar().pushMessage(
                "GravitR", f"Impossible de charger l’exemple : {exc}",
                level=Qgis.MessageLevel.Critical
            )

    def blockAdditionalControlsWhileRunning(self):
        super().blockAdditionalControlsWhileRunning()
        self.example_button.setEnabled(False)

    def resetAdditionalGui(self):
        super().resetAdditionalGui()
        self.example_button.setEnabled(True)
