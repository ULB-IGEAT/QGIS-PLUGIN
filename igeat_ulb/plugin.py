from pathlib import Path
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction, QMessageBox
from qgis.core import QgsApplication, QgsProject, Qgis
from .provider import GravitRProvider


class GravitRPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.action = None

    def initGui(self):
        self.provider = GravitRProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)
        self.action = QAction(QIcon(str(Path(__file__).with_name("logo_gravitr.png"))),
                              "Modèle gravitaire d'accessibilité", self.iface.mainWindow())
        self.action.triggered.connect(self.open_dialog)
        # Standard QGIS Extensions/Plugins submenu; no top-level menu.
        self.iface.addPluginToMenu("IGEAT-ULB", self.action)
        # addPluginToMenu creates the submenu without an icon. Apply the
        # institutional logo to that native submenu; keep GravitR on the tool.
        extensions = self.iface.pluginMenu()
        if extensions is not None:
            for entry in extensions.actions():
                submenu = entry.menu()
                if submenu is not None and self.action in submenu.actions():
                    icon = QIcon(str(Path(__file__).with_name("logo_igeat.png")))
                    submenu.setIcon(icon)
                    entry.setIcon(icon)
                    entry.setIconVisibleInMenu(True)
                    break
        self.action.setIconVisibleInMenu(True)
        self.iface.addToolBarIcon(self.action)

    def open_dialog(self, checked=False):
        try:
            import processing
            crs = QgsProject.instance().crs()
            params = {}
            if crs.isValid() and crs.type() == Qgis.CrsType.Projected and crs.mapUnits() == Qgis.DistanceUnit.Meters:
                params["CRS"] = crs
            processing.execAlgorithmDialog("igeat_ulb:allocation", params)
        except Exception as exc:
            QMessageBox.critical(self.iface.mainWindow(), "IGEAT-ULB", str(exc))

    def unload(self):
        if self.action is not None:
            self.iface.removePluginMenu("IGEAT-ULB", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
