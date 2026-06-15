import re

with open('nql/engine.py', 'r') as f:
    content = f.read()

# Remove SchoolResolver
content = re.sub(r'class SchoolResolver:.*?return resolved\n', '', content, flags=re.DOTALL)

# Add imports
imports = """
from nql.schema.embeddings import SemanticEmbeddings
from nql.schema.profiler import DatabaseProfiler
from nql.query.projection_resolver import ProjectionResolver
from nql.query.ambiguity import AmbiguityClarifier
"""
content = content.replace('from sqlalchemy import text\n', 'from sqlalchemy import text\n' + imports)

# Remove school_resolver init
content = content.replace('self.school_resolver = SchoolResolver(self.executor)\n', """
        self.profiler = DatabaseProfiler(self.executor)
        self.embeddings = SemanticEmbeddings()
        self.projection_resolver = ProjectionResolver()
        self.clarifier = AmbiguityClarifier()
""")

# Modify _init_schema to include profiling and embeddings
old_init_schema = """        graph = RelationshipGraph(schema)
        matcher = SemanticMatcher(schema)"""
new_init_schema = """
        # Profile schema to extract sample values
        profile_data = self.profiler.profile(schema) if self.config.enable_profiler else {}
        
        # Initialize graph and matcher with profile data
        graph = RelationshipGraph(schema)
        matcher = SemanticMatcher(schema, data_profile=profile_data)
        
        # Build embeddings index for semantic search
        self.embeddings.index_schema(matcher.elements)
"""
content = content.replace(old_init_schema, new_init_schema)

# Modify ask to remove school_resolver logic and add ambiguity
# Find public_inst = ... to resolved_schools = ...
content = re.sub(r'# P2 SaaS Resolution.*?resolved_schools = self\.school_resolver\.resolve\(question, public_inst\["schema"\]\)', '', content, flags=re.DOTALL)
content = content.replace('if resolved_schools:\n            active_tenant_schema = resolved_schools[0][\'schema_hint\']', '')
content = content.replace('if resolved_schools: ctx.resolved_entities = resolved_schools', '')

# Remove "P2-V2: Inject Resolver matches back into pipeline"
content = re.sub(r'# P2-V2: Inject Resolver matches.*?# RC2-V2', '# RC2-V2', content, flags=re.DOTALL)

# Add ambiguity logic
ambiguity_insert = """
        # Phase C: Ambiguity Checking
        if matches:
            candidates = [(f"{m.table}.{m.column}" if m.type == "column" else m.table, m.score) for m in matches]
            clarification_options = self.clarifier.check_ambiguity(candidates)
            if clarification_options:
                return ChatResponse(
                    sql="", rows=[], confidence=0.0, columns=[], 
                    error=None, session_id=session_id,
                    clarification=self.clarifier.generate_clarification_response(working_q, clarification_options)
                )
"""
content = content.replace('if not matches and not ctx.last_table:', ambiguity_insert + '\n        if not matches and not ctx.last_table:')

with open('nql/engine.py', 'w') as f:
    f.write(content)

