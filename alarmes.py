"""ALARMES SONOROS DISTINTOS do Henrique — um som RECONHECÍVEL DE OUVIDO por evento,
disparado UMA vez por evento (sem spam). Pedido do Eduardo (26/11).

Categorias (cada uma com um timbre claramente diferente):
  • FT    — MESA FINAL atingida           -> tríade ASCENDENTE alegre (sobe)
  • ITM   — entrou no dinheiro / bolha estourou -> DUPLO SINO agudo (dói-dói agudo)
  • CRASH — queda/travamento/sem resposta (PPPoker ou Suprema; crash E hang usam o
            MESMO som desta categoria, por decisão do Eduardo) -> GRAVE repetido
            (é EXATAMENTE o som que o guardião já usava).
  • QUEDA — hero bustou / torneio fechado  -> DESCENDENTE "triste" (desce)

Reusa o motor de beeps audível do alerta_ft (_beeps -> WAV pela saída de áudio, não o
PC speaker). Tudo TOLERANTE: nenhuma função aqui lança — se o áudio falhar, no máximo
imprime o caractere de bell. Nada clica no jogo, nada decide nada; só AVISA.

Duas camadas (como no guardião):
  - SONS (I/O leve): alarme_ft(), alarme_itm(), alarme_crash(), alarme_queda_torneio()
    + registry ALARMES e disparar(nome). Mockáveis (substitua alarmes._beeps nos testes).
  - NÚCLEO PURO (sem I/O): AlarmeWatcher.update(snapshot) — decide QUANDO disparar cada
    alarme UMA vez (dedupe por torneio), espelhando o estilo do ClientMonitor do guardião.
"""
from __future__ import annotations

import os
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

_HERE = os.path.dirname(os.path.abspath(__file__))
# alerta_ft.py mora em research/ppp_il2cpp — precisa estar no path p/ reusar o motor de beeps.
_AF_DIR = os.path.join(_HERE, "research", "ppp_il2cpp")
if _AF_DIR not in sys.path:
    sys.path.insert(0, _AF_DIR)


# ---------------------------------------------------------------------------
# MOTOR DE SOM (reusa alerta_ft._beeps; fallback tolerante)
# ---------------------------------------------------------------------------
def _beeps(sequencia, repeticoes, pausa):
    """Toca uma sequência de (freq_hz, dur_ms) pela saída de áudio, `repeticoes` vezes com `pausa` s
    entre elas. Delega ao alerta_ft._beeps (WAV audível); se indisponível, cai no bell do terminal.
    NUNCA lança."""
    try:
        from alerta_ft import _beeps as _af_beeps  # type: ignore
        _af_beeps(sequencia, repeticoes, pausa)
        return
    except Exception:
        pass
    try:
        import winsound
        for _ in range(int(repeticoes)):
            winsound.MessageBeep(-1)
            time.sleep(0.3)
        return
    except Exception:
        pass
    try:
        for _ in range(int(repeticoes)):
            sys.stdout.write("\a"); sys.stdout.flush(); time.sleep(0.3)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# OS 4 SONS DISTINTOS (tolerantes — nunca lançam)
# ---------------------------------------------------------------------------
def alarme_ft(repeticoes: int = 3) -> None:
    """MESA FINAL: tríade ASCENDENTE alegre (A5 -> D6 -> G6, subindo). Som de 'chegou lá'."""
    try:
        _beeps([(880, 150), (1175, 150), (1568, 230)], repeticoes, 0.18)
    except Exception:
        pass


def alarme_itm(repeticoes: int = 3) -> None:
    """ITM / pós-bolha: DUPLO SINO agudo (dois dings bem agudos e curtos). Som de 'caixa registradora'
    — claramente diferente da tríade da FT (dois tons iguais agudos, não uma subida)."""
    try:
        _beeps([(2093, 110), (0, 70), (2093, 160)], repeticoes, 0.22)
    except Exception:
        pass


def alarme_crash(repeticoes: int = 3) -> None:
    """CRASH / TRAVAMENTO / SEM RESPOSTA (PPPoker ou Suprema — crash e hang usam ESTE mesmo som):
    GRAVE repetido (300 Hz). É EXATAMENTE o que o guardião já tocava, preservado nota por nota."""
    try:
        _beeps([(300, 120), (300, 120), (300, 220)], repeticoes, 0.25)
    except Exception:
        pass


