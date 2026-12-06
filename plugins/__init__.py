"""Automatic plugin discovery for FileToLink."""
import importlib
import logging
import os
import pkgutil

log = logging.getLogger("filetolink.plugins")
LOADED_PLUGINS = []


def load_plugins(dispatcher):
    """Load every enabled module in this package that exposes a Router."""
    global LOADED_PLUGINS
    disabled = {
        item.strip().lower()
        for item in os.getenv("PLUGINS_DISABLED", "").split(",")
        if item.strip()
    }
    modules = sorted(
        item.name for item in pkgutil.iter_modules(__path__)
        if not item.name.startswith("_")
    )
    # Keep the fallback handler last; user plugins are loaded after built-ins.
    priority = {"core": 0, "menu": 1, "admin": 2, "files": 3, "uploads": 99}
    modules.sort(key=lambda name: (priority.get(name, 10), name))
    loaded = []
    for module_name in modules:
        if module_name.lower() in disabled:
            log.info("Plugin disabled: %s", module_name)
            continue
        try:
            module = importlib.import_module(f"{__name__}.{module_name}")
            plugin_router = getattr(module, "router", None)
            if plugin_router is None:
                log.warning("Skipping plugin without router: %s", module_name)
                continue
            dispatcher.include_router(plugin_router)
            loaded.append(getattr(module, "PLUGIN_NAME", module_name))
            log.info("Loaded plugin: %s", loaded[-1])
        except Exception:
            log.exception("Could not load plugin: %s", module_name)
    LOADED_PLUGINS = loaded
    return loaded
