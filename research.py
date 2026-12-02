"""Retrieve published abstracts and retain verbatim evidence with source identifiers."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError


def fetch(url, params):
    request = Request(url + "?" + urlencode(params), headers={"User-Agent": "LocalVideoResearch/1.0"})
    with urlopen(request, timeout=35) as response:
        return json.load(response)


def clean(value):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", value or "")).split())


def papers(topic):
    data = fetch("https://www.ebi.ac.uk/europepmc/webservices/rest/search",
                 {"query": f'("{topic.replace(chr(34), " ")}") AND HAS_ABSTRACT:Y',
                  "format": "json", "resultType": "core", "pageSize": 15, "sort": "RELEVANCE"})
    for p in data["resultList"]["result"]:
        yield (p["title"], p.get("abstractText"), p.get("doi"), p.get("journalInfo", {}).get("journal", {}).get("title"),
               f"https://europepmc.org/article/{p['source']}/{p['id']}", p.get("pubYear"))


def crossref(topic):
    data = fetch("https://api.crossref.org/works", {"query.bibliographic": topic, "rows": 15,
                 "filter": "has-abstract:true,type:journal-article"})
    for p in data["message"]["items"]:
        yield ((p.get("title") or [""])[0], p.get("abstract"), p.get("DOI"), p.get("publisher"),
               p["URL"], p.get("published", {}).get("date-parts", [[""]])[0][0])


def research(topic, run):
    if not topic.strip():
        raise ValueError("Supply a research topic")
    terms = set(re.findall(r"[a-z0-9]+", topic.lower())) - set("why what how the are does for with from about can and".split())
    records, failures = [], {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = {name: pool.submit(lambda fn: list(fn(topic)), fn)
                for name, fn in (("Europe PMC", papers), ("Crossref", crossref))}
        for name, job in jobs.items():
            try:
                records.extend(job.result())
            except (URLError, OSError, ValueError, KeyError) as exc:
                failures[name] = str(exc)
    sources, evidence, seen, venues = [], [], set(), set()
    ranked = sorted(records, key=lambda r: len(terms.intersection(re.findall(r"[a-z0-9]+", clean(r[0]).lower()))), reverse=True)
    for title, abstract, doi, venue, url, year in ranked:
        key = (doi or clean(title)).lower()
        if key in seen or not venue or clean(venue).lower() in venues:
            continue
        excerpt = clean(abstract)
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", excerpt)
        candidates = [s for s in sentences if 45 <= len(s) <= 520 and terms.intersection(re.findall(r"[a-z0-9]+", s.lower()))]
        if not candidates:
            continue
        seen.add(key)
        venues.add(clean(venue).lower())
        sid = f"S{len(sources)+1}"
        sources.append(dict(id=sid, title=clean(title), venue=venue, year=year, doi=doi, url=url, abstract=excerpt))
        evidence.extend(dict(id=f"F{len(evidence)+1}", source=sid, excerpt=s) for s in candidates[:2])
        if len(sources) >= 5:
            break
    report = dict(topic=topic, retrieved_at=datetime.now(timezone.utc).isoformat(), sources=sources, evidence=evidence, provider_errors=failures)
    (run / "research.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    if len(sources) < 2 or len(evidence) < 5:
        raise ValueError(f"Insufficient published evidence for {topic!r}: {len(sources)} sources, {len(evidence)} excerpts. See research.json.")
    return "\n".join(f"{e['id']} ({e['source']}): {e['excerpt']}" for e in evidence)
