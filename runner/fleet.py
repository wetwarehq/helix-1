"""The research fleet: campaign turns in a loop, one commit per sealed page.

Each cycle declares a frontier (a function in a compartment), finds its exemplar by
Europe PMC query, runs runner/campaign.py for that frontier against the live wiki, then
commits what the turn sealed: one commit per page, with its receipt, signed RNA and the
page as the endpoint now serves it. The loop stops at the first of the three caps.

    OPENROUTER_API_KEY=... HELIX_EDITOR_SEED=... HELIX_READER_SEED=... \
      python3 runner/fleet.py --commits 1000 --budget 95 --hours 10
"""

import argparse
import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
H = {"Accept": "application/json", "User-Agent": "helix-0-fleet/1"}
PUSH = os.environ.get("HELIX_PUSH_URL", "origin")
WINDOWS = [(2023, 2026), (2019, 2022), (2015, 2018), (2010, 2014), (2004, 2009)]


def recent(round_):
    """Each round over the frontiers reads an older window, so the papers are new."""
    a, b = WINDOWS[(round_ - 1) % len(WINDOWS)]
    return f"OPEN_ACCESS:Y AND PUB_YEAR:[{a} TO {b}] AND SRC:MED AND HAS_FT:Y"

# frontier: function, compartment, the UniProt subcellular-location term a subject must
# carry, an optional UniProt keyword, how the distil prompt names the subject, and the
# Europe PMC query whose open papers the lanes read.
TOPICS = [
    ("sensory", "membrane", "membrane", "Receptor", "a cell-membrane receptor",
     'ABSTRACT:"receptor" AND ABSTRACT:"ligand binding"'),
    ("transport", "membrane", "membrane", "Transport", "a membrane transporter or channel",
     'ABSTRACT:"transporter" AND ABSTRACT:"substrate binding"'),
    ("gating", "membrane", "membrane", "Ion channel", "an ion channel",
     'ABSTRACT:"ion channel" AND ABSTRACT:"structure"'),
    ("adhesion", "membrane", "membrane", None, "a cell-surface adhesion protein",
     'ABSTRACT:"adhesion" AND ABSTRACT:"complex structure"'),
    ("immunity", "membrane", "membrane", None, "an immune cell-surface protein",
     'ABSTRACT:"immune receptor" AND ABSTRACT:"binding"'),
    ("signalling", "cytosol", "cytoplasm", "Kinase", "a cytoplasmic kinase",
     'ABSTRACT:"kinase" AND ABSTRACT:"inhibitor binding"'),
    ("scaffolding", "cytosol", "cytoplasm", None, "a cytoplasmic scaffold or adaptor protein",
     'ABSTRACT:"adaptor protein" AND ABSTRACT:"interaction"'),
    ("transcription", "nucleus", "nucleus", "DNA-binding", "a nuclear DNA-binding protein",
     'ABSTRACT:"transcription factor" AND ABSTRACT:"binding"'),
    ("repair", "nucleus", "nucleus", None, "a nuclear genome-maintenance protein",
     'ABSTRACT:"DNA repair" AND ABSTRACT:"complex"'),
    ("translation", "cytosol", "cytoplasm", "Ribonucleoprotein", "a translation-machinery protein",
     'ABSTRACT:"ribosome" AND ABSTRACT:"binding"'),
    ("motility", "cytoskeleton", "cytoskeleton", None, "a cytoskeletal or motor protein",
     'ABSTRACT:"motor protein" OR ABSTRACT:"actin binding"'),
    ("respiration", "mitochondrion", "mitochondrion", None, "a mitochondrial protein",
     'ABSTRACT:"mitochondrial" AND ABSTRACT:"complex structure"'),
    ("trafficking", "golgi", "golgi", None, "a secretory-pathway protein",
     'ABSTRACT:"vesicle" AND ABSTRACT:"coat protein"'),
    ("degradation", "lysosome", "lysosome", "Protease", "a lysosomal or proteolytic enzyme",
     'ABSTRACT:"protease" AND ABSTRACT:"substrate"'),
    ("folding", "endoplasmic-reticulum", "endoplasmic reticulum", "Chaperone", "an ER or chaperone protein",
     'ABSTRACT:"chaperone" AND ABSTRACT:"client binding"'),
    ("secretion", "extracellular", "secreted", None, "a secreted protein",
     'ABSTRACT:"secreted" AND ABSTRACT:"receptor binding"'),
    ("clotting", "extracellular", "secreted", None, "a plasma protein",
     'ABSTRACT:"coagulation" AND ABSTRACT:"binding"'),
    ("metabolism", "cytosol", "cytoplasm", "Oxidoreductase", "a metabolic enzyme",
     'ABSTRACT:"dehydrogenase" OR ABSTRACT:"oxidoreductase"'),
    ("sensing", "cilium", "cilium", None, "a ciliary protein",
     'ABSTRACT:"cilium" OR ABSTRACT:"ciliary"'),
    ("junction", "membrane", "cell junction", None, "a cell-junction protein",
     'ABSTRACT:"tight junction" OR ABSTRACT:"gap junction"'),
]


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=90) as r:
                return json.loads(r.read())
        except Exception:
            time.sleep(3 * (i + 1))
    return None


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=check)


def spent(key):
    req = urllib.request.Request("https://openrouter.ai/api/v1/key",
                                 headers={**H, "Authorization": "Bearer " + key})
    for i in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return float(json.loads(r.read())["data"]["usage"])
        except Exception:
            time.sleep(3 * (i + 1))
    return None


