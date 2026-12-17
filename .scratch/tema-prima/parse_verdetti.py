"""parse_verdetti.py — verdetti per profilo dai report dei valutatori (formati diversi, un parser)."""
import re, sys, pathlib, json

SEP = re.compile(r"\*\*|__|`")

def _triple(riga: str):
    """(buone, vaghe, sbagliate) se la riga contiene un conteggio completo."""
    for pat in (
        r"(\d+)\s*BUON\w*\s*[/·]\s*(\d+)\s*VAG\w*\s*[/·]\s*(\d+)\s*SBAGLIAT\w*",
        r"BUONE?\s*(\d+)\s*[/·]\s*VAGHE?\s*(\d+)\s*[/·]\s*SBAGLIATE?\s*(\d+)",
        r"righe[:\s·]+(?:\**\s*)?(\d+)\s*/\s*(\d+)\s*/\s*(\d+)",
        r"\b(\d+)\s*B\s*/\s*(\d+)\s*V\s*/\s*(\d+)\s*S\b",
    ):
        m = re.search(pat, riga, re.I)
        if m:
            return tuple(int(m.group(i)) for i in (1, 2, 3))
    return None

def _numero(riga: str):
    r = SEP.sub("", riga).strip().lstrip("-*# ").strip()
    m = re.match(r"(?:Profilo\s*)?P?(\d{1,2})\b", r)
    if not m:
        return None
    n = int(m.group(1))
    return n if 1 <= n <= 40 else None

def parse(paths):
    verd = {}
    for p in paths:
        for riga in pathlib.Path(p).read_text(encoding="utf-8", errors="replace").splitlines():
            # tabella | 17 misto | 19 | 6 | 10 | 3 |
            m = re.match(r"^\|\s*(\d{1,2})\b[^|]*\|\s*\d+\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|\s*(\d+)\s*\|", riga.strip())
            if m:
                n = int(m.group(1))
                if 1 <= n <= 40 and n not in verd:
                    verd[n] = tuple(int(m.group(i)) for i in (2, 3, 4))
                continue
            n = _numero(riga)
            if n is None or n in verd:
                continue
            t = _triple(riga)
            if t:
                verd[n] = t
    return verd

if __name__ == "__main__":
    out = {}
    for tag, files in (("giro5", sys.argv[1].split(",")), ("giro6", sys.argv[2].split(","))):
        v = parse(files)
        out[tag] = v
        print(f"{tag}: {len(v)} profili · mancanti {[i for i in range(1,41) if i not in v]}")
    json.dump(out, open(".scratch/tema-prima/verdetti_appaiati.json", "w"), indent=1)
