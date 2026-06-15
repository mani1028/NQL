from typing import List, Dict, Any

class NQLPlugin:
    def __init__(self, name: str, synonyms: Dict[str, List[str]], intents: Dict[str, Dict[str, Any]] = None):
        self.name = name
        self.synonyms = synonyms
        self.intents = intents or {}

class SchoolERPPlugin(NQLPlugin):
    def __init__(self):
        super().__init__(
            name="SchoolERP",
            synonyms={
                "student": ["pupil", "learner", "scholar", "kid", "child", "admitted", "enrolled", "freshman", "senior", "junior", "classmate"],
                "fee": ["fees", "payment", "dues", "tuition", "charge", "cost", "bill", "invoice", "receipt", "remittance", "subscription"],
                "attendance": ["presence", "absent", "present", "roll call", "on time", "late", "truant", "holiday", "leave"],
                "exam": ["test", "assessment", "marks", "score", "grade", "result", "performance", "paper", "midterm", "final", "quiz"],
                "teacher": ["staff", "faculty", "professor", "instructor", "class teacher", "mentor", "tutor", "principal", "dean", "headmaster", "director", "principal name"],
                "class": ["standard", "grade level", "section", "batch", "division", "classroom", "room", "floor"],
                "pending": ["unpaid", "due", "outstanding", "defaulter", "arrears", "not paid", "overdue", "late payment"],
                "paid": ["cleared", "settled", "completed", "done", "received", "credited", "full payment"],
                "active": ["currently studying", "on roll", "not left", "existing", "current", "active ones"],
                "transport": ["bus", "van", "route", "driver", "pickup", "drop"],
                "hostel": ["dorm", "room", "warden", "mess", "boarding"],
                "academic year": ["session", "year", "term", "semester", "period"],
                "school id": ["school code", "sid", "school_id", "schoolid"]
            },
            intents={
                "pending fees": {"column": "status", "operator": "=", "value": "Pending"},
                "paid fees": {"column": "status", "operator": "=", "value": "Paid"},
                "defaulters": {"column": "status", "operator": "=", "value": "Pending"},
                "unpaid dues": {"column": "status", "operator": "=", "value": "Pending"},
                "fee defaulters": {"column": "status", "operator": "=", "value": "Pending"},
                "girls": {"column": "gender", "operator": "=", "value": "Female"},
                "boys": {"column": "gender", "operator": "=", "value": "Male"},
                "active": {"column": "status", "operator": "=", "value": "active"}
            }
        )

class HRMSPlugin(NQLPlugin):
    def __init__(self):
        super().__init__(
            name="HRMS",
            synonyms={
                "employee": ["staff", "worker", "colleague", "personnel", "human resource", "hire", "labor", "executive", "manager"],
                "salary": ["pay", "wage", "compensation", "earnings", "package", "ctc", "take home", "stipend", "bonus"],
                "leave": ["time off", "vacation", "sick leave", "holiday", "absence", "pto", "casual leave", "medical leave"],
                "department": ["dept", "division", "unit", "team", "branch", "office", "function"],
                "payroll": ["payslip", "disbursement", "monthly pay", "remuneration"]
            }
        )

class InventoryPlugin(NQLPlugin):
    def __init__(self):
        super().__init__(
            name="Inventory",
            synonyms={
                "product": ["item", "goods", "merchandise", "sku", "article", "component", "part"],
                "warehouse": ["storage", "depot", "godown", "bin", "shelf", "facility"],
                "stock": ["inventory", "quantity", "on hand", "availability", "buffer"],
                "supplier": ["vendor", "merchant", "provider", "seller", "dealer"],
                "reorder level": ["threshold", "minimum quantity", "safety stock"]
            }
        )

class HospitalPlugin(NQLPlugin):
    def __init__(self):
        super().__init__(
            name="Hospital",
            synonyms={
                "patient": ["sick", "inmate", "case", "subject", "outpatient", "inpatient", "client", "admitted"],
                "doctor": ["physician", "surgeon", "medic", "consultant", "specialist", "md", "practitioner"],
                "appointment": ["visit", "checkup", "consultation", "booking", "slot", "schedule"]
            }
        )
