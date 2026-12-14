"""Registro de TAGS MANUAIS por jogador (uid -> tag) — [[nvt-exploit-anti-bot-pppoker]].

A marcação é NOSSA e MANUAL (Eduardo decide — [[nvt-autoridade-eduardo-decide]]): durante o
grind o Henrique marca o uid com uma etiqueta ('bote', 'station', 'bom', 'nvt', ou QUALQUER
tag nova que o Eduardo criar) e é a etiqueta que define o plano (via `tag_plan`). A auto-
detecção (`bot_exploit.detect_bot`) só SUGERE; quem grava é esta marcação manual.

Persistente em JSON (logs/player_tags.json por padrão). Puro armazenamento: não lê tela,
não clica, não decide poker. A camada de marcar clicando no HUD ao vivo pluga aqui depois.

    store = TagStore.load()
    store.set('11592929', 'bote', note='limp-reraise clássico', nickname='Zé', color='roxo')
    store.get('11592929')            # {'tag':'bote','note':...,'color':'roxo','nickname':...,...}
    store.tag_of('11592929')         # 'bote'
    store.color_of('11592929')       # 'roxo'
    store.color_hex('11592929')      # '#8e4ec6' (resolve o preset -> hex p/ pintar a caixa)
    store.by_tag('bote')             # ['11592929', ...]
    store.save()

A COR é a LEITURA do Eduardo (LEI DAS CORES, portada do Cash — definida 11/12/2026): não é só
visual — a cor que o Eduardo marca é o perfil do jogador, e vale como leitura firme na hora (o
olho dele em 5-10 mãos, não o algoritmo). O MAPA DAS CORES é LEI:
    🟡 amarelo = BOT (adversário bot)
    🔴 vermelho = AMIGO (sistema anticolisão ativo contra ele)
    🟣 roxo = FISH (alvo — dispara a linha de valor forte)
    🔵 azul = JOGADOR BOM / REGULAR (jogo-base com respeito, sem inventar exploit)
    🟠 laranja = MANÍACO / LAG (ordem Eduardo 12/12: deltas pré-flop vs maniac + perfil lag pós)
    ⬜ cinza = DURINHO / NIT (ordem Eduardo 12/12: deltas pré-flop vs nit + perfil nit pós)
    🟢 verde = RESERVADO (sem papel ainda)
ATENÇÃO (ordem Camille 12/12): "não-tagueado" (sem registro / `color_of`=None, desconhecido ->
ranges padrão) É DIFERENTE de "tag cinza" (durinho, marcado à mão). O store já distingue:
`color_of` devolve None p/ não-tagueado e 'cinza' SÓ quando marcado à mão.

As cores vivem em COLOR_PRESETS (nome -> hex). O campo aceita um nome de preset ('roxo') ou um
hex livre ('#ff0000') — armazenado como veio (minúsculo); `color_hex` resolve o preset p/ desenhar.

SOMBRA (Fase 1): esta é só a CAMADA DE DADOS. A cor vira perfil num resolver PURO
(`tag_profile`); a fiação na DECISÃO viva (precedência da cor sobre o stat) é Fase 4.
"""
from __future__ import annotations

import json
import os
import time

DEFAULT_PATH = os.path.join('logs', 'player_tags.json')

# LEI DAS CORES (Eduardo, 11/12/2026; portada do Cash em 13/12): nome -> hex. A cor É a leitura
# (perfil) do jogador — marcada manualmente pelo Eduardo, AUTORIDADE sobre qualquer classificação
# automática futura. Hex idênticos aos do Cash (cash/hands/player_tags.py).
COLOR_PRESETS = {
    "amarelo": "#f5d90a",    # BOT (adversário bot)
    "vermelho": "#e5484d",   # AMIGO (sistema anticolisão ativo contra ele)
    "roxo": "#8e4ec6",       # FISH (alvo)
    "azul": "#4a7dff",       # JOGADOR BOM / REGULAR
    "laranja": "#f76b15",    # MANÍACO / LAG (Eduardo 12/12)
    "cinza": "#8b8d98",      # DURINHO / NIT (Eduardo 12/12; marcado à mão ≠ não-tagueado=None)
    "verde": "#30a46c",      # reservado (sem papel na lei atual — hex mantido p/ não quebrar dados)
}

