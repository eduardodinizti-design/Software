# Fiação do Bloco 0 no caminho vivo

> **ATUALIZAÇÃO (2026-12-10): APLICADO.** Camille aprovou as 3 decisões + a condição do fail-open contável,
> e verificou o Bloco 1 no artefato (20:27). As 3 fiações abaixo foram aplicadas FIELMENTE em produção,
> mais os contadores do relatório (FALHA por causa + `turn_fallback`). **Testes: 66 passed** (bateria +
> rescan_executor + suprema_state) e **221 passed** no caminho de execução (action/operar/raise/suprema_*).
> A entrega volta para a **verificação do código fiado pela Camille** antes da build oficial e de qualquer
> sessão armada. Os diffs abaixo descrevem exatamente o que foi aplicado.

**Estado original:** rascunho (produção intocada) — agora APLICADO conforme acima.
**Pronto e testado (já no branch):** `rescan_executor.py` (orquestrador) + `test_rescan_executor.py` (14) + `test_bloco0_rescan_battery.py` (11). 25 passed. Nada importa `rescan_executor` ainda.

Três pontos de fiação, todos **aditivos/cirúrgicos**. Diffs *antes→depois* abaixo.

---

## Fiação 1 — `suprema_state.py`: guardar o relógio restante (decisão nº2)

Hoje a tabela guarda só `_turn_seat` [`:218`]. Aditivo: guardar `countdown.sec`+timestamp p/ orçar o re-scan.

**ANTES** (trecho do handler de `moveturn`, ~`:218`):
```python
            self._turn_seat = cd_seat
```
**DEPOIS:**
```python
            self._turn_seat = cd_seat
            # BLOCO 0: relógio restante da mão (p/ orçar o re-scan da UI de ação). Aditivo, não muda a
            # semântica do turno (que segue por _turn_seat/hero_turn_active).
            _sec = (cd or {}).get('sec')
            if isinstance(_sec, (int, float)) and _sec >= 0:
                self.countdown_sec = float(_sec)
                self.countdown_ts = time.time()
```
+ no `__init__`/reset: `self.countdown_sec = None; self.countdown_ts = None` (junto de `_turn_seat = None`).
+ método auxiliar:
```python
    def clock_remaining(self):
        """Segundos RESTANTES do relógio da mão (best-effort), ou None. Desconta o tempo decorrido."""
        if self.countdown_sec is None or self.countdown_ts is None:
            return None
        return max(0.0, self.countdown_sec - (time.time() - self.countdown_ts))
```
*(`suprema_state.py` já importa `time`? se não, acrescentar `import time` no topo.)*

---

## Fiação 2 — `suprema_agente.py::_live_snap`: enriquecer o snapshot (turno + relógio)

Hoje devolve `(hand_id, to_call_bb)` [`:733-745`]. O worker precisa também de `hero_turn_active` vivo e do relógio.

**ANTES:**
```python
            return (st.get("hand_id"), (st.get("to_call") or {}).get("to_call_bb"))
```
**DEPOIS:**
```python
            return {
                "hand": st.get("hand_id"),
                "to_call": (st.get("to_call") or {}).get("to_call_bb"),
                "turn": bool(getattr(t, "hero_turn_active", False)),
                "clock": t.clock_remaining() if hasattr(t, "clock_remaining") else None,
            }
```
+ **compatibilidade:** o worker desempacota hoje `_live_hand, _live_tc = _snap` [`:265`]. Mudar o consumo p/ dict (abaixo). `_live_snap` passa a devolver dict; ajustar os 2 pontos de uso (re-scan novo + anti-stale existente).

---

## Fiação 3 — `suprema_agente.py` worker: laço de re-scan no lugar do abstain imediato [`:220-243`]

