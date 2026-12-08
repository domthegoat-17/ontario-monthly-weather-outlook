"""Cause-and-effect claims from weather articles, extracted by a swappable LLM.

Named-entity tools find names; this needs relations ("the negative AO brought Arctic air
into the Great Lakes in late January"). An LLM is asked for a fixed JSON format, and
every claim must carry a verbatim quote that is then checked against the article text;
claims whose quote is not found are discarded as possible fabrications.

Sources: NOAA NCEI monthly Synoptic Discussions, which explain each month's US and
Canadian-border weather in terms of the patterns that caused it. Only public article
text is sent to the provider.

Provider: any OpenAI-compatible chat endpoint, configured in config/llm.json (DeepSeek
by default). The API key is read from the environment variable the config names and
is never written anywhere. Every document is sent at most once (cached by content
hash), and a run sends at most ``max_documents_per_run`` documents.

Claims become their own edge type in the weather web ("article_claim"), kept separate
from data-tested edges. When the claimed cause is a seed driver with data, the edge
also records whether the driver's criterion was actually met: a claim is "supported"
only when the data agree.
"""

import argparse
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = "config/llm.json"
DOCS = "data/raw/claims/docs"
OUT = "data/claims"
SYNOPTIC = "https://www.ncei.noaa.gov/access/monitoring/monthly-report/content/synoptic/{y}{m:02d}"
UA = {"User-Agent": "awf-research-client"}
CHUNK = 14000
DEFAULT_CONFIG = {
    "provider": "deepseek",
    "base_url": "https://api.deepseek.com",
    "model": "deepseek-chat",
    "api_key_env": "DEEPSEEK_API_KEY",
    "max_documents_per_run": 30,
    "temperature": 0.0,
    "note": "Any OpenAI-compatible endpoint works: change base_url, model and api_key_env.",
}
SEED_IDS = ["enso_el_nino", "enso_la_nina", "ao_negative", "ao_positive", "nao_negative", "nao_positive", "pna_positive",
            "pna_negative", "mjo_phase_8_1_2", "mjo_phase_4_5_6", "ssw", "wildfire_smoke", "volcanic", "typhoon_recurvature",
            "atmospheric_river", "gulf_moisture", "lake_effect", "arctic_sea_ice_low"]
EVENT_KINDS = ["heat", "cold", "heavy_precip", "swing", "model_miss", "drought", "storm", "other"]

PROMPT = """You extract cause-and-effect weather claims from a NOAA climate report.

Return JSON: {"claims": [ ... ]}. Each claim:
{
 "cause": short name of the large-scale cause as written (e.g. "negative Arctic Oscillation"),
 "cause_id": one of %s, or "other" if none fits,
 "effect": short description of the weather event,
 "effect_kind": one of %s,
 "regions": list of places affected as written (states, provinces, cities, "Great Lakes", "Northeast"...),
 "start": "YYYY-MM-DD" or "YYYY-MM" or null, "end": same or null,
 "relation": "caused" | "contributed" | "associated" (use the report's own strength of language),
 "quote": an exact sentence or phrase copied character for character from the report that states the link
}
Only include links the report states. Do not infer links yourself. If there are none, return {"claims": []}.
The report covers %s.

REPORT:
"""


# ---------------------------------------------------------------- provider

class ChatProvider:
    """Interface: complete(system, user) -> str (the model's JSON text)."""

    def complete(self, system, user):
        raise NotImplementedError


class OpenAICompatible(ChatProvider):
    def __init__(self, base_url, model, api_key, temperature=0.0, timeout=180):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model, self.key, self.temperature, self.timeout = model, api_key, temperature, timeout

    def complete(self, system, user):
        body = json.dumps({"model": self.model, "temperature": self.temperature,
                           "response_format": {"type": "json_object"},
                           "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    payload = json.loads(r.read())
                return payload["choices"][0]["message"]["content"], payload.get("usage", {})
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503) and attempt < 3:
                    time.sleep(20 * (attempt + 1)); continue
                raise


def load_config(root):
    path = Path(root) / CONFIG
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def provider_from_config(cfg):
    key = os.environ.get(cfg["api_key_env"])
    if not key:
        return None
    return OpenAICompatible(cfg["base_url"], cfg["model"], key, cfg.get("temperature", 0.0))


# ---------------------------------------------------------------- documents

def doc_text(raw):
    t = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", raw)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def fetch_documents(root, months, log=print):
    folder = Path(root) / DOCS
    folder.mkdir(parents=True, exist_ok=True)
    docs = []
    for y, m in months:
        path = folder / f"synoptic_{y}{m:02d}.html"
        miss = folder / f"synoptic_{y}{m:02d}.missing"
        url = SYNOPTIC.format(y=y, m=m)
        if not path.exists() and not miss.exists():
            try:
                body = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90).read()
                path.write_bytes(body)
                (folder / f"synoptic_{y}{m:02d}.provenance.json").write_text(json.dumps({"url": url, "retrieved_utc": datetime.utcnow().isoformat() + "Z"}))
                time.sleep(0.5)
            except urllib.error.HTTPError as e:
                miss.write_text(str(e)); continue
        if path.exists():
            docs.append({"id": f"synoptic_{y}{m:02d}", "url": url, "period": f"{y}-{m:02d}",
                         "text": doc_text(path.read_bytes().decode("utf-8", "replace"))})
    return docs


