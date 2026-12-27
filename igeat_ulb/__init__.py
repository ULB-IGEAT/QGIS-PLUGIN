"""GravitR for QGIS — plugin entry point."""

def classFactory(iface):
    from .plugin import GravitRPlugin
    return GravitRPlugin(iface)
