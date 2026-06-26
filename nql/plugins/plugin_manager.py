from typing import List, Dict, Any

class Plugin:
    def get_synonyms(self) -> Dict[str, List[str]]:
        return {}
        
    def get_custom_resolvers(self) -> List[Any]:
        return []

class PluginManager:
    def __init__(self):
        self.plugins: List[Plugin] = []
        
    def register(self, plugin: Plugin):
        self.plugins.append(plugin)
        
    def get_all_synonyms(self) -> Dict[str, List[str]]:
        combined: Dict[str, List[str]] = {}
        for p in self.plugins:
            # Support both the Plugin API (get_synonyms) and the NQLPlugin
            # dataclass-style API (.synonyms attribute).
            if hasattr(p, "get_synonyms") and callable(getattr(p, "get_synonyms")):
                syns = p.get_synonyms() or {}
            else:
                syns = getattr(p, "synonyms", {}) or {}
            for k, v in syns.items():
                combined.setdefault(k, [])
                combined[k].extend(v)
        return combined
