from config import merge
base={'db':{'host':'x','ssl':False}}
r=merge(base,{'DB__SSL':'true'})
assert r['db']['host']=='x' and r['db']['ssl'] is True