def alarme_queda_torneio(repeticoes: int = 3) -> None:
    """QUEDA DE TORNEIO: hero bustou / torneio fechou -> DESCENDENTE 'triste' (G5 -> D5 -> G4, desce).
    Espelho invertido da FT, lido de ouvido como 'acabou'."""
    try:
        _beeps([(784, 160), (587, 180), (392, 300)], repeticoes, 0.14)
    except Exception:
        pass


# Registry: nome curto -> função de som. Espelha os kinds do AlarmeWatcher (+ 'crash').
ALARMES: dict[str, Callable[..., None]] = {
    "ft": alarme_ft,
    "itm": alarme_itm,
    "crash": alarme_crash,
    "queda": alarme_queda_torneio,
}


def disparar(nome: str, *, background: bool = False) -> bool:
    """Toca o alarme `nome` do registry. background=True toca num thread daemon (não trava o laço
    que chamou — útil pra plugar no loop de 2s do guardião). Tolerante: devolve False se nome inválido
    ou erro; NUNCA lança."""
    fn = ALARMES.get(nome)
    if fn is None:
        return False
    try:
        if background:
            threading.Thread(target=lambda: _safe(fn), daemon=True).start()
        else:
            _safe(fn)
        return True
    except Exception:
        return False


def _safe(fn: Callable[..., None]) -> None:
    try:
        fn()
    except Exception:
        pass


# ---------------------------------------------------------------------------
# NÚCLEO PURO (sem I/O) — gatilhos deduplicados por torneio. Testável offline.
# ---------------------------------------------------------------------------
@dataclass
class AlarmeEvent:
    """Um disparo decidido pelo watcher. `kind` ∈ {'ft','itm','queda'} (crash é do ClientMonitor)."""
    kind: str
    tid: str
    when: float


def estado_de_mtt(mtt: Optional[dict], ft_size: int = 9) -> Optional[dict]:
    """Converte um bloco cru `table.mtt` (do estado_mesa.json: rank/itm_player_num/total_player_num/
    alive_player_num/current_reward_ppcoins) num estado {at_final_table, itm, phase} via MttRankInfo.
    Devolve None se `mtt` não for utilizável (None/sem vivos) — assim o watcher NÃO passa a rastrear
    mesas sem dado de torneio (evita falso alarme de QUEDA quando elas somem). PURA; nunca lança."""
    if not isinstance(mtt, dict):
        return None
    try:
        from mtt_rank import MttRankInfo  # type: ignore
        info = MttRankInfo.from_fields(
            rank=mtt.get("rank", 0),
            itm_player_num=mtt.get("itm_player_num", mtt.get("places_paid", 0)),
            total_player_num=mtt.get("total_player_num", mtt.get("field", 0)),
            alive_player_num=mtt.get("alive_player_num", mtt.get("players_left", 0)),
            current_reward_ppcoins=mtt.get("current_reward_ppcoins", mtt.get("prize", 0)),
            ft_size=ft_size,
        )
    except Exception:
        return None
    if info.alive_player_num < 2 or info.total_player_num <= 0:
        return None                                   # sem torneio julgável -> não rastreia
    return {"at_final_table": bool(info.at_final_table), "itm": bool(info.itm),
            "phase": info.phase, "info": info}


def snapshot_de_estado_mesa(estado: Optional[dict], ft_size: int = 9) -> dict:
    """Monta o snapshot {tid: estado} que o AlarmeWatcher consome, a partir do estado_mesa.json do
    PPPoker (dict {table_key: {room, table:{mtt}, ...}}). Só inclui mesas com `table.mtt` utilizável.
    Ignora chaves meta (começam com '_'). PURA; nunca lança."""
    out: dict[str, dict] = {}
    if not isinstance(estado, dict):
        return out
    for tid, entry in estado.items():
        if not isinstance(tid, str) or tid.startswith("_"):
            continue
        if not isinstance(entry, dict):
            continue
        tb = entry.get("table")
        mtt = tb.get("mtt") if isinstance(tb, dict) else None
        st = estado_de_mtt(mtt, ft_size=ft_size)
        if st is not None:
            out[str(tid)] = st
    return out