# Descrição (perfil) de cada cor — p/ a legenda do popup de perfil. Fiel à LEI DAS CORES.
COLOR_LABELS = {
    "amarelo": "Bot",
    "vermelho": "Amigo (anticolisão)",
    "roxo": "Fish",
    "azul": "Jogador bom / Regular",
    "laranja": "Maníaco (LAG)",
    "cinza": "Durinho (nit)",
    "verde": "Reservado",
}


def _norm_uid(uid):
    return str(uid).strip()


def _norm_tag(tag):
    """Normaliza a etiqueta: minúscula, sem espaços nas bordas. Mantém a tag como o Eduardo
    escreveu (livre); os ALIASES conhecidos ('bot'->'bote' etc.) ficam no `tag_plan`."""
    return str(tag).strip().lower()


def _norm_color(color):
    """Normaliza a cor: minúscula, sem espaços. Aceita nome de preset ('vermelho') ou hex
    livre ('#ff0000'). String vazia -> None (limpa a cor)."""
    c = str(color).strip().lower()
    return c or None


class TagStore:
    def __init__(self, data=None, path=DEFAULT_PATH):
        self._data = dict(data or {})
        self.path = path

    # ---- leitura ----
    def get(self, uid):
        """Registro do uid ou None. {'tag','note','color','nickname','source','updated'}."""
        return self._data.get(_norm_uid(uid))

    def tag_of(self, uid):
        r = self.get(uid)
        return r.get('tag') if r else None

    def color_of(self, uid):
        """Cor (nome do preset ou hex) marcada no uid, ou None. None = NÃO-TAGUEADO (≠ 'cinza')."""
        r = self.get(uid)
        return r.get('color') if r else None

    def color_hex(self, uid):
        """Cor RESOLVIDA em hex p/ pintar a caixa: preset -> hex de COLOR_PRESETS; hex livre
        volta como veio; sem cor -> None."""
        c = self.color_of(uid)
        if not c:
            return None
        return COLOR_PRESETS.get(c, c)

    def color_label(self, uid):
        """Rótulo humano da cor (p/ a legenda): preset -> COLOR_LABELS; hex/desconhecido volta
        como veio; sem cor -> None."""
        c = self.color_of(uid)
        if not c:
            return None
        return COLOR_LABELS.get(c, c)

    def nickname_of(self, uid):
        """Apelido (texto livre) do uid, ou None."""
        r = self.get(uid)
        return r.get('nickname') if r else None

    def note_of(self, uid):
        """Nota (texto livre) do uid, ou ''."""
        r = self.get(uid)
        return (r.get('note') or '') if r else ''

    def all(self):
        return dict(self._data)

    def by_tag(self, tag):
        t = _norm_tag(tag)
        return [uid for uid, r in self._data.items() if r.get('tag') == t]

    def tags_in_use(self):
        return sorted({r['tag'] for r in self._data.values() if r.get('tag')})

    # ---- escrita ----
    def set(self, uid, tag=None, *, note=None, color=None, nickname=None, source='manual'):
        """Marca/atualiza o uid com etiqueta/cor/nota/apelido. Retorna o registro gravado.

        Cada campo NÃO informado (None) PRESERVA o valor anterior — assim dá p/ só trocar a
        cor, ou só a nota, sem apagar o resto. Para LIMPAR a cor, passe color='' (vira None);
        idem nickname=''. `tag` continua posicional (compatível com set(uid, 'bote'))."""
        uid = _norm_uid(uid)
        prev = self._data.get(uid) or {}
        rec = dict(
            tag=_norm_tag(tag) if tag is not None else prev.get('tag'),
            note=str(note) if note is not None else (prev.get('note') or ''),
            color=_norm_color(color) if color is not None else prev.get('color'),
            nickname=(nickname or None) if nickname is not None else prev.get('nickname'),
            source=source,
            updated=time.strftime('%Y-%m-%dT%H:%M:%S'),
        )
        self._data[uid] = rec
        return rec

    def remove(self, uid):
        """Remove a marcação do uid. Retorna True se existia."""
        return self._data.pop(_norm_uid(uid), None) is not None

    # ---- persistência ----
    @classmethod
    def load(cls, path=DEFAULT_PATH):
        try:
            with open(path, encoding='utf-8') as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            data = {}
        return cls(data if isinstance(data, dict) else {}, path=path)

    def save(self, path=None):
        p = path or self.path
        os.makedirs(os.path.dirname(p) or '.', exist_ok=True)
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(self._data, fh, ensure_ascii=False, indent=1, sort_keys=True)
        return p
