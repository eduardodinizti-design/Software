"""DESPACHANTE do .exe standalone (PyInstaller). Um unico executavel que roda
sub-comandos, pra o launcher poder abrir os processos filhos SEM precisar de
python.exe (que nao existe no .exe). UNIFICADO: PPPoker + Suprema no MESMO .exe.
    NVTBot.exe                  -> abre o COCKPIT/painel (arme e SEMPRE pelo cockpit; nunca nasce armado)
    NVTBot.exe iniciar      ... -> iniciar_bot.main   (launcher PPPoker)
    NVTBot.exe operar       ... -> operar_mesa.main   (PPPoker)
    NVTBot.exe emitir       ... -> emitir_seats.main  (PPPoker)
    NVTBot.exe capturar     ... -> capturar_maos.main (PPPoker)
    NVTBot.exe alerta       ... -> alerta_ft.main     (PPPoker)
    NVTBot.exe suprema      ... -> iniciar_suprema.main (launcher Suprema/Wizard)
    NVTBot.exe suprema-agente...-> suprema_agente.main  (AGENTE da Suprema, 1 hook)
    NVTBot.exe suprema-duo  ... -> iniciar_suprema_duo.main (Suprema multi-conta; cockpit spawna por subcomando)
    NVTBot.exe pppoker      ... -> iniciar_pppoker.main (PPPoker emitter+agente; distinto de 'iniciar'/'operar')
    NVTBot.exe pppoker-agente..-> pppoker_agente.main  (AGENTE do PPPoker; filho do iniciar_pppoker quando frozen)
    NVTBot.exe registrar-armado-> registrar_armado.main (REGISTRO armado; filho da grade/grade_runner quando frozen)
    NVTBot.exe guardiao     ... -> guardiao.main        (vigia queda/travamento dos clientes)
    NVTBot.exe launcher-gui ... -> iniciar_henrique.run_gui (LAUNCHER TECNICO Tkinter; cockpit spawna por subcomando)
    NVTBot.exe cockpit      ... -> painel_cockpit.main(['--app']) (JANELA NATIVA do cockpit; botao 'Resultados')
No FONTE (sem frozen) nao e usado — os .py rodam direto.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
for _d in (_HERE, os.path.join(_HERE, 'research', 'ppp_il2cpp')):
    if _d not in sys.path:
        sys.path.insert(0, _d)


def _detecta_e_sobe():
    """Sem subcomando: ABRE O COCKPIT (tela inicial padrão do app — rota iniciar_henrique.run_dashboard,
    janela nativa painel_cockpit). NUNCA sobe agente nem delega ao iniciar_multi — o ARME é SEMPRE
    deliberado pelo cockpit, jamais no boot (fix 2026-12-10, D-INST-2/FIX-1 + D-INST-3: duplo-clique no
    exe não pode nascer armado nem pular o painel). A rota multi explícita segue em `NVTBot.exe multi`
    (DRY por padrão; --armar p/ clicar). Se o cockpit não carregar no bundle congelado, isso é DEFEITO
    DE ENTREGA DECLARADO (erro ALTO), nunca troca silenciosa pelo painel legado."""
    import iniciar_henrique
    iniciar_henrique.run_dashboard()


def main():
    args = sys.argv[1:]
    sub = args[0] if args else ''          # sem argumento -> AUTO-DETECTA a sala aberta
    rest = args[1:]
    # os submodulos usam argparse sobre sys.argv -> deixa so o resto p/ eles
    sys.argv = [sys.argv[0]] + rest
    if sub == 'operar':
        import operar_mesa
        operar_mesa.main(rest or None)
    elif sub == 'emitir':
        import emitir_seats
        emitir_seats.main()
    elif sub == 'capturar':
        import capturar_maos
        capturar_maos.main()
    elif sub == 'alerta':
        import alerta_ft
        alerta_ft.main()
    elif sub == 'iniciar':
        import iniciar_bot
        iniciar_bot.main()
    elif sub == 'suprema':                 # launcher/Wizard da Suprema
        import iniciar_suprema
        iniciar_suprema.main()
    elif sub == 'suprema-agente':          # AGENTE da Suprema (1 hook) — filho do Wizard quando frozen
        import suprema_agente
        suprema_agente.main()
    elif sub == 'suprema-duo':             # LAUNCHER multi-conta da Suprema (cockpit frozen spawna por subcomando)
        import iniciar_suprema_duo
        iniciar_suprema_duo.main()
    elif sub == 'pppoker':                 # LAUNCHER PPPoker (emitter+AGENTE) — distinto de 'iniciar'/'operar'
        import iniciar_pppoker
        iniciar_pppoker.main()
    elif sub == 'pppoker-agente':          # AGENTE do PPPoker (decide/clica) — filho do iniciar_pppoker quando frozen
        import pppoker_agente
        pppoker_agente.main()
    elif sub == 'xpoker':                  # LAUNCHER X-Poker — ESQUELETO DRY (observador, sem captura viva/clique)
        import iniciar_xpoker
        iniciar_xpoker.main()
    elif sub == 'xpoker-agente':           # OBSERVADOR DRY do X-Poker (lê estado -> decide -> loga; NUNCA clica)
        import xpoker_agente
        xpoker_agente.main()
    elif sub == 'registrar-armado':        # REGISTRO ARMADO (clube->cartão->Registrar->Entrar) — filho da grade quando frozen
        import registrar_armado
        registrar_armado.main()
    elif sub == 'guardiao':                # VIGIA queda/travamento dos clientes (sobe junto com a sessão)
        import guardiao
        guardiao.main()
    elif sub == 'launcher-gui':            # LAUNCHER TÉCNICO clássico (Tkinter: checkboxes/Armar). O cockpit
        import iniciar_henrique            # (botão 'launcher técnico') re-invoca POR SUBCOMANDO; passar o .py
        iniciar_henrique.run_gui()         # caía no else -> ABRIA OUTRO COCKPIT (bug 'painel abriu', 11/12).
    elif sub == 'cockpit':                 # JANELA NATIVA do cockpit (painel_cockpit --app). Botão '📊 Resultados'
        import painel_cockpit              # do launcher técnico; passar o .py caía no else -> run_dashboard
        painel_cockpit.main(['--app'])     # (bridge+teardown) em vez da janela leve. Subcomando = rota correta.
    elif sub == 'multi':                   # LAUNCHER ÚNICO: sobe Suprema + PPPoker juntos (árbitro de clique)
        import iniciar_multi
        iniciar_multi.main()
    elif sub == 'painel':                  # rota legada: SEMPRE abre o COCKPIT (Painel de Gestão Tkinter DELETADO 10/12)
        import iniciar_henrique
        iniciar_henrique.run_dashboard()
    else:                                  # sem subcomando -> auto-detecta
        _detecta_e_sobe()


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as _e:
        # cliente já tem hook (duplo-attach) e afins: saída LIMPA, sem diálogo fatal do PyInstaller,
        # e código próprio p/ o launcher NÃO relançar (não é crash).
        if 'RECUSADO:' in str(_e):
            print('[NVT] %s' % _e, flush=True)
            raise SystemExit(3)
        raise
