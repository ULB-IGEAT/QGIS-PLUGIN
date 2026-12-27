from pathlib import Path
from qgis.PyQt.QtGui import QIcon
from qgis.core import QgsProcessingProvider
from .algorithm import AllocationAlgorithm


class GravitRProvider(QgsProcessingProvider):
    def id(self):
        return "igeat_ulb"

    def name(self):
        return "IGEAT-ULB"

    def icon(self):
        return QIcon(str(Path(__file__).with_name("logo_igeat.png")))

    def loadAlgorithms(self):
        self.addAlgorithm(AllocationAlgorithm())
