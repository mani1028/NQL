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
        combined = {}
        for p in self.plugins:
            syns = p.get_synonyms()
            for k, v in syns.items():
                if k not in combined:
                    combined[k] = []
                combined[k].extend(v)
        return combined
