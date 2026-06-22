from nql.engine import ERPBot
from nql.models import DatabaseSchema, TableSchema, ColumnSchema
from nql.query.entity_detector import detect_primary_entity
from nql.ml_planner import PROJECTION_WORDS, STOP_FILTER_VALUES

schema = DatabaseSchema(
    tables=[
        TableSchema(name="students", columns=[ColumnSchema(name="id", type="INT"), ColumnSchema(name="school_id", type="TEXT"), ColumnSchema(name="name", type="TEXT")]),
        TableSchema(name="pricing_plans", columns=[ColumnSchema(name="max_students", type="INT")]),
        TableSchema(name="directors", columns=[ColumnSchema(name="name", type="TEXT")])
    ]
)

print(detect_primary_entity("show students form ssc1234", schema))

