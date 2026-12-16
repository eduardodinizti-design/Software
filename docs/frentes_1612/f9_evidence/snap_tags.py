"""F9 invariance snapshot: dump canonical() + plan_for_tag() + shadow output for a
fixed corpus of input strings. Run BEFORE and AFTER the tag_plan change; diff the JSON.

Usage: python snap_tags.py <worktree_dir> <out.json>
"""
import sys, os, json

WT = sys.argv[1]
OUT = sys.argv[2]
sys.path.insert(0, WT)
os.chdir(WT)

import tag_plan
from player_tags import TagStore
import tag_live

CORPUS = [
    # old canonical / aliases
    "bote", "bot", "robo", "robô", "Bote", "BOT",
    "station", "calling_station", "paga_tudo", "STATION",
    "bom", "reg", "bom_jogador", "forte",
    "nvt", "time", "time_nvt", "parceiro", " nvt ",
    # LEI new canonical + aliases + normalization
    "amigo", "fish", "nit", "durinho",
    "maníaco", "maniaco", "MANÍACO", "MANIACO", "Maniaco", "  Maníaco  ",
    # custom / unknown / edge
    "xyz", "agressivo_demais", "peixe", "",
    None,
]

def snap_canonical():
    out = {}
    for t in CORPUS:
        key = "None" if t is None else repr(t)
        try:
            out[key] = tag_plan.canonical(t)
        except Exception as e:
            out[key] = "ERR:%s" % e
    return out

def snap_plan():
    out = {}
    for t in CORPUS:
        key = "None" if t is None else repr(t)
        try:
            p = tag_plan.plan_for_tag(t)
        except Exception as e:
            out[key] = "ERR:%s" % e
            continue
        if p is None:
            out[key] = None
        else:
            # keep only the shadow-relevant / stable fields
            out[key] = {k: p.get(k) for k in
                        ("tag", "known", "needs_definition", "aggression",
                         "hostile", "apply", "label")}
    return out

def snap_shadow():
    """Build the EXACT tag_plan_shadow that attach_shadow would emit for a hud
    where one villain carries each tag. recommended must never change."""
    out = {}
    for t in CORPUS:
        if t is None:
            continue
        store = TagStore()
        store.set("777", t)
        hud = {"s1": {"_uid": "777"}}
        tag_live.annotate_hud(hud, store)
        adv = {"status": "ADVICE", "recommended": "call", "size_bb": 2.5}
        tag_live.attach_shadow(adv, hud)
        out[repr(t)] = {
            "recommended": adv.get("recommended"),
            "size_bb": adv.get("size_bb"),
            "shadow_seat": (adv.get("tag_plan_shadow") or {}).get("seats", {}).get("s1"),
        }
    return out

result = {"canonical": snap_canonical(), "plan": snap_plan(), "shadow": snap_shadow()}
with open(OUT, "w", encoding="utf-8") as fh:
    json.dump(result, fh, ensure_ascii=False, indent=1, sort_keys=True)
print("wrote", OUT)
