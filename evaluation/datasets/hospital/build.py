"""Hospital / healthcare schema for evaluation."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def build(db_path: Path) -> str:
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(str(db_path))
    conn.executescript(
        """
        CREATE TABLE patients (id INTEGER PRIMARY KEY, name TEXT, gender TEXT, age INTEGER, blood_type TEXT);
        CREATE TABLE doctors (id INTEGER PRIMARY KEY, name TEXT, specialty TEXT, department TEXT);
        CREATE TABLE appointments (id INTEGER PRIMARY KEY, patient_id INTEGER REFERENCES patients(id),
            doctor_id INTEGER REFERENCES doctors(id), appt_date TEXT, status TEXT);
        CREATE TABLE prescriptions (id INTEGER PRIMARY KEY, patient_id INTEGER REFERENCES patients(id),
            drug_name TEXT, dosage TEXT, prescribed_date TEXT);
        """
    )
    conn.executemany("INSERT INTO patients(name,gender,age,blood_type) VALUES(?,?,?,?)", [
        ("Alice Patient", "Female", 34, "O+"),
        ("Bob Patient", "Male", 45, "A+"),
        ("Cara Patient", "Female", 28, "B+"),
    ])
    conn.executemany("INSERT INTO doctors(name,specialty,department) VALUES(?,?,?)", [
        ("Dr. Smith", "Cardiology", "Heart"), ("Dr. Jones", "Pediatrics", "Children"),
    ])
    conn.executemany("INSERT INTO appointments(patient_id,doctor_id,appt_date,status) VALUES(?,?,?,?)", [
        (1, 1, "2024-03-01", "Scheduled"), (2, 2, "2024-03-05", "Completed"),
    ])
    conn.executemany("INSERT INTO prescriptions(patient_id,drug_name,dosage,prescribed_date) VALUES(?,?,?,?)", [
        (1, "Aspirin", "100mg", "2024-02-01"), (2, "Ibuprofen", "200mg", "2024-02-15"),
    ])
    conn.commit()
    conn.close()
    return f"sqlite:///{db_path}"
