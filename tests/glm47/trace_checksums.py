import hashlib,struct,sys
for path in sys.argv[1:]:
 h={}
 for line in open(path):
  fields=line.split();kind=fields[0]
  if kind=='layer':key='layer_'+fields[1];v=float(fields[3])
  elif kind in ('hidden','logit'):key=kind;v=float(fields[2])
  else:continue
  h.setdefault(key,hashlib.sha256()).update(struct.pack('<f',v))
 for key,digest in h.items():print(path,key,digest.hexdigest())
