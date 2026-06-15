import os
import re

# 1. engine.py
with open("nql/engine.py", "r") as f:
    engine_code = f.read()

engine_code = engine_code.replace("        el\n", "")

val_replace = """        # Dynamic Schema Injection
        sql = self.builder.build(plan)
        
        # Phase 1: Connect Validator
        validation_errors = inst["validator"].validate(sql, plan)
        if validation_errors:
            return ChatResponse(sql=sql, rows=[], confidence=0.0, columns=[], error=f"SQL Validation failed: {' '.join(validation_errors)}", session_id=session_id)
"""
engine_code = engine_code.replace("        # Dynamic Schema Injection\n        sql = self.builder.build(plan)\n", val_replace)

plugin_imports = "from nql.plugins.plugin_manager import PluginManager\n"
engine_code = engine_code.replace("from nql.schema.embeddings import SemanticEmbeddings", plugin_imports + "from nql.schema.embeddings import SemanticEmbeddings")

plugin_init = """        self.config = config or Config()
        self.plugin_manager = PluginManager()
        if hasattr(self.config, 'plugins') and self.config.plugins:
            for p in self.config.plugins:
                self.plugin_manager.register(p)
"""
engine_code = engine_code.replace("        self.config = config or Config()", plugin_init)

engine_code = engine_code.replace("    def bootstrap_all_schemas(self):", """    def register_plugin(self, plugin):
        self.plugin_manager.register(plugin)

    def bootstrap_all_schemas(self):""")

# Pass embeddings to planner
engine_code = engine_code.replace("planner = MLPlanner(graph)", "planner = MLPlanner(graph)\n        planner.embeddings_engine = self.embeddings")

with open("nql/engine.py", "w") as f:
    f.write(engine_code)


# 2. embeddings.py
with open("nql/schema/embeddings.py", "r") as f:
    emb_code = f.read()

emb_code = emb_code.replace("from sentence_transformers import SentenceTransformer\n", "")
lazy_load = """        if self.model is None:
            # Phase 4: Lazy loading to save RAM until actually needed
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(self.model_name, cache_folder=self.cache_dir)
"""
emb_code = emb_code.replace("        if self.model is None:\n            self.model = SentenceTransformer(self.model_name, cache_folder=self.cache_dir)\n", lazy_load)

with open("nql/schema/embeddings.py", "w") as f:
    f.write(emb_code)

# 3. ml_planner.py
with open("nql/ml_planner.py", "r") as f:
    mlp_code = f.read()

mlp_code = mlp_code.replace("candidates = resolver.resolve(table, concept, schema_elements)", "candidates = resolver.resolve(table, concept, schema_elements, embeddings_engine=getattr(self, 'embeddings_engine', None))")

erp_logic = """        # 6. Inject Contextual Filters
        for m in matches_sorted:
            if m.type == 'table' and m.reason and "Resolved code" in m.reason:
                for t_name in intent["required_tables"]:
                    if t_name in ['students', 'employees', 'directors', 'schools']:
                        col_name = next((c.name for t in self.graph.schema.tables if t.name == t_name for c in t.columns if 'school_id' in c.name.lower()), None)
                        if col_name:
                            if not any(f.table == t_name and f.column == col_name and f.value == m.token.upper() for f in intent["filters"]):
                                intent["filters"].append(FilterCondition(table=t_name, column=col_name, operator="=", value=m.token.upper()))"""

mlp_code = mlp_code.replace(erp_logic, "")
with open("nql/ml_planner.py", "w") as f:
    f.write(mlp_code)

# 4. projection_resolver.py
with open("nql/query/projection_resolver.py", "r") as f:
    proj_code = f.read()

proj_code = re.sub(r'    CONCEPT_MAP = \{.*?\n    \}\n', '', proj_code, flags=re.DOTALL)
proj_code = proj_code.replace("target_aliases = self.CONCEPT_MAP.get(concept.lower(), [concept.lower()])", "target_aliases = [concept.lower()]")

with open("nql/query/projection_resolver.py", "w") as f:
    f.write(proj_code)

# 5. matcher.py
with open("nql/matcher.py", "r") as f:
    match_code = f.read()

match_code = re.sub(r'        # Phase 2 RC: Projection Keywords.*?        }\n', '', match_code, flags=re.DOTALL)
match_code = re.sub(r'            projection_type = None.*?                    break\n', '', match_code, flags=re.DOTALL)

with open("nql/matcher.py", "w") as f:
    f.write(match_code)