# ---------------------------------------------------------------- extraction

def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def validate(claims, text):
    """Keep claims whose fields are well formed and whose quote appears in the text."""
    ntext = _norm(text)
    kept, dropped = [], 0
    for c in claims if isinstance(claims, list) else []:
        if not isinstance(c, dict) or not isinstance(c.get("quote"), str) or len(c["quote"]) < 20:
            dropped += 1; continue
        if _norm(c["quote"]) not in ntext:
            dropped += 1; continue
        c["cause_id"] = c.get("cause_id") if c.get("cause_id") in SEED_IDS else "other"
        c["effect_kind"] = c.get("effect_kind") if c.get("effect_kind") in EVENT_KINDS else "other"
        c["regions"] = [r for r in c.get("regions", []) if isinstance(r, str)][:20]
        c["relation"] = c.get("relation") if c.get("relation") in ("caused", "contributed", "associated") else "associated"
        kept.append({k: c.get(k) for k in ("cause", "cause_id", "effect", "effect_kind", "regions", "start", "end", "relation", "quote")})
    return kept, dropped


def extract(root, provider, docs, max_docs, log=print):
    out = Path(root) / OUT
    out.mkdir(parents=True, exist_ok=True)
    done_path = out / "processed.json"
    done = json.loads(done_path.read_text()) if done_path.exists() else {}
    sent = 0
    usage_total = {"prompt_tokens": 0, "completion_tokens": 0}
    for doc in docs:
        digest = hashlib.sha256(doc["text"].encode()).hexdigest()[:16]
        if done.get(doc["id"]) == digest:
            continue
        if sent >= max_docs:
            break
        chunks = [doc["text"][i:i + CHUNK] for i in range(0, len(doc["text"]), CHUNK)] or [""]
        claims, dropped = [], 0
        for chunk in chunks:
            system = PROMPT % (SEED_IDS, EVENT_KINDS, doc["period"])
            text, usage = provider.complete(system, chunk)
            for k in usage_total:
                usage_total[k] += usage.get(k, 0)
            try:
                parsed = json.loads(text).get("claims", [])
            except (ValueError, AttributeError):
                parsed = []
            k, d = validate(parsed, chunk)
            claims += k; dropped += d
        with open(out / "claims.jsonl", "a", encoding="utf-8") as f:
            for c in claims:
                f.write(json.dumps({"doc": doc["id"], "url": doc["url"], "period": doc["period"], **c}) + "\n")
        done[doc["id"]] = digest
        done_path.write_text(json.dumps(done, indent=1))
        sent += 1
        log(f"{doc['id']}: {len(claims)} claims kept, {dropped} dropped (quote not found or malformed)")
    return {"documents_sent": sent, "usage": usage_total}


def load_claims(root):
    path = Path(root) / OUT / "claims.jsonl"
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def months_between(a, b):
    y, m = a
    while (y, m) <= b:
        yield y, m
        m += 1
        if m == 13:
            y, m = y + 1, 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="start", default="2000-01")
    parser.add_argument("--to", dest="end", default=None)
    parser.add_argument("--max-docs", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Fetch documents and show what would be sent")
    args = parser.parse_args()
    cfg = load_config(ROOT)
    last = date.today().replace(day=1) - timedelta(days=1)          # last complete month
    end = args.end or f"{last.year}-{last.month:02d}"
    months = list(months_between(tuple(map(int, args.start.split("-"))), tuple(map(int, end.split("-")))))
    docs = fetch_documents(ROOT, months)
    print(f"{len(docs)} documents available ({sum(len(d['text']) for d in docs) // 1000}k characters)")
    provider = provider_from_config(cfg)
    if args.dry_run or provider is None:
        if provider is None:
            print(f"No API key in ${cfg['api_key_env']}; nothing sent. Set it and rerun.")
        return 0
    result = extract(ROOT, provider, docs, args.max_docs or cfg["max_documents_per_run"])
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
