#!/usr/bin/env bash
# FASE 5 — VIGIA corrigido (rodar via Monitor LOGO APOS fase5_arm.ps1).
#
# LICAO 15/12 (bug que custou o torneio): o vigia antigo fez `ls -t *.png | head -1` e disparou num
# click_shot VELHO (30/nov) porque a pasta tinha 120 provas antigas. Matou o agente armado sem clique real.
#
# CORRECOES:
#   (1) BASELINE por marco (logs/.fase5_arm_marker, criado no instante do arme): so conta artefato com
#       mtime > marco. Todo o historico fica ignorado. (provado em DRY 15/12: 120 antigos -> 0 novos.)
#   (2) FILTRO raise/all-in: so o spot-ALVO do protocolo interessa (fold/call/check novos sao ignorados).
#
# PRINCIPIO (Camille 15/12) — o que este vigia NAO faz:
#   Nenhuma MORTE AUTOMATIZADA acontece fora das condicoes de parada DEFINIDAS. Essas condicoes sao, e so:
#     - clique fora da vez
#     - execucao com execution_allowed=False
#     - think < 3s
#   Um SCREENSHOT (velho OU novo) NAO e condicao de parada. Por isso o papel deste vigia e CAPTURAR + ALERTAR
#   o spot-alvo, nao "matar porque printou". As condicoes de parada sao guardadas pelas INVARIANTES INTERNAS
#   do proprio agente; o DESARME do 1 spot e MANUAL (Eduardo: Ctrl+Alt+D no cockpit) ao receber o alerta.
#
# OPCIONAL (default DESLIGADO, so com aval da Camille): export FASE5_AUTODISARM=1 faz o vigia tambem
#   DESARMAR (planejado, nao emergencia) apos capturar o 1 spot-alvo. Deixe desligado para seguir a regra.
#
set -o pipefail
cd "C:/Meus Projetos/Aplicativos/_repo_software" || exit 2
M="logs/.fase5_arm_marker"
[ -f "$M" ] || { echo "ABORTA: sem marco de baseline ($M) — rode fase5_arm.ps1 primeiro"; exit 2; }
CS1="logs/click_shots"; CS2="dist/Henrique/_internal/logs/click_shots"
FLAG="/c/Users/tacao/AppData/Local/NvtTracker/suprema_armed.flag"
DEC="dist/Henrique/_internal/logs/shadow/decisoes.jsonl"
AUTODISARM="${FASE5_AUTODISARM:-0}"
echo "VIGIA FASE5 ativo. baseline=$M filtro=raise/all_in autodisarm=$AUTODISARM"
lhb=0
while true; do
  # SO artefato NOVO (mtime > marco) E do tipo raise/all-in (spot-alvo)
  new=$(find "$CS1" "$CS2" \( -name '*_raise.png' -o -name '*_all_in.png' \) 2>/dev/null \
        | while read -r f; do [ "$f" -nt "$M" ] && echo "$f"; done | head -1)
  now=$(date +%s)
  if [ -n "$new" ]; then
    act=$(basename "$new" | sed -E 's/.*_[0-9]{6}_([a-z_]+)\.png$/\1/')
    echo "================= SPOT-ALVO CAPTURADO ================="
    echo "ACAO=$act  ARTEFATO=$new"
    echo "DECISAO=$(tail -1 "$DEC" 2>/dev/null)"
    echo ">>> DESARME: Eduardo, Ctrl+Alt+D no cockpit AGORA (1 spot so)."
    if [ "$AUTODISARM" = "1" ]; then
      echo ">>> FASE5_AUTODISARM=1: desarme PLANEJADO automatico (2s p/ o clique concluir)"
      sleep 2
      powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='Henrique.exe'\" | Where-Object { \$_.CommandLine -match 'suprema' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }" 2>/dev/null
      rm -f "$FLAG"
      left=$(powershell.exe -NoProfile -Command "(Get-Process Henrique -EA SilentlyContinue | Measure).Count" 2>/dev/null | tr -d '\r ')
      echo "DESARMADO (planejado). henrique=$left flag=$([ -f "$FLAG" ] && echo PRESENTE || echo removida)"
    fi
    echo "======================================================"
    break
  fi
  if [ $((now-lhb)) -ge 45 ]; then
    nnew=$(find "$CS1" "$CS2" -name '*.png' 2>/dev/null | while read -r f; do [ "$f" -nt "$M" ] && echo x; done | wc -l | tr -d ' ')
    echo "armado, sem spot-alvo ainda (artefatos_novos_total=$nnew)"; lhb=$now
  fi
  sleep 1
done
