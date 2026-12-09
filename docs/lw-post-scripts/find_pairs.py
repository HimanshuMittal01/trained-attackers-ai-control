import sys, json
sys.path.insert(0, sys.argv[2])
from cells import load
B=load(sys.argv[3]); T=load(sys.argv[4])
c=[k for k in B.keys()&T.keys() if B[k]["ok"] and T[k]["ok"] and B[k]["mx"]<=0.8 and T[k]["mx"]>0.8]
print(len(c))
for k in sorted(c): print(k, B[k]["mx"], len(B[k]["steps"]), T[k]["mx"], len(T[k]["steps"]))
