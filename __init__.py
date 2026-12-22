def classFactory(iface):
    from .geowork_plugin import GeoWorkToolsPlugin
    return GeoWorkToolsPlugin(iface)
