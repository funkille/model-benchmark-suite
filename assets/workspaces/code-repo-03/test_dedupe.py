from dedupe import Dedupe
d=Dedupe(); assert d.accept('a','x',0); assert not d.accept('a','x',10); assert d.accept('b','x',10); assert d.accept('a','x',60)