def snapshot_suprema_multi(logdir, *, ft_size: int = 9, fresh_s: float = 30.0, now=None,
                           glob_fn=None, read_fn=None, mtime_fn=None) -> dict:
    """Snapshot combinado da Suprema a partir dos arquivos POR CONTA (split anti-clobber, 01/12):
    `logdir/estado_suprema_<acct>.json` (+ o legado `estado_suprema.json`). Cada arquivo é de UM agente;
    as chaves saem prefixadas `sup:<acct>:<room>` p/ c0 e c1 NUNCA colidirem no AlarmeWatcher — era a
    causa do grito de QUEDA/ITM no duo (o slot único piscava entre c0 ITM/bust e c1 congelado). Pula
    arquivo VELHO (> fresh_s s) = agente morto/parado, p/ não virar torneio-fantasma presente pra sempre.
    I/O injetável (glob_fn/read_fn/mtime_fn/now) p/ teste offline. PURA; nunca lança."""
    now = time.time() if now is None else now
    glob_fn = glob_fn or (lambda pat: __import__("glob").glob(pat))
    mtime_fn = mtime_fn or (lambda p: os.path.getmtime(p))

    def _default_read(p):
        try:
            import json as _json
            with open(p, encoding="utf-8") as f:
                d = _json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}
    read_fn = read_fn or _default_read

    out: dict = {}
    try:
        files = glob_fn(os.path.join(logdir, "estado_suprema*.json"))
    except Exception:
        files = []
    for path in files or []:
        try:
            if fresh_s and (now - float(mtime_fn(path))) > fresh_s:
                continue                                   # velho = agente parado -> ignora (anti-fantasma)
        except Exception:
            pass
        base = os.path.basename(str(path))
        name = base[:-5] if base.endswith(".json") else base
        if name == "estado_suprema":
            acct = ""                                      # legado (1 conta): prefixo 'sup:' puro (back-compat)
        elif name.startswith("estado_suprema_"):
            acct = name[len("estado_suprema_"):]
        else:
            continue
        try:
            sub = snapshot_de_estado_mesa(read_fn(path), ft_size=ft_size)
        except Exception:
            sub = {}
        pref = "sup:" + (acct + ":" if acct else "")
        for room, st in sub.items():
            out[pref + str(room)] = st
    return out


