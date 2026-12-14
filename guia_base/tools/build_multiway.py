#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Transcricao FIEL do guia multiway NVT -> regras_multiway.json. Heuristico (sem solver 3-way)."""
import json, io
OUT = r"C:/NVT_NEXT/wt-guia-base/guia_base/regras_multiway.json"

data = {
 "fonte": "guia-multiway-nvt.pdf",
 "proveniencia": "HEURISTICA (sem solver 3-way)",
 "nota_fonte": "Nao e saida de solver. Regras de 3 fontes: (1) principios de teoria validos em qualquer pote multiway; (2) solves heads-up NVT (BTN vs BB 25bb e 40bb, 100 flops cada); (3) composicao dos ranges pre-flop do HRC. Frequencias sao faixas aproximadas de orientacao.",
 "dado_real_de_partida": "No solve heads-up BTN vs BB com 25bb o BTN aposta no flop ~77% das vezes; com 40bb da check em so ~20% dos flops. Com um terceiro jogador quase todos os motivos para apostar com range inteiro desaparecem.",

 "6_principios": [
   {"principio": "O blefe precisa passar por todo mundo", "detalhe": "Se cada oponente folda 50% contra a sua aposta, os dois foldam so em 25%. A aposta 'de range' barata do heads-up vira dinheiro jogado fora."},
   {"principio": "A mao que ganha precisa ser mais forte", "detalhe": "Com tres ranges, a mao media vencedora no showdown sobe muito. Top pair kicker fraco (otimo no heads-up) vira mao de controle de pote."},
   {"principio": "A vantagem de range se divide", "detalhe": "Quem abriu de EP tem o range mais forte, mas quem pagou de MP/BTN tem range capado cheio de maos que acertam board (pares medios, suited connectors, broadways suited). O BB tem tudo o que e carta baixa."},
   {"principio": "Os draws ganham valor, os blefes puros perdem", "detalhe": "Em multiway um flush draw esta 'vendendo' para dois. Um blefe sem equity (overcards sem backdoor) quase nao tem lugar."},
   {"principio": "A posicao vale mais", "detalhe": "Quem age por ultimo ve duas decisoes antes. O jogador 'no meio' (entre o agressor e alguem que ainda vai agir) e o que mais sofre, e precisa da mao mais forte para continuar."},
   {"principio": "O SPR e menor", "detalhe": "Com tres jogadores o pote no flop e ~50% maior que no heads-up. Com 25bb, isso empurra muitas maos para 'aposta e vai ate o fim' mais cedo."}
 ],

 "5_regras_de_bolso": [
   "1. Aposte menos vezes e com motivo: valor claro, protecao de mao boa vulneravel, ou draw forte.",
   "2. Nao blefe sem equity. Semiblefe sim (flush draw, open-ended, combo).",
   "3. Quem esta no meio joga mais apertado que todos.",
   "4. Top pair nao e nuts: em multiway ela costuma querer um pote medio, nao grande.",
   "5. Contra aposta e call na sua frente (o 'sanduiche'), so continue com maos fortes ou draws muito bons."
 ],

 "composicao_de_ranges_pre_por_papel": {
   "colunas": ["papel", "como_e_o_range", "consequencia_no_posflop"],
   "linhas": [
     ["Open raiser de EP/MP", "O mais forte e mais 'alto': AA-TT, AK-AQ, broadways, poucos suited connectors.", "Domina boards altos (A, K, Q). Fica fraco em boards baixos e conectados (6-5-4, 8-7-5)."],
     ["Cold caller (MP, CO, BTN)", "Capado: quase nunca AA/KK/AK (esses dao 3bet). Muitos pares 22-JJ, suited broadways, suited connectors, Axs.", "Acerta muitos sets e two pairs em boards medios. Raramente tem a nuts em board de as."],
     ["Big blind (fechando a acao)", "O mais largo: preco otimo para pagar. Muitas maos baixas, offsuit fracas, conectores.", "Tem tudo em boards baixos e pareados baixos; fraco em boards altos. Age primeiro: joga muito de check."]
   ],
   "nota": "Com stacks de 15-25bb, cold call aparece pouco (o resteal toma o lugar); pote multiway de verdade e mais comum com 30bb+ ou quando o BB completa depois de um call."
 },

 "tendencias_por_textura": {
   "colunas": ["textura", "exemplo", "quem_gosta", "tendencia"],
   "linhas": [
     ["Alto e seco", "A\u2660 8\u2666 3\u2663 / K\u2665 7\u2663 2\u2666", "Open raiser", "O agressor pode apostar pequeno com frequencia moderada; os outros jogam passivo."],
     ["Alto conectado", "K\u2660 Q\u2666 T\u2663 / Q\u2665 J\u2665 9\u2666", "Dividido (EP tem sets/AK; caller tem J-T, Q-J suited)", "Agressor aposta pouco; quem tem two pair+ aposta grande para proteger."],
     ["Medio conectado", "9\u2660 8\u2666 6\u2663 / T\u2665 8\u2665 7\u2663", "Callers e BB", "Agressor da muito check. Quem tem mao forte aposta grande; draws pagam."],
     ["Baixo", "6\u2660 4\u2666 2\u2663 / 5\u2665 3\u2663 2\u2666", "BB", "Quase todo mundo checa; overpairs apostam para valor/protecao."],
     ["Pareado", "8\u2660 8\u2666 3\u2663 / Q\u2665 Q\u2663 5\u2666", "Quem tem o par alto no range", "Pote pequeno. Apostas pequenas e poucas; trinca e rara em 3 ranges."],
     ["Monotone", "J\u2660 7\u2660 4\u2660", "Quem tem mais flushes (callers com suited)", "Frequencia de aposta muito baixa. Sem o A do naipe, top pair e mao de check."]
   ]
 },

 "situacoes": {
   "A_EP_abre_BTN_paga_BB_paga": {
     "resumo": "3-way BB -> EP -> BTN. BTN tem a melhor posicao. Ordem no flop: BB, EP (agressor), BTN. O EP fica 'no meio' quando o BB aposta.",
     "EP_open_raiser": {
       "flop_alto_seco": "c-bet pequena (25-33%) com top pair boa, overpairs e alguns backdoors (A-K-x com backdoor de flush). Faixa de c-bet ~40-55% das maos, contra ~80% no heads-up. Check com pares medios, KQ sem par, broadways sem nada.",
       "flop_medio_baixo_conectado": "check na maior parte (~70-80%). Aposte grande (50-75%) so com overpair alto (QQ+), sets e draws fortes. Contra aposta de alguem, overpair QQ/JJ pode pagar uma vez, mas nao vai ate o fim sozinha.",
       "turn": "Apostou no flop e levou so um call? Continue com top pair + kicker bom, overpair, two pair+ e draws com 8+ outs. Se os dois pagaram o flop, seja muito mais conservador: so valor forte e draws combinados.",
       "river": "Blefe so com o que tem bloqueador relevante (ex.: A do naipe quando o flush nao fechou para voce). Aposte por valor com two pair+; top pair vira check/pagar uma aposta pequena."
     },
     "BTN_caller_em_posicao": {
       "todos_checam_ate_ele": "aposta com frequencia media (pote mostrou fraqueza dos dois). Size 33-50%. Bom para semiblefes e valor fino com top pair.",
       "EP_aposta_BB_folda": "o pote vira heads-up com posicao: pague largo com pares, draws e backdoors; raise com sets/two pair e alguns draws combinados.",
       "EP_aposta_BB_paga": "voce esta fechando a acao contra dois ranges que se mostraram fortes. Pague com top pair boa, draws bons; raise quase so com sets/two pair.",
       "lembrete": "Seu range nao tem AA/KK/AK. Em board de as voce raramente tem a melhor mao; jogue para controlar o pote."
     },
     "BB_primeiro_a_falar": {
       "flop": "check em quase tudo (~85-95%). Donk bet so em boards baixos e conectados onde voce tem vantagem de nuts (6-5-4, 5-4-3): aposte pequeno (33%) com two pair, sets e alguns draws fortes.",
       "contra_aposta_mais_call": "voce e o ultimo a decidir. Continue com top pair boa, two pair+, draws de 8+ outs. Check-raise so com maos muito fortes e draws combinados.",
       "contra_aposta_terceiro_ainda_a_agir": "pior lugar da mesa. Folde segundo par, pares medios sem draw, gutshot sem backdoor."
     }
   },
   "B_EP_abre_MP_paga_BB_paga": {
     "resumo": "3-way BB -> EP -> MP, ranges apertados. Dois ranges fortes (EP abriu cedo, MP pagou cedo contra range forte). MP tem muitos pares (77-JJ), AQs/AJs, KQs, suited connectors altos.",
     "EP": "aposta ainda menos que na A. Em board de as, c-bet pequena com AK/AQ e sets; check com KK/QQ (o MP tem muito Ax suited que pagou). Em board baixo/medio, overpair aposta, mas com cuidado: o MP e o jogador com mais sets.",
     "MP": "ao receber check, aposta com valor claro e draws bons; contra aposta, pague largo apenas se o BB ja foldou. Raise = mao muito forte (sets, two pair), quase sem blefe.",
     "BB": "range muito mais fraco que os outros dois: check-fold e a acao mais frequente. So continue contra aposta com maos que batem forte no board.",
     "turn_river": "Se a acao no flop foi aposta + call + call, todos os ranges estao fortes. Pare de apostar com top pair e de check-call/check-fold conforme o tamanho; aposte por valor com two pair+ e use os draws como semiblefe so no turn."
   },
   "C_EP_abre_MP_paga_BTN_paga_com_ou_sem_BB": {
     "resumo": "3 a 4 jogadores EP -> MP -> BTN, o mais dificil. A mao vencedora media passa a ser two pair ou melhor.",
     "EP": "check em boa parte dos flops (~60-75%). Aposte com sets, two pair, overpair alta em board seco e draws de nuts. Top pair top kicker: aposta pequena em board seco; em board conectado, check.",
     "MP_sanduiche": "quem mais deve foldar. Se o EP aposta e o BTN ainda fala, continue so com maos fortes e draws de nuts. Quando todos checam ate voce, aposta com valor; o BTN atras ainda pode ter qualquer coisa.",
     "BTN": "o maior beneficiado. Com check de todos, aposte com valor e draws; com aposta + call, pague ou aumente so com maos fortes. Nunca flutue sem equity contra dois jogadores.",
     "turn_river": "praticamente sem blefe. Apostas grandes (66-100%) passam a ser so valor e draws combinados; apostas pequenas no river so com valor fino (top pair boa quando todos checaram)."
   },
   "D_CO_abre_BTN_paga_BB_paga": {
     "resumo": "3-way, ranges mais largos. O CO abre mais largo (35-40% com 25-40bb) e o BTN paga bem mais largo que em EP. O range do agressor e menos dominante.",
     "CO": "c-bet pequena em board alto e seco ainda funciona (~45-55%). Em board medio/baixo, check muito. Mais maos medias (pares baixos, Ax offsuit) viram check-fold.",
     "BTN": "igual a situacao A, mas o range dele e mais forte em relacao ao CO: pode pagar mais apostas pequenas do CO e atacar mais quando todos checam.",
     "BB": "continua passivo. Ganha um pouco de espaco para check-raise em boards baixos (o CO tem menos overpairs que o EP)."
   },
   "E_SB_completa_BB_da_check_pote_limpado_com_mais_um_limper": {
     "resumo": "pote sem raise. Ranges largos e sem forca. O pote e pequeno; a pressa e proteger maos feitas e nao pagar caro com mao marginal.",
     "regras": [
       "Aposte pequeno (33-50%) com qualquer par bom e draws; ninguem tem range forte.",
       "Top pair ja e mao de valor aqui, ao contrario dos potes com raise.",
       "Contra aposta + call, pague com par + draw; folde par fraco sem kicker."
     ]
   }
 },

 "resumo_por_papel": {
   "colunas": ["papel", "flop", "turn", "river"],
   "linhas": [
     ["Open raiser", "C-bet pequena em board alto e seco (~40-55%). Check muito em board medio/baixo.", "Segunda aposta so com top pair boa+, overpair alta, two pair+, draws de 8+ outs.", "Valor com two pair+. Blefe raro, so com bloqueador do draw que falhou."],
     ["Caller em posicao", "Ataca quando todos checam. Contra aposta: paga com par bom e draws; raise com sets/two pair.", "Aposta em pote checado com valor e draws; contra duas forcas, controla o pote.", "Aposta pequena de valor fino quando checado. Paga com top pair contra aposta pequena."],
     ["Caller no meio", "O mais apertado da mesa. Contra aposta com alguem atras: so maos fortes e draws de nuts.", "Idem: sem flutuar.", "Folda muito contra aposta grande."],
     ["Big blind", "Check ~85-95%. Donk pequeno em board baixo conectado com maos fortes.", "Check-call com draws e top pair; check-raise so forte.", "Check-call/fold pela forca; check-raise blefe quase nunca."]
   ]
 },

 "sizes_recomendados": {
   "colunas": ["objetivo", "size", "quando"],
   "linhas": [
     ["Protecao / valor fino em board seco", "25-33%", "Agressor em board alto e seco; top pair boa."],
     ["Valor com draws na mesa", "50-75%", "Sets, two pair e overpairs em board conectado ou com flush draw."],
     ["Semiblefe", "50-66%", "Flush draw + overcards, combo draws; menos frequente que no heads-up."],
     ["River de valor", "66-100%", "Two pair+ quando os outros mostraram forca media (call no turn)."]
   ]
 },

 "ajustes_de_torneio": {
   "stack_curto_15_25bb": "SPR baixo (~2-3 no flop). Top pair boa e overpairs viram 'aposta e vai'. Menos draws fracos: se pagar uma aposta deixa voce sem fichas para jogar o resto, decida no flop.",
   "ICM_bolha_mesa_final": "tudo fica ainda mais apertado. Com tres na mao, alguem quase sempre tem mao forte; o risco de cair com top pair e caro. Prefira check-call ao inves de apostar e levar raise. O chip leader pode pressionar os medios que estao 'no meio'.",
   "PKO": "quem cobre ganha incentivo para pagar mais (bounty), principalmente se o jogador com bounty grande esta all-in. Em pote multiway o bounty divide: se outro tambem cobre, voce nao leva o bounty sozinho. Nao pague so pelo bounty se o terceiro jogador ainda pode entrar com mais fichas.",
   "overcall_alguem_allin_e_voce_atras": "com outro jogador tambem pagando, o seu preco melhora, mas o range dos dois e forte. Use os ranges de overcall do app (quiz PKO/overcall) como base."
 },

 "erros_mais_comuns": [
   "C-bet automatica como no heads-up. Em multiway, aposta sem motivo perde.",
   "Jogar top pair kicker fraco por tres ruas.",
   "Pagar no meio (sanduiche) com segundo par ou gutshot.",
   "Blefar o river contra duas pessoas.",
   "Ignorar que o cold caller tem muitos sets em boards medios.",
   "No BB, dar donk bet 'para ver onde esta' com mao media."
 ],
 "nota_erros": "O guia lista 6 erros (o escopo S0 previa 7); transcrevemos fielmente os 6 impressos.",

 "como_estudar": "(1) Jogue as maos do treino de c-bet e turn (heads-up) e compare a frequencia de aposta com estas faixas: a diferenca e o 'custo' de ter mais um jogador. (2) Revise maos reais multiway no analisador do app e marque quem estava no meio. (3) Se houver acesso a um solver 3-way, os spots desta lista sao os primeiros a resolver.",
 "fontes_das_premissas": "solves heads-up do TexasSolver (BTN vs BB 25bb e 40bb, 100 flops), ranges pre-flop do HRC usados no NVT Range Lab, e principios gerais de teoria de potes multiway. Faixas de frequencia sao estimativas de orientacao."
}

with io.open(OUT, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print("ok ->", OUT)
