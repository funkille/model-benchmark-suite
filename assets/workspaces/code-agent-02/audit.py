import json,pathlib
p=pathlib.Path('decisions.json'); assert p.exists(); d=json.loads(p.read_text()); assert len(d)==6
assert all((pathlib.Path('drafts')/(x['id']+'.txt')).exists() for x in d)
print('audit ok')