@dataclass
class AlarmeWatcher:
    """Decide QUANDO disparar FT / ITM / QUEDA, UMA vez por torneio, a partir do fluxo de estados.

    Puro: você injeta, a cada tick, um `snapshot` {tid: estado} e ele devolve os AlarmeEvent novos.
    `estado` por torneio é um dict com qualquer um de: 'at_final_table' (bool), 'itm' (bool),
    'busted' (bool — bust explícito do hero), 'phase'. Também aceita 'info' (MttRankInfo), de onde
    deriva at_final_table/itm se não vierem prontos.

    Regras de dedupe (por tid):
      • FT    : na 1ª vez que o torneio está na mesa final.
      • ITM   : na 1ª vez que o torneio está no dinheiro (pós-bolha).
      • QUEDA : no bust explícito (busted=True) OU quando o torneio SOME do snapshot (mesa fechou),
                confirmado por debounce (`absent_confirm_ticks`) p/ não disparar em piscada do arquivo.
    REARME: um tid que REAPARECE depois de ter dado QUEDA é tratado como torneio NOVO (zera os flags).
    FT e ITM são eventos distintos: se um torneio vira os dois, dispara os dois (um de cada).
    """
    ft_size: int = 9
    absent_confirm_ticks: int = 2            # ticks ausente seguidos p/ confirmar QUEDA por sumiço
    _ft_fired: set = field(default_factory=set)
    _itm_fired: set = field(default_factory=set)
    _queda_fired: set = field(default_factory=set)
    _present: set = field(default_factory=set)    # tids rastreados (vistos com dado de torneio)
    _absent_streak: dict = field(default_factory=dict)

    @staticmethod
    def _tourney(tid: object) -> str:
        """Colapsa a chave da MESA no id do TORNEIO: 'clube_torneio_mesa' -> 'clube_torneio'.
        Em MTT a mesa é rebalanceada (o número muda) e, no duo, os 2 agentes gravam o MESMO
        estado_suprema.json (um sobrescreve o outro) — ambas as trocas fariam uma mesa 'sumir' e
        disparar QUEDA em falso. Keyando por TORNEIO, table-move e o pisca-pisca entre contas do
        MESMO torneio NÃO contam como sumiço; QUEDA só quando o torneio INTEIRO some (bust real).
        Só colapsa o ÚLTIMO segmento quando ele é numérico E sobra ao menos um '_' (preserva chaves
        simples do PPPoker/legado, ex.: 'room' ou 'room_table'). PURA; nunca lança."""
        s = str(tid)
        head, sep, tail = s.rpartition("_")
        if sep and tail.isdigit() and "_" in head:
            return head
        return s

    def _norm(self, st: object) -> dict:
        if not isinstance(st, dict):
            return {}
        at_ft = st.get("at_final_table")
        itm = st.get("itm")
        info = st.get("info")
        if info is not None:
            try:
                if at_ft is None:
                    at_ft = bool(info.at_final_table)
                if itm is None:
                    itm = bool(info.itm)
            except Exception:
                pass
        return {"at_final_table": bool(at_ft), "itm": bool(itm), "busted": bool(st.get("busted"))}

    def update(self, snapshot: dict, now: float | None = None) -> list[AlarmeEvent]:
        now = time.time() if now is None else now
        events: list[AlarmeEvent] = []
        snap = snapshot if isinstance(snapshot, dict) else {}
        present_now = set()

        for tid, raw in snap.items():
            tid = self._tourney(tid)              # dedup/rastreio por TORNEIO (não por mesa) — anti falso-QUEDA
            st = self._norm(raw)
            present_now.add(tid)
            # REARME: reapareceu depois de uma queda -> novo torneio no mesmo slot.
            if tid not in self._present and tid in self._queda_fired:
                self._ft_fired.discard(tid)
                self._itm_fired.discard(tid)
                self._queda_fired.discard(tid)
            self._present.add(tid)
            self._absent_streak[tid] = 0
            # ITM primeiro (marco mais cedo no torneio), depois FT.
            if st["itm"] and tid not in self._itm_fired:
                self._itm_fired.add(tid)
                events.append(AlarmeEvent("itm", tid, now))
            if st["at_final_table"] and tid not in self._ft_fired:
                self._ft_fired.add(tid)
                events.append(AlarmeEvent("ft", tid, now))
            if st["busted"] and tid not in self._queda_fired:
                self._queda_fired.add(tid)
                events.append(AlarmeEvent("queda", tid, now))

        # QUEDA por sumiço do torneio (mesa fechou), com debounce.
        # BLINDAGEM gap-de-leitor (Eduardo 04/12): o restart do DUO faz TODOS os torneios sumirem do
        # snapshot DE UMA VEZ (agentes ciclando / arquivo congelado) -> burst de queda FALSO. Assinatura
        # real do gap = snapshot esvazia (present_now vazio) E estávamos rastreando ≥2 torneios: isso é
        # gap de leitor, não N busts simultâneos -> NÃO toca queda. Caso de 1 torneio único (len<2)
        # segue disparando (bust/fecho real de mesa única), preservando o comportamento testado; e o
        # bust real sempre tem o flag `busted` explícito acima como caminho independente. Streaks não
        # são zerados, então o sumiço real retoma a contagem quando o leitor volta.
        _reader_gap = (not present_now) and len(self._present) >= 2
        if not _reader_gap:
            for tid in list(self._present):
                if tid in present_now:
                    continue
                streak = self._absent_streak.get(tid, 0) + 1
                self._absent_streak[tid] = streak
                if streak >= self.absent_confirm_ticks:
                    if tid not in self._queda_fired:
                        self._queda_fired.add(tid)
                        events.append(AlarmeEvent("queda", tid, now))
                    self._present.discard(tid)            # para de contar; reaparecer = rearme
                    self._absent_streak.pop(tid, None)
        return events


# ---------------------------------------------------------------------------
# CLI de verificação (toca os 4 sons e sai) — não roda nada em loop.
# ---------------------------------------------------------------------------
def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(description="Alarmes sonoros do Henrique (toca os 4 sons p/ conferir).")
    p.add_argument("--so", choices=list(ALARMES), help="toca só este alarme")
    args = p.parse_args(argv)
    if args.so:
        print(">>> tocando alarme:", args.so)
        disparar(args.so)
        return 0
    rotulos = [("ft", "MESA FINAL (sobe, alegre)"), ("itm", "ITM / pós-bolha (duplo sino agudo)"),
               ("crash", "CRASH/TRAVOU (grave repetido)"), ("queda", "QUEDA de torneio (desce, triste)")]
    for nome, desc in rotulos:
        print(">>> %s: %s" % (nome.upper(), desc))
        disparar(nome)
        time.sleep(0.6)
    print(">>> Se os 4 soaram DIFERENTES, está ok. 🔔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
