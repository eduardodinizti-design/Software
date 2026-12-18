"""F47 — monta o pack CANDIDATO (conserto do limp-trap no SB first-in) e o A/B por nó.

SEGURANÇA (inegociável): o pack VIVO é SÓ-LEITURA. Este script LÊ o vivo, LÊ os HRC brutos
(reingestão corrigida) e ESCREVE um pack candidato num caminho LOCAL do worktree. NUNCA
escreve no vivo. O conteúdo candidato ainda passa pela RÉGUA antes de valer.

Para cada nó VIVO (validated=True) `open_raise:SB`, procura o nó corrigido reingerido pela
MESMA chave e o SUBSTITUI (freq/actions/ev corrigidos, com `limp` e fold REAL), preservando
id/context/validated e rotulando a proveniência F47. Os nós `sb_first_in` do vivo são
REMOVIDOS (absorvidos no open_raise:SB — uma cópia canônica só). O A/B enumera cada nó alterado.

Uso: python -I build_candidate_f47.py
"""
import json
import os

import hrc_ingest as hi
import promover_ranges as pr

ROOT = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.join(os.path.dirname(ROOT), 'nvt-ranges-validados.json')   # pasta PAI, SÓ-LEITURA
HRC_DIR = (r'C:\Meus Projetos\Aplicativos'
           r'\range-coach-pro-356340d98ec068ef07fd3d6221bdc5c53bf4dff7\public\solver\hrc')
CAND = os.path.join(ROOT, 'candidate', 'nvt-ranges-validados.candidate.json')
AB = os.path.join(ROOT, 'candidate', 'AB_sb_first_in_f47.json')
HANDS = list(hi.HANDS)


def _f(node, act, hand, order=HANDS):
    """Lê a freq de `act` para `hand` na ORDEM do nó (default = hi.HANDS). Os nós HRC
    promovidos estão em hi.HANDS; os autorais, na ordem global do pack (ver abaixo)."""
    fa = (node.get('freq') or {}).get(act)
    if not fa:
        return 0.0
    i = order.index(hand)
    return round(fa[i], 4) if i < len(fa) else 0.0


def _reindex_to(arr, src_order, dst_order):
    """Reordena um array de 169 de `src_order` para `dst_order` por STRING de mão.
    Necessário porque o pack VIVO indexa TODO nó pela sua ordem global (dst_order),
    mas o ingestor HRC produz em hi.HANDS (src_order) — ver bug de ordem no laudo F47."""
    pos = {h: k for k, h in enumerate(src_order)}
    return [float(arr[pos[h]]) for h in dst_order]


