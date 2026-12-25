from pathlib import Path
import json,hashlib
root=Path(__file__).resolve().parent
def read(n):return (root/n).read_text(encoding="utf8")
for n,h in json.loads(read("manifest.json")).items():
 assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h,n
groups={}
for s,num in [("dev",69),("test",161),("smoke",10)]:
 a,b=[[json.loads(l) for l in read(d+"/"+s+".jsonl").splitlines()] for d in ("datasets","keys")]
 groups[s]={x["id"] for x in a}
 assert len(a)==len(b)==len(groups[s])==num and groups[s]=={x["id"] for x in b}
 assert all("facts" not in x and all(t in x["source"] for t in x["protected_terms"]) for x in a)
 assert all(len(x["facts"])>=2 for x in b)
assert groups["smoke"]<=groups["dev"] and groups["dev"].isdisjoint(groups["test"])
for n in [250,500,750,1000,1500,2000,3000]:
 p=json.loads(read(f"profiles/V{n}.json"))
 c,w=map(set,[p["known_characters"],p["known_words"]])
 assert len(c)==n and len(w)==2*n and all(set(t)<=c for t in w)
print("OK: 230 samples, smoke subset, keys, profiles, checksums")