def exemplar(query, round_=1):
    """The most cited open paper the query returns, as the frontier's anchor."""
    q = urllib.parse.quote(f"({query}) AND {recent(round_)}")
    d = get(f"{EPMC}/search?query={q}&format=json&pageSize=100&resultType=core&sort=CITED%20desc")
    for r in (d or {}).get("resultList", {}).get("result", []):
        types = (r.get("pubTypeList") or {}).get("pubType") or []
        if r.get("pmcid") and r.get("isOpenAccess") == "Y" and "Retracted Publication" not in types:
            return r["pmid"]
    return None


def manifest(slug, topic, pmid, template):
    function, compartment, term, keyword, subject_is, _ = topic
    m = dict(template)
    m["id"] = slug
    m["frontier"] = {"function": function, "compartment": compartment, "exemplar": "pmid:" + pmid,
                     "locationTerm": term, "subjectIs": subject_is}
    if keyword:
        m["frontier"]["keyword"] = keyword
    m["lanes"] = [{"name": n, "case": f"case-{slug}-{i + 1}", "disciplines": ["molecular-biology", "statistics"],
                   "turns": 40, "sandboxSeconds": 600} for i, n in enumerate(("sense", "refute"))]
    return m


def commit_turn(slug, before, cap):
    """One commit per page the turn sealed, then one for the turn's traces."""
    d = ROOT / "campaigns" / slug
    made = 0
    for rec in sorted((d / "receipts").glob("*.json")):
        if str(rec.relative_to(ROOT)) in before or made >= cap:
            continue
        r = json.loads(rec.read_text())
        page = r["page"]
        snap = d / "pages" / (page.replace(":", "_") + ".json")
        body = get("https://getwetware.xyz/wiki/" + page)
        if body:
            snap.parent.mkdir(parents=True, exist_ok=True)
            snap.write_text(json.dumps(body, indent=2) + "\n")
        paths = [str(rec.relative_to(ROOT)), str(snap.relative_to(ROOT))]
        for rna in (d / "rna").glob("*.json"):
            if json.loads(rna.read_text()).get("rna", {}).get("id") == page:
                paths.append(str(rna.relative_to(ROOT)))
        git("add", "--", *[p for p in paths if (ROOT / p).exists()])
        n = len(r["append"])
        preds = ", ".join(sorted({c["predicate"] for c in r["append"]}))
        out = git("commit", "-q", "-m", f"seal {page}: {n} claim{'s' * (n != 1)} ({preds}) [{slug}]", check=False)
        if out.returncode == 0:
            made += 1
    git("add", "-A")
    if git("diff", "--cached", "--quiet", check=False).returncode != 0:
        pace = json.loads((d / "pace.json").read_text())["turns"][-1] if (d / "pace.json").exists() else {}
        git("commit", "-q", "-m",
            f"{slug}: turn {pace.get('turn', '?')} traces, pace {pace.get('pace', 0)}, ${pace.get('spentUSD', 0):.2f}")
        made += 1
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--commits", type=int, default=1000)
    ap.add_argument("--budget", type=float, default=95.0)
    ap.add_argument("--hours", type=float, default=10.0)
    ap.add_argument("--papers", type=int, default=70)
    ap.add_argument("--cycles", type=int, default=200)
    ap.add_argument("--start", type=int, default=0, help="first cycle index, to resume a run")
    a = ap.parse_args()

    key = os.environ["OPENROUTER_API_KEY"]
    template = json.loads((HERE / "template.json").read_text())
    deadline = time.time() + a.hours * 3600
    commits = 0
    log = ROOT.parent / "fleet.log"

    for cycle in range(a.start, a.start + a.cycles):
        if commits >= a.commits or time.time() > deadline:
            break
        used = spent(key)
        if used is not None and used >= a.budget:
            print(f"stop: spent ${used:.2f}", flush=True)
            break
        topic = TOPICS[cycle % len(TOPICS)]
        round_ = cycle // len(TOPICS) + 1
        slug = f"{topic[0]}-{topic[1]}-{round_}"
        d = ROOT / "campaigns" / slug
        if not (d / "campaign.json").exists():
            pmid = exemplar(topic[5], round_)
            if not pmid:
                print(f"skip {slug}: no exemplar", flush=True)
                continue
            d.mkdir(parents=True, exist_ok=True)
            (d / "campaign.json").write_text(json.dumps(manifest(slug, topic, pmid, template), indent=2) + "\n")
        before = set(git("ls-files", "campaigns/" + slug).stdout.split())
        left = max(1.0, a.budget - (used or 0))
        print(f"[{time.strftime('%H:%M')}] {slug} papers={a.papers} left=${left:.2f} commits={commits}", flush=True)
        with open(log, "a") as f:
            f.write(f"\n=== {slug} {time.strftime('%F %T')} ===\n")
            f.flush()
            subprocess.run(
                ["python3", str(HERE / "campaign.py"), str(d / "campaign.json"),
                 "--papers", str(a.papers), "--budget", str(min(left, 12.0)), "--post", "--query", f"({topic[5]}) AND {recent(round_)}"],
                stdout=f, stderr=subprocess.STDOUT, timeout=4 * 3600, check=False,
            )
        made = commit_turn(slug, before, a.commits - commits)
        commits += made
        if made:
            git("push", "-q", PUSH, "HEAD:main", check=False)
        print(f"  {made} commits ({commits} total)", flush=True)

    git("push", "-q", PUSH, "HEAD:main", check=False)
    used = spent(key)
    print(json.dumps({"commits": commits, "spentUSD": used, "hours": round((a.hours * 3600 - (deadline - time.time())) / 3600, 2)}), flush=True)


if __name__ == "__main__":
    main()
