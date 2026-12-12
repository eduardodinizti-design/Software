# Fixture — sessão viva nº 2 (2026-12-10), bateria do Bloco 0

`suprema_session2_net.jsonl` — dump de REDE REAL (Frida/SSL_read) da sessão nº 2, 116 eventos, cópia
byte-a-byte de `…/evidencia_teste2_20261210_165410/suprema_raw/suprema_2026-12-10.jsonl`. Cada linha:
`{"ts": <epoch>, "msg": {"route":"onMsg","event": ...,"data": {...}}}` — o evento real está em `msg`.

## Verdade-base (extraída do dump)
- Herói: **uid 487238**, **assento 8** (os prompts com ações reais só chegam para a conta do herói).
- Tipos de evento: moveturn 39, updateseat 32, gameinfo 16, gamestart 14, prompt 12, gameover 3.
- **3 spots-verdade** (vez REAL do herói — prompt com ações), todos `countdown.seat=8, sec=20`:
  - idx 25, 81, 109 — ações disponíveis: `fold, call, raise, all_in` (raise com range).
- Replay por `SupremaTable`: `hero_turn_active=True` + `legal_actions()={all_in,call,fold,raise}` nos 3 spots;
  **ZERO** momentos de vez-ligada com o relógio num vilão (trava da Camille vale no dado real).

## Uso
`test_bloco0_rescan_battery.py`:
- Parte A — reconstrói o turno do dump (passa hoje; fundação).
- Parte B — contrato do re-scan (oráculo que a implementação do Bloco 0 deve satisfazer).

Não contém dados pessoais — são uids de conta de jogo e eventos de mesa, no repositório privado do próprio dono.