def main():
    assert os.path.abspath(CAND) != os.path.abspath(LIVE), 'NUNCA escrever no vivo'
    with open(LIVE, encoding='utf-8') as fh:
        live = json.load(fh)                                   # LEITURA do vivo
    pack_order = live['hands']                                 # ordem global do pack (autoral)
    hi_order = list(hi.HANDS)                                  # ordem dos nós HRC ingeridos
    import glob
    paths = sorted(p for p in glob.glob(os.path.join(HRC_DIR, '*.json'))
                   if os.path.basename(p) != 'manifest.json')
    study = hi.build_pack(paths)                               # reingestão CORRIGIDA
    # Casa por ID EXATO (fonte HRC): id = `{source}:open_raise:SB:_:{spread}`. Só os nós
    # HRC-promovidos (id começa com 'hrc_') casam — os 55 nós AUTORAIS (origin=None) do Eduardo
    # NÃO têm esse id e ficam INTOCADOS (b01/b02: validado = autoridade; não contaminados).
    fixed = {n['id']: n for n in study['nodes']
             if n['spot'] == 'open_raise' and n['hero'] == 'SB'}
    # irmãos sb_first_in a remover: só os da MESMA fonte de um open_raise:SB substituído.
    replaced_sources = set()

    out_nodes, ab, replaced, skipped_sbfi, dropped_sbfi = [], [], 0, [], 0
    # 1ª passada: substitui os open_raise:SB HRC contaminados e anota as fontes tocadas.
    for n in live['nodes']:
        if (n.get('spot') == 'open_raise' and n.get('hero') == 'SB'
                and n.get('validated') and n.get('id') in fixed):
            fx = fixed[n['id']]                                # corrigido, em hi.HANDS
            replaced_sources.add(n.get('source'))
            new = dict(n)
            new.pop('outOfRange', None)                        # índices hi-order obsoletos
            new['actions'] = list(fx['actions'])
            new['legalActions'] = list(fx.get('legalActions') or fx['actions'])
            # REINDEXA hi.HANDS -> ordem do pack (senão o advisor lê a mão errada; bug de ordem).
            new['freq'] = {a: _reindex_to(fx['freq'][a], hi_order, pack_order) for a in fx['actions']}
            if fx.get('ev'):
                new['ev'] = {a: _reindex_to(v, hi_order, pack_order) for a, v in fx['ev'].items()}
            new['origin'] = 'HRC_sb_first_in_reconciled'
            new['f47_limp_fix'] = dict(
                was_origin=n.get('origin'),
                note='limp-trap corrigido (resíduo era fold -> agora LIMP+fold_real) '
                     'E reindexado hi.HANDS->ordem_do_pack (bug de ordem HRC)')
            out_nodes.append(new)
            replaced += 1
            # A/B em termos SEMÂNTICOS (por nome de mão): antigo em hi-order, corrigido (fx) em
            # hi-order — ambos lidos com hi.HANDS. Mostra fold(antes) -> limp/fold_real(depois).
            row = dict(id=n['id'], stack=(n.get('context') or {}).get('stack'),
                       mode=(n.get('context') or {}).get('mode'),
                       spread=n.get('spread'), hands={})
            for h in ('AA', 'KK', 'QQ', 'JJ', 'AKs', 'AKo', '72o'):
                row['hands'][h] = dict(
                    before=dict(fold=_f(n, 'fold', h), raise_=_f(n, 'raise', h),
                                all_in=_f(n, 'all_in', h)),
                    after=dict(fold=_f(fx, 'fold', h), limp=_f(fx, 'limp', h),
                               raise_=_f(fx, 'raise', h), all_in=_f(fx, 'all_in', h)))
            ab.append(row)
        else:
            out_nodes.append(n)

    # 2ª passada: dos sb_first_in (todos HRC, peso morto), REMOVE só os cuja FONTE teve o
    # open_raise:SB substituído (absorvidos — uma cópia canônica). Os demais ficam (não toco
    # família que não consertei); seguem mortos, nenhum consumidor os lê.
    final = []
    for n in out_nodes:
        if n.get('spot') == 'sb_first_in':
            if n.get('source') in replaced_sources:
                dropped_sbfi += 1
                continue
            skipped_sbfi.append(n.get('id'))
        final.append(n)

    cand = dict(live)
    cand['nodes'] = final
    cand.setdefault('f47', {})['limp_trap_fix'] = dict(
        replaced_open_raise_SB=replaced, dropped_sb_first_in=dropped_sbfi,
        sb_first_in_kept_other_family=len(skipped_sbfi))
    os.makedirs(os.path.dirname(CAND), exist_ok=True)
    with open(CAND, 'w', encoding='utf-8') as fh:
        json.dump(cand, fh, ensure_ascii=False)
    with open(AB, 'w', encoding='utf-8') as fh:
        json.dump(dict(replaced=replaced, dropped_sb_first_in=dropped_sbfi,
                       sb_first_in_kept_other_family=skipped_sbfi, rows=ab),
                  fh, ensure_ascii=False, indent=1)
    print('VIVO (só-leitura):', LIVE)
    print('CANDIDATO (local):', CAND)
    print('nós vivo: %d | candidato: %d' % (len(live['nodes']), len(final)))
    print('open_raise:SB HRC substituídos: %d | sb_first_in removidos: %d | sb_first_in mantidos (outra família): %d'
          % (replaced, dropped_sbfi, len(skipped_sbfi)))
    # resumo do blast radius: quantos tinham premium fold>0.05 antes
    prem = sum(1 for r in ab if any(r['hands'][h]['before']['fold'] > 0.05
                                    for h in ('AA', 'KK', 'QQ')))
    print('dos substituídos, com premium(AA/KK/QQ) fold>0.05 ANTES:', prem)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
