from typing import List, Any
from nql.plugins import NQLPlugin, SchoolERPPlugin, HRMSPlugin, InventoryPlugin, HospitalPlugin

class PluginRegistry:
    def __init__(self):
        self.matchers = []
        self.validators = []

    def register_matcher(self, plugin):
        self.matchers.append(plugin)

    def register_validator(self, validator_func):
        self.validators.append(validator_func)

    def run_validators(self, sql: str, plan: Any) -> List[str]:
        errors = []
        for v in self.validators:
            res = v(sql, plan)
            if res:
                errors.extend(res)
        return errors

registry = PluginRegistry()
