"""F51 DIAGNOSTICO (read-only): mede a CLASSE call_off_vs_open_shove.
BB vs open-shove ~26bb, COM e SEM overcaller, chip_ev e pko, nas 169 maos,
na base viva e no candidato reindexado. Sem tocar em producao."""
import sys, json, argparse

sys.path.insert(0, r"C:/Meus Projetos/Aplicativos/_wt_f51")
from preflop_advisor import PreflopAdvisor

RANKS = "AKQJT98765432"
def repr_combo(h):
    if len(h) == 2:            # par
        return [h[0] + "h", h[0] + "d"]
    a, b, t = h[0], h[1], h[2]
    if t == "s":
        return [a + "h", b + "h"]
    return [a + "h", b + "s"]  # offsuit

def load_adv(path):
    with open(path, "rb") as f:
        raw = f.read()
    pack = json.loads(raw.decode("utf-8"))
    return PreflopAdvisor(pack)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", required=True)
    ap.add_argument("--cand", required=True)
    ap.add_argument("--shover", default="CO")
    ap.add_argument("--iters", type=int, default=4000)
    args = ap.parse_args()

    live = load_adv(args.live)
    cand = load_adv(args.cand)
    hands = live.hands  # 169

    # Geometria reconstruida #54: BB 30.5bb, shove 26.4bb, blinds .5/1, ante ~1.
    SHOVE = 26.4; HERO = 30.5
    BB, SB, ANTE = 1.0, 0.5, 1.0
    pot_hu = SHOVE + BB + SB + ANTE          # 28.9
    to_call = SHOVE - BB                       # 25.4
    pot_oc = pot_hu + SHOVE                    # +overcaller cobre -> 55.3
    BOUNTY = 5.0

    # 4 contextos: (mode, overcaller?) — OC passa callers=1 (gatilho do gate multiway)
    contexts = [
        ("chipev_HU",   dict(mode="chip_ev", pot_bb=pot_hu, bounty_bb=None, callers=0)),
        ("chipev_OC",   dict(mode="chip_ev", pot_bb=pot_oc, bounty_bb=None, callers=1)),
        ("pko_HU",      dict(mode="pko",     pot_bb=pot_hu, bounty_bb=BOUNTY, callers=0)),
        ("pko_OC",      dict(mode="pko",     pot_bb=pot_oc, bounty_bb=BOUNTY, callers=1)),
    ]

    def run(adv, h, ctx):
        r = adv.advise_call_off(
            hero_cards=repr_combo(h), hero_position="BB",
            villain_position=args.shover, stack_bb=HERO,
            to_call_bb=to_call, pot_bb=ctx["pot_bb"], mode=ctx["mode"],
            stage="mid", shove_spot="open_shove", villain_vs=(),
            bounty_bb=ctx["bounty_bb"], villain_stack_bb=SHOVE,
            callers=ctx["callers"], table_stacks=[HERO, SHOVE, SHOVE],
            iters=args.iters, seed=0)
        return r

    out = {"shover": args.shover, "to_call": to_call, "pot_hu": pot_hu,
           "pot_oc": pot_oc, "contexts": {}}
    detail = {}
    for cname, ctx in contexts:
        lcalls, ccalls = [], []
        meta = {}
        for h in hands:
            rl = run(live, h, ctx); rc = run(cand, h, ctx)
            if isinstance(rl, dict) and rl.get("recommended") == "call":
                lcalls.append(h)
            if isinstance(rc, dict) and rc.get("recommended") == "call":
                ccalls.append(h)
            if h in ("Q3o",):
                meta["Q3o_live"] = {k: rl.get(k) for k in
                    ("recommended","equity","required_equity","required_equity_effective","required_equity_icm","risk_premium","bounty_bb","villain_shove_node")}
                meta["Q3o_cand"] = {k: rc.get(k) for k in
                    ("recommended","equity","required_equity","required_equity_effective","required_equity_icm")}
        out["contexts"][cname] = {
            "live_n_call": len(lcalls), "cand_n_call": len(ccalls),
            "live_calls": lcalls, "cand_calls": ccalls, **meta}
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
