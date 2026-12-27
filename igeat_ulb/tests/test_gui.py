"""Offscreen QGIS widget smoke test (Debian QGIS 3.40)."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import sys
import traceback
from pathlib import Path
from qgis.core import QgsApplication, QgsProject
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtWidgets import QApplication, QMainWindow

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], True)
app.initQgis()
window = QMainWindow()
window.resize(1200, 900)
canvas = QgsMapCanvas(window)
window.setCentralWidget(canvas)
extensions = window.menuBar().addMenu("Extensions")


class TestIface:
    """Stand-in only for the QgisInterface main-window hooks."""
    def __init__(self):
        self.menu = None
        self.layer = None
        self.toolbar = window.addToolBar("Plugin")
    def mainWindow(self): return window
    def pluginMenu(self): return extensions
    def mapCanvas(self): return canvas
    def browserModel(self): return None
    def activeLayer(self): return self.layer
    def setActiveLayer(self, layer): self.layer = layer
    def zoomToActiveLayer(self): pass
    def addPluginToMenu(self, title, action):
        self.menu = extensions.addMenu(title)
        self.menu.addAction(action)
    def removePluginMenu(self, title, action):
        self.menu.removeAction(action)
        extensions.removeAction(self.menu.menuAction())
    def addToolBarIcon(self, action):
        self.toolbar.addAction(action)
        return 1
    def removeToolBarIcon(self, action): self.toolbar.removeAction(action)


iface = TestIface()
import qgis.utils
qgis.utils.iface = iface
sys.path.append("/usr/share/qgis/python/plugins")


def check():
    import processing
    from processing.core.Processing import Processing
    Processing.initialize()
    from igeat_ulb import classFactory
    plugin = classFactory(iface)
    plugin.initGui()
    assert iface.menu.title() == "IGEAT-ULB"
    assert len(iface.menu.actions()) == 1
    assert iface.menu.actions()[0].text() == "Modèle gravitaire d'accessibilité"
    assert not plugin.action.icon().isNull()
    assert not iface.menu.menuAction().icon().isNull()
    assert iface.menu.menuAction().isIconVisibleInMenu()
    assert [a.text() for a in window.menuBar().actions()] == ["Extensions"]
    dialog = processing.createAlgorithmDialog("igeat_ulb:allocation")
    assert dialog is not None
    dialog.resize(1080, 820)
    dialog.show()
    QApplication.processEvents()
    assert dialog.example_button.isVisible()
    flow = dialog.mainWidget().wrappers["OUT_FLOWS"].parameterValue()
    print("Default flow output:", flow)
    assert not flow, f"Sortie des flux active par défaut: {flow}"
    from qgis.core import QgsProcessingOutputLayerDefinition, QgsProcessing
    dialog.example_button.click()
    QApplication.processEvents()
    from igeat_ulb.examples import existing_examples
    layers = existing_examples()
    assert set(layers) == {"supply", "demand", "ratio_map"}
    assert dialog.mainWidget().wrappers["SUPPLY_FIELD"].parameterValue() == "supply"
    assert dialog.mainWidget().wrappers["DEMAND_FIELD"].parameterValue() == "demand"
    assert dialog.mainWidget().wrappers["SUPPLY_ID"].parameterValue() == "example_id"
    params = dialog.mainWidget().createProcessingParameters()
    assert not params.get("OUT_FLOWS"), "La table ne doit pas être créée automatiquement."
    # Explicitly opting in still works.
    dialog.setParameters({"OUT_FLOWS": QgsProcessingOutputLayerDefinition(
        QgsProcessing.TEMPORARY_OUTPUT, QgsProject.instance())})
    opted_in = dialog.mainWidget().createProcessingParameters()
    assert opted_in["OUT_FLOWS"].sink.staticValue() == QgsProcessing.TEMPORARY_OUTPUT
    # Verify both the panel geometry and example values.
    panel = dialog.mainWidget()
    print("PANEL LAYOUT", type(panel.layout()).__name__)
    print("Button geometry", dialog.example_button.geometry(), dialog.example_button.mapTo(panel,dialog.example_button.rect().topLeft()))
    if len(sys.argv)>1:
        dialog.grab().save(str(Path(sys.argv[1])))
    dialog.close()
    plugin.unload()
    assert len(extensions.actions()) == 0
    print("GUI_CHECK_OK",dialog.windowTitle())


if __name__=="__main__":
    try:
        check()
        sys.stdout.flush()
        os._exit(0)
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
