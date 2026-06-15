import json
import random
import os

def generate_school_benchmark(count=500):
    templates = [
        ("show all students", "SELECT students.* FROM students LIMIT 100"),
        ("show students names", "SELECT students.name FROM students LIMIT 100"),
        ("how many students", "SELECT COUNT(*) FROM students LIMIT 100"),
        ("students above 80 marks", "SELECT students.* FROM students WHERE students.marks > 80 LIMIT 100"),
        ("highest marks student", "SELECT students.* FROM students ORDER BY students.marks DESC LIMIT 1"),
        ("students with pending fees", "SELECT students.* FROM students JOIN fees ON students.id = fees.student_id WHERE fees.status = 'Pending' LIMIT 100"),
        ("average marks in class 10", "SELECT AVG(students.marks) FROM students WHERE students.class = '10' LIMIT 100"),
        ("show girls in section A", "SELECT students.* FROM students WHERE students.gender = 'Female' AND students.section = 'A' LIMIT 100")
    ]
    
    data = []
    for i in range(count):
        q, s = random.choice(templates)
        data.append({"question": q, "expected_sql": s})
        
    os.makedirs("benchmarks", exist_ok=True)
    with open("benchmarks/school_large.json", "w") as f:
        json.dump(data, f, indent=2)
    print(f"Generated {count} school queries in benchmarks/school_large.json")

if __name__ == "__main__":
    generate_school_benchmark(500)