**ANTES:**
```python
            _det = None
            _routed = None
            try:
                import suprema_action_vision as _AV
                _det = _AV.window_detect(hwnd, _grab=_oneshot, _rect=_onerect)
                _ok, _why = _AV.preclick_allows(act, _det)
                if not _ok:
                    print("%s %s VISÃO: UI de ação ausente/errada (%s) -> ABSTÉM ... [%s]"
                          % (tag, time.strftime("%H:%M:%S"), _why, act), flush=True)
                    if act != A.FOLD and os.environ.get('NVT_ABSTAIN_SHOTS', '1') != '0':
                        try:
                            import suprema_evidence as _EV2
                            ...save_abstain_shot(...)
                        except Exception:
                            pass
                    continue
                _routed = _AV.route_click_screen(_det, act)
            except Exception:
                pass
```
**DEPOIS:**
```python
            _det = None
            _routed = None
            try:
                import suprema_action_vision as _AV
                import rescan_executor as _RE
                # turno VIVO + relógio p/ orçar o re-scan (via _live_snap enriquecido, se houver)
                _snap0 = None
                if revalidate is not None and revalidate[0]:
                    try: _snap0 = revalidate[0]()
                    except Exception: _snap0 = None
                _clock = (_snap0 or {}).get("clock") if isinstance(_snap0, dict) else None
                _budget = _RE.budget_from_clock(_clock)
                # a vez é lida AO VIVO a cada volta; se não houver snapshot, assume ligada (a ação só
                # entrou na fila porque um prompt REAL ligou a vez — produtor), FAIL-OPEN conservador.
                def _turn_live():
                    if revalidate is None or not revalidate[0]:
                        return True
                    try:
                        s = revalidate[0]()
                        return bool(s.get("turn")) if isinstance(s, dict) else True
                    except Exception:
                        return True
                # RE-GRAB a cada tentativa (a barra pode aparecer depois) -> NÃO reusa _oneshot congelado
                def _detect():
                    return _AV.window_detect(hwnd)
                def _on_fail(why, det):
                    if act != A.FOLD and os.environ.get('NVT_ABSTAIN_SHOTS', '1') != '0':
                        try:
                            import suprema_evidence as _EV2
                            _tfs2 = ''.join(ch if ch.isalnum() else '_' for ch in tag).strip('_')[:24]
                            _EV2.save_abstain_shot(hwnd, det, {'act': act, 'why': 'FALHA:%s' % why, 'tagfs': _tfs2},
                                                   _grab=_oneshot, _rect=_onerect)
                        except Exception:
                            pass
                _out, _why, _det = _RE.rescan_until_actionable(
                    _detect, _turn_live, act, budget_s=_budget, on_fail=_on_fail)
                if _out == _RE.FALHA:
                    print("%s %s FALHA_EXECUCAO_UI (%s) apos re-scan (budget=%.1fs) -> nao clica [%s]"
                          % (tag, time.strftime("%H:%M:%S"), _why, _budget, act), flush=True)
                    continue
                if _out in (_RE.STOP, _RE.ABORT):
                    print("%s %s %s (%s) -> nao clica (vez caiu) [%s]"
                          % (tag, time.strftime("%H:%M:%S"), _out, _why, act), flush=True)
                    continue
                # _out == CLICK: segue com o det final
                _routed = _AV.route_click_screen(_det, act)
            except Exception:
                pass
```

**Notas de fiação:**
- O custo real (re-grab por tentativa) fica DENTRO do relógio (`budget`), substituindo os ~9s cegos do multi-conta por um teto explícito. O `_vis` (medido em `:281`) passa a englobar o re-scan — OK, continua logado.
- A revalidação anti-stale existente [`:260-278`] (mão mudou / to_call subiu) **permanece** — é concern separado (não é turno). Só ajustar o desempacote p/ o dict de `_snap`.
- `save_abstain_shot` reaproveitado com rótulo `FALHA:<causa>` (decisão nº3: trocar p/ pasta `falha_shots/` + agregação no relatório da sessão, se a Camille preferir).

---

## Gate (o que falta p/ aplicar)
1. Aval da Camille nas 3 decisões (backoff/budget; `countdown_sec` na tabela; naming FALHA).
2. Verificação dela no artefato do Bloco 1 (ordem).
Depois: aplico as 3 fiações, rodo `test_rescan_executor` + `test_bloco0_rescan_battery` + a suíte da Suprema (`test_suprema_*`), e aponto a bateria ao caminho vivo (vermelho→verde em produção).

*Relaciona: `rescan_executor.py` · `MAPA_BLOCO0_EXECUCAO_VISAO_2026-12-10.md` · `LAUDO_BATERIA_BLOCO0_2026-12-10.md`.*
