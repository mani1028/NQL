with open('nql/models.py', 'r') as f:
    content = f.read()

content = content.replace('error: Optional[str] = None\n    session_id: str', 'error: Optional[str] = None\n    session_id: str\n    clarification: Optional[dict] = None')

with open('nql/models.py', 'w') as f:
    f.write(content)

