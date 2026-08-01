def merge(base, env):
    out=dict(base)
    for key,value in env.items():
        parts=key.lower().split('__')
        out[parts[0]]={parts[-1]: bool(value) if value.lower() in ('true','false') else value}
    return out
