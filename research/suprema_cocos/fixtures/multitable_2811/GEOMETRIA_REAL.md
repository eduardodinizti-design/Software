# Geometria real da Suprema multi-mesa (capturado 28/11/2026, sessão viva)

Janela: hwnd único, client = **1662 x 738** em tela (3,37). 1 instância (1 PID).

## Layout REAL (NÃO são 4 retratos iguais)
- **Lobby** ocupa a coluna da ESQUERDA (~0..415px): Clube dos Vaqueiros, JACKPOT, abas TODAS/MINHAS/SPIN/CASH. `coluna0_eh_lobby.png` prova.
- **2 mesas LARGAS** à direita (~623px cada, oval landscape, altura cheia), NÃO retratos 9:16. `duas_mesas_direita.png`.
  - Mesa esq: ID `112814625_99251007571_52491` (board KsQc...), "Mesa 7".
  - Mesa dir: ID `112814625_32651007426_49...` (Bounty), "Mesa 1".
- Total ~ 415 + 623 + 623 ≈ 1662.

## Por que o clique caiu no Lobby (bug 28/11)
- `suprema_click.columns_from_size` = round(1662/(738*0.5625)) = **4** (BOGUS: assume 4 retratos).
- `_tile_rect` divide em 4 colunas iguais de 415px a partir de x=0 -> coluna 0 = Lobby.
- `suprema_tile_binder.read_tile_ids` recorta essas 4 colunas erradas -> OCR do ID lê **0 colunas**.
- `suprema_agente._room_index`: binder sem mapa -> (ANTES) fallback por ordem mandava 1ª sala p/ coluna 0 = LOBBY -> clique de Fold (frac 0.185/0.95) no Lobby.
- BLINDADO 28/11: fallback de ordem removido -> ABSTÉM quando binder sem mapa (sit-out, não clica errado).

## O que falta (fix de geometria)
O modelo "N colunas iguais de retrato 9:16" não serve. Precisa LOCALIZAR cada mesa por visão
(o texto "ID: 112814625_..." no feltro, OU o oval verde) e mapear roomID -> rect REAL, agnóstico a:
Lobby presente, nº de mesas (2/3/4), e mesas largas vs retrato. TABLE_ASPECT/_tile_rect/columns_from_size
precisam ser repensados p/ este layout. Validar contra os PNGs deste fixture.
