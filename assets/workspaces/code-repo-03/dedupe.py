class Dedupe:
 def __init__(self): self.seen={}
 def accept(self,user,event_id,now):
  key=event_id
  if key in self.seen and now-self.seen[key] <= 60: return False
  self.seen[key]=now; return True
