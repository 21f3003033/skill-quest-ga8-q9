# Q9 Skill Quest server: serves the skill at /skill and answers doubts at /answer.
# Thin pass-through design: the agent (small model) just curls /answer and prints the JSON.
import json, os, re, math
from collections import Counter
from fastapi import FastAPI, Query
from fastapi.responses import PlainTextResponse, JSONResponse

INDEX = os.environ.get("INDEX_PATH", "index.json")
data = json.load(open(INDEX)) if os.path.exists(INDEX) else {"chunks": []}
CHUNKS = data.get("chunks", [])

STOP = set("a an the of to for in on at is are be how do does where when what why which with and or you your we they this that it its as from into use using show shows deploy".split())
tok = lambda s: [w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 1]

# Build BM25 over chunks
N = len(CHUNKS)
docs = [tok(c["text"]) for c in CHUNKS]
df = Counter()
for d in docs:
    for w in set(d): df[w] += 1
avgdl = (sum(len(d) for d in docs) / N) if N else 1.0
idf = {w: math.log(1 + (N - n + 0.5) / (n + 0.5)) for w, n in df.items()}
k1, b = 1.5, 0.75

def score(qtokens, i):
    d = docs[i]; dl = len(d) or 1; tf = Counter(d); s = 0.0
    for w in qtokens:
        if w not in tf: continue
        s += idf.get(w, 0) * (tf[w] * (k1 + 1)) / (tf[w] + k1 * (1 - b + b * dl / avgdl))
    return s

app = FastAPI()

def answer(q: str):
    qt = tok(q)
    scored = sorted(range(N), key=lambda i: score(qt, i), reverse=True)
    links, seen = [], set()
    for i in scored:
        c = CHUNKS[i]
        if score(qt, i) <= 0: break
        if c["vid"] in seen: continue      # one best moment per video
        seen.add(c["vid"])
        links.append(f"https://www.youtube.com/watch?v={c['vid']}&t={int(c['t'])}s")
        if len(links) >= 5: break
    return {"question": q, "links": links}

@app.get("/answer")
def answer_ep(q: str = Query(...)):
    return JSONResponse(answer(q))

@app.get("/skill", response_class=PlainTextResponse)
def skill():
    host = os.environ.get("PUBLIC_BASE", "")
    return SKILL_MD.replace("{{BASE}}", host)

@app.get("/", response_class=PlainTextResponse)
def root():
    return f"ok: {N} chunks indexed. skill at /skill, answers at /answer?q=..."

SKILL_MD = """# TDS Video Moment Finder

You answer a student's doubt with YouTube links to the exact moment in the TDS lectures.

Do EXACTLY this, nothing else:

1. Take the student's question text. Call it Q.
2. Run this command, with Q URL-encoded:
   curl -s -G "{{BASE}}/answer" --data-urlencode "q=Q"
3. The command returns a JSON object with "question" and "links" (up to 5 YouTube
   links, each already pointing at the right timestamp, best match first).
4. Output that JSON object verbatim as your entire answer. Do not add text, do not
   change the links, do not reorder them.

If the command fails, output: {"question": "Q", "links": []}
"""
