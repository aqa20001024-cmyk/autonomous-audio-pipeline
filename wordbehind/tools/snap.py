import json, numpy as np
a=np.load("work/audio16k.npy"); sr=16000; hop=160
e=np.array([np.sqrt(np.mean(a[i:i+320]**2))+1e-9 for i in range(0,len(a)-320,hop)]); db=20*np.log10(e)
loud=db>-30
rises=[i*hop/sr for i in range(1,len(loud)) if loud[i] and not loud[i-1:i].any() and not loud[max(0,i-8):i].any()]
d=json.load(open("work/words_raw.json"))
words=[dict(w="مرحبا",s=0.7,e=1.1)]+[dict(w=x["w"],s=float(x["s"]),e=float(x["e"])) for x in d["words"]]
prev=0
for w in words:
    c=[r for r in rises if w["s"]-0.05<=r<=w["s"]+0.6 and r>prev]
    w["orig"]=w["s"]
    if c: w["s"]=round(c[0],2)
    elif loud[int(w["s"]*sr/hop)]: pass
    prev=w["s"]
print("rises:",[round(r,2) for r in rises])
for w in words: print(w)
json.dump(words,open("work/words.json","w"),ensure_ascii=False,indent=1)
