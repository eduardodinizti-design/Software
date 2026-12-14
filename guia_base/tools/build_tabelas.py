#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Transcricao FIEL das tabelas de solver/teoria do guia pos-flop NVT -> tabelas_solver.json.
Valores lidos por coordenadas (PyMuPDF), conferidos contra o texto -layout."""
import json, io

OUT = r"C:/NVT_NEXT/wt-guia-base/guia_base/tabelas_solver.json"

data = {
 "fonte": "guia-posflop-completo-nvt.pdf",
 "metodo": "transcricao fiel por coordenadas (PyMuPDF); conferida contra pdftotext -layout",
 "nota_geral": "SOLVER = saida dos solves NVT (BTN vs BB 25bb flop / 40bb flop+turn, 100 flops cada; e pre-flop chip EV 9-max para squeeze e blind war). HEURISTICA = regra escrita. Cada tabela indica proveniencia.",

 "cap1_fundamentos": {
  "1.2_matematica_de_cada_size": {
   "proveniencia": "TEORIA",
   "colunas": ["aposta_pct_do_pote", "o_blefe_precisa_de_fold_em", "defesa_minima_MDF", "equity_para_pagar", "blefes_no_range_de_river"],
   "linhas": [
     ["25%",  "20%", "80%", "17%", "17%"],
     ["33%",  "25%", "75%", "20%", "20%"],
     ["50%",  "33%", "67%", "25%", "25%"],
     ["66%",  "40%", "60%", "28%", "28%"],
     ["75%",  "43%", "57%", "30%", "30%"],
     ["100%", "50%", "50%", "33%", "33%"],
     ["125%", "56%", "44%", "36%", "36%"],
     ["150%", "60%", "40%", "38%", "38%"],
     ["200%", "67%", "33%", "40%", "40%"]
   ],
   "leitura": "Se voce aposta 66% e o vilao folda mais de 40%, o blefe lucra sozinho, sem contar a equity. Se enfrenta 75% no river, precisa ganhar 30%; se o vilao blefa menos de 30% do range de aposta dele, o call perde."
  },
  "1.3_SPR_por_stack_em_pote_de_open_e_call": {
   "proveniencia": "TEORIA",
   "colunas": ["stack_efetivo", "pote_no_flop", "SPR", "o_que_muda"],
   "linhas": [
     ["20-25bb", "~5,5bb", "~3,5-4", "Flop + turn colocam o stack. Top pair bom e overpair nao foldam. Check-raise costuma ser all-in. Draws fortes viram all-in de semiblefe."],
     ["40bb", "~5,5-6,5bb", "~6-7", "Tres apostas (35% / 60% / all-in) colocam o stack. E o stack dos nossos solves: sizes pequenos no flop, grandes no turn."],
     ["100bb", "~6,5-7bb", "~14", "Top pair sozinho nao quer tres ruas grandes. Implied odds e posicao valem muito mais; overbets e slowplays aparecem."]
   ]
  },
  "1.4_classes_de_mao": {
   "proveniencia": "TEORIA",
   "colunas": ["classe", "exemplos", "o_que_ela_quer"],
   "linhas": [
     ["Monstro", "Set, sequencia, flush, full; dois pares no flop.", "Pote grande. Aposta ou check-raise; slowplay so em board seco."],
     ["Forte", "Overpair; top pair com kicker J ou maior; dois pares/trinca em turn e river.", "Valor em duas ou tres ruas, conforme o SPR."],
     ["Media", "Top pair kicker fraco; segundo par; par de mao entre a primeira e a segunda carta.", "Uma ou duas apostas pequenas, ou check para chegar ao showdown. E a mao do bet-check-bet."],
     ["Fraca", "Par baixo, par de mao abaixo do board, A-high.", "Showdown barato. Paga aposta pequena; folda para pressao."],
     ["Draw forte", "Flush draw + par ou gutshot; flush draw de nuts com overcard; duas pontas + flush draw.", "Semiblefe grande ou check-raise; pode ir all-in com stack curto."],
     ["Draw", "Flush draw simples, duas pontas, gutshot com overcard.", "Semiblefe quando ha fold equity; call com posicao e odds."],
     ["Ar", "Sem par e sem draw (pode ter backdoor ou overcards).", "Blefa quando o board e a linha do vilao ajudam; senao desiste."]
   ]
  }
 },

 "cap2_cbet_em_posicao": {
  "40bb_cbet_BTN_por_textura": {
   "proveniencia": "SOLVER", "stack": "40bb", "nota": "pequena = 35% do pote, grande = 55%; BTN vs BB, 100 flops",
   "colunas": ["flop", "check", "aposta_pequena", "aposta_grande"],
   "linhas": [
     ["A-alto", "3%", "26%", "71%"],
     ["K/Q-alto", "20%", "28%", "52%"],
     ["J/T-alto", "24%", "19%", "56%"],
     ["Baixo (9 ou menos)", "27%", "21%", "52%"],
     ["Pareado", "28%", "52%", "20%"],
     ["Monotone", "19%", "2%", "79%"]
   ]
  },
  "40bb_cbet_BTN_por_classe": {
   "proveniencia": "SOLVER", "stack": "40bb",
   "colunas": ["sua_mao", "check", "aposta_pequena", "aposta_grande"],
   "linhas": [
     ["Sequencia ou melhor", "0%", "12%", "88%"],
     ["Trinca / set", "0%", "32%", "68%"],
     ["Dois pares", "0%", "6%", "94%"],
     ["Overpair", "5%", "44%", "52%"],
     ["Top pair kicker bom", "2%", "30%", "68%"],
     ["Top pair kicker fraco", "10%", "27%", "63%"],
     ["Par medio + draw", "3%", "9%", "88%"],
     ["Par medio (2o par)", "36%", "18%", "45%"],
     ["Par baixo + draw", "22%", "15%", "62%"],
     ["Par baixo", "31%", "28%", "41%"],
     ["Combo draw", "5%", "12%", "83%"],
     ["Flush draw", "17%", "16%", "67%"],
     ["Duas pontas", "14%", "17%", "68%"],
     ["Gutshot", "23%", "17%", "59%"],
     ["A-high sem draw", "27%", "34%", "39%"],
     ["2 overcards", "31%", "23%", "46%"],
     ["Sem par, sem draw", "18%", "31%", "51%"]
   ]
  },
  "25bb_cbet_por_textura_e_resposta_BB_ao_size_33pct": {
   "proveniencia": "SOLVER", "stack": "25bb", "nota": "BTN vs BB; SPR ~4",
   "colunas": ["flop", "check", "33%", "50%", "70%", "all-in", "BB_paga", "BB_aumenta", "BB_folda"],
   "linhas": [
     ["A-alto", "0%", "28%", "67%", "5%", "0%", "39%", "4%", "57%"],
     ["K/Q-alto", "25%", "57%", "18%", "0%", "0%", "41%", "17%", "42%"],
     ["J/T-alto", "31%", "49%", "20%", "0%", "0%", "45%", "18%", "38%"],
     ["Baixo (9 ou menos)", "41%", "29%", "28%", "1%", "1%", "52%", "18%", "30%"],
     ["Pareado", "20%", "77%", "3%", "0%", "0%", "13%", "30%", "57%"],
     ["Monotone", "16%", "67%", "17%", "0%", "0%", "55%", "11%", "35%"],
     ["Media dos 100 flops", "23%", "49%", "26%", "1%", "0%", None, None, None]
   ]
  },
  "100bb": {"proveniencia": "HEURISTICA", "nota": "SPR ~14: use dois sizes. 33% em alta frequencia nos boards secos/altos e pareados; 75% polarizado nos boards com draws e nos baixos, com cerca de metade do range em check."}
 },

 "cap6_checkraise_BB_SB": {
  "40bb_BB_contra_cbet_35pct_por_textura": {
   "proveniencia": "SOLVER", "stack": "40bb",
   "colunas": ["flop", "call", "raise", "fold"],
   "linhas": [
     ["A-alto", "33%", "13%", "54%"],
     ["K/Q-alto", "38%", "17%", "44%"],
     ["J/T-alto", "42%", "19%", "39%"],
     ["Baixo (9 ou menos)", "44%", "21%", "35%"],
     ["Pareado", "16%", "22%", "62%"],
     ["Monotone", "47%", "22%", "31%"]
   ]
  },
  "40bb_BB_por_classe_vs_cbet_35pct_raise_4x_e_vs_cbet_55pct_raise_3_3x": {
   "proveniencia": "SOLVER", "stack": "40bb",
   "colunas": ["sua_mao", "vs35_call", "vs35_raise", "vs35_fold", "vs55_call", "vs55_raise", "vs55_fold"],
   "linhas": [
     ["Sequencia ou melhor", "0%", "100%", "0%", "9%", "91%", "0%"],
     ["Trinca / set", "7%", "93%", "0%", "11%", "89%", "0%"],
     ["Dois pares", "0%", "100%", "0%", "6%", "94%", "0%"],
     ["Top pair kicker bom", "17%", "83%", "0%", "18%", "82%", "0%"],
     ["Top pair kicker fraco", "67%", "33%", "0%", "70%", "30%", "0%"],
     ["Par medio + draw", "64%", "36%", "0%", "63%", "37%", "0%"],
     ["Par medio (2o par)", "92%", "8%", "0%", "91%", "7%", "2%"],
     ["Par baixo + draw", "52%", "48%", "0%", "57%", "43%", "0%"],
     ["Par baixo", "85%", "10%", "5%", "70%", "11%", "19%"],
     ["Combo draw", "31%", "69%", "0%", "42%", "58%", "0%"],
     ["Flush draw", "66%", "34%", "0%", "74%", "24%", "2%"],
     ["Duas pontas", "58%", "37%", "5%", "64%", "25%", "11%"],
     ["Gutshot", "43%", "28%", "29%", "37%", "23%", "40%"],
     ["A-high sem draw", "54%", "11%", "35%", "35%", "7%", "59%"],
     ["2 overcards", "33%", "13%", "54%", "24%", "8%", "68%"],
     ["Sem par, sem draw", "4%", "6%", "90%", "2%", "3%", "95%"]
   ]
  }
 },

 "cap15_squeeze": {
  "solver_preflop_frequencia_de_cada_acao_de_quem_pode_dar_squeeze": {
   "proveniencia": "SOLVER", "nota": "chip EV, 9-max. 'squeeze (size)' = frequencia e tamanho do squeeze nao-all-in; 'squeeze total' = squeeze + all-in.",
   "colunas": ["spot", "stack", "fold", "call", "squeeze_freq", "squeeze_size", "all-in", "squeeze_total"],
   "linhas": [
     ["CO abre, BTN paga -> BB", "20bb", "23%", "64%", "3,0%", "6,8bb", "10,0%", "13,0%"],
     ["CO abre, BTN paga -> BB", "30bb", "23%", "64%", "4,6%", "6,8bb", "8,4%", "13,0%"],
     ["CO abre, BTN paga -> BB", "40bb", "23%", "65%", "5,4%", "6,8bb", "6,9%", "12,2%"],
     ["CO abre, BTN paga -> BB", "100bb", "53%", "36%", "10,7%", "12,5bb", "—", "10,7%"],
     ["CO abre, BTN paga -> SB", "20bb", "85%", "—", "1,3%", "5,8bb", "14,0%", "15,3%"],
     ["CO abre, BTN paga -> SB", "30bb", "85%", "—", "2,4%", "5,8bb", "12,9%", "15,3%"],
     ["CO abre, BTN paga -> SB", "40bb", "85%", "—", "4,8%", "5,8bb", "10,0%", "14,7%"],
     ["CO abre, BTN paga -> SB", "100bb", "88%", "—", "12,2%", "12,5bb", "—", "12,2%"],
     ["UTG abre, BTN paga -> BB", "20bb", "35%", "57%", "2,1%", "6,8bb", "6,1%", "8,1%"],
     ["UTG abre, BTN paga -> BB", "30bb", "39%", "54%", "4,2%", "6,8bb", "3,6%", "7,7%"],
     ["UTG abre, BTN paga -> BB", "40bb", "38%", "55%", "5,4%", "6,8bb", "1,7%", "7,1%"],
     ["UTG abre, BTN paga -> BB", "100bb", "69%", "25%", "6,0%", "12,5bb", "—", "6,0%"],
     ["HJ abre, CO paga -> BTN", "20bb", "89%", "—", "1,6%", "5bb", "9,3%", "11,0%"],
     ["HJ abre, CO paga -> BTN", "30bb", "89%", "—", "2,9%", "5bb", "8,4%", "11,3%"],
     ["HJ abre, CO paga -> BTN", "40bb", "89%", "—", "6,2%", "5bb", "5,1%", "11,3%"],
     ["HJ abre, CO paga -> BTN", "100bb", "88%", "—", "11,7%", "10bb", "—", "11,7%"],
     ["UTG abre, HJ paga -> BTN", "20bb", "93%", "—", "1,4%", "5bb", "6,0%", "7,4%"],
     ["UTG abre, HJ paga -> BTN", "30bb", "92%", "—", "3,2%", "5bb", "4,4%", "7,6%"],
     ["UTG abre, HJ paga -> BTN", "40bb", "93%", "—", "5,5%", "5bb", "1,8%", "7,3%"],
     ["UTG abre, HJ paga -> BTN", "100bb", "93%", "—", "7,2%", "10bb", "—", "7,2%"]
   ]
  },
  "construcao_por_stack": {
   "proveniencia": "HEURISTICA (resumo do solver)",
   "20bb": "Squeeze quase todo all-in (AA as vezes usa o size pequeno para induzir). Pares 55-JJ, AJo+, AT suited+ e KQs empurram; das blinds contra CO+BTN o range abre mais (Ax suited, 44, suited broadways).",
   "30bb": "Ainda ha mais all-in do que squeeze de tamanho. O size pequeno fica com AA/KK e alguns Ax suited.",
   "40bb": "Divide. Squeeze de tamanho com as premiums (QQ+, AKs) e parte dos Ax suited; all-in com 99-JJ, AKo, AQ e suited broadways, que nao querem jogar pote de 3bet fora de posicao contra dois.",
   "100bb": "So squeeze de tamanho (10-12,5bb), e mais linear: TT+, AQ+, AJs, KQs, suited broadways, 77-99 em posicao, e poucos blefes de Ax suited baixo. O BB folda bem mais: paga caro fora de posicao."
  },
  "contra_o_squeeze": {
   "proveniencia": "HEURISTICA",
   "voce_abriu": "Continue com o topo (4bet/all-in com QQ+ e AK; AA as vezes so paga para manter o caller) e pague com pares medios e suited fortes quando o stack da preco. Folde o fundo do range de open: ainda ha o caller atras.",
   "voce_pagou_o_open": "Seu range e capado. Continue com 99-JJ, AQs, AJs, KQs e as armadilhas; folde suited connectors e pares baixos contra squeeze grande."
  },
  "prescricao_de_size_no_jogo_real": {
   "proveniencia": "HEURISTICA",
   "nota_arvore": "Na arvore o size do squeeze e o mesmo do 3bet normal. No jogo, use maior: em posicao, 3x o open + 1 open por caller; fora de posicao, 4x + 1 por caller."
  }
 },

 "cap16_blind_war": {
  "solver_preflop_SB_vs_BB_pct_das_maos": {
   "proveniencia": "SOLVER", "nota": "chip EV; blind war SB vs BB",
   "colunas": ["no", "acao", "25bb", "40bb", "100bb"],
   "linhas": [
     ["SB abre a acao", "Fold", "12%", "11%", "10%"],
     ["SB abre a acao", "Limp", "60%", "65%", "77%"],
     ["SB abre a acao", "Raise", "18%", "23%", "12%"],
     ["SB abre a acao", "All-in", "10%", "1%", "—"],
     ["BB contra o limp", "Check", "65%", "59%", "58%"],
     ["BB contra o limp", "Isola", "33%", "41%", "42%"],
     ["BB contra o limp", "All-in", "2%", "—", "—"],
     ["SB contra o isolamento", "Limp-fold", "34%", "32%", "48%"],
     ["SB contra o isolamento", "Limp-call", "54%", "56%", "42%"],
     ["SB contra o isolamento", "Limp-raise", "—", "—", "10%"],
     ["SB contra o isolamento", "Limp-shove", "12%", "12%", "—"],
     ["BB contra o raise do SB", "Fold", "3%", "—", "28%"],
     ["BB contra o raise do SB", "Call", "84%", "87%", "60%"],
     ["BB contra o raise do SB", "3bet", "7%", "13%", "12%"],
     ["BB contra o raise do SB", "All-in", "6%", "—", "—"]
   ]
  },
  "sizes_na_arvore": {
   "proveniencia": "SOLVER",
   "25bb": "raise 2bb · iso 3bb",
   "40bb": "raise 2bb · iso 3bb",
   "100bb": "raise 3,5bb · iso 4bb"
  }
 }
}

with io.open(OUT, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
print("ok ->", OUT)
