"""Testes do gravador de evidência (suprema_evidence): foco no save_abstain_shot (achado 02/12 —
instrumentar a abstenção da visão p/ provar falso-negativo). Usa _grab/_rect injetados = sem tela real."""
import os
import tempfile
import unittest

from PIL import Image

import suprema_evidence as EV


def _fake_grab(l, t, w, h):
    return Image.new('RGB', (w, h), (20, 20, 20))


_DET_BAR = {'state': 'ACTION_BAR', 'n_boxes': 3, 'confident': True,
            'boxes': [{'box': [10, 900, 120, 60], 'color': 'red', 'center': (70, 930)},
                      {'box': [150, 900, 120, 60], 'color': 'green', 'center': (210, 930)},
                      {'box': [290, 900, 120, 60], 'color': 'orange', 'center': (350, 930)}]}
_DET_NONE = {'state': 'NONE', 'boxes': [], 'reason': 'NO_BUTTON_ROW', 'n_boxes': 0}


class SaveAbstainShotTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def _n_png(self):
        return len([f for f in os.listdir(self.d) if f.endswith('.png')])

    def test_salva_frame_com_barra_detectada(self):
        p = EV.save_abstain_shot(0, _DET_BAR, {'act': 'raise', 'why': 'NO_ACTION_UI', 'tagfs': 'c0'},
                                 outdir=self.d, _rect=(0, 0, 600, 1000), _grab=_fake_grab)
        self.assertTrue(p and os.path.exists(p))
        self.assertIn('raise', os.path.basename(p))

    def test_salva_frame_state_none(self):
        # O caso mais importante: NONE (visão não achou barra) — prova se era mesmo sem barra.
        p = EV.save_abstain_shot(0, _DET_NONE, {'act': 'check', 'tagfs': 'c0'},
                                 outdir=self.d, _rect=(0, 0, 600, 1000), _grab=_fake_grab)
        self.assertTrue(p and os.path.exists(p))

    def test_cap_de_arquivos_para_de_gravar(self):
        for _ in range(5):
            EV.save_abstain_shot(0, _DET_BAR, {'act': 'raise', 'tagfs': 'c0'},
                                 outdir=self.d, _rect=(0, 0, 600, 1000), _grab=_fake_grab, max_files=2)
        self.assertLessEqual(self._n_png(), 2)

    def test_det_vazio_nao_lanca(self):
        # det None / sem boxes não pode derrubar (best-effort).
        p = EV.save_abstain_shot(0, None, {'act': 'all_in', 'tagfs': 'c0'},
                                 outdir=self.d, _rect=(0, 0, 600, 1000), _grab=_fake_grab)
        self.assertTrue(p and os.path.exists(p))


if __name__ == '__main__':
    unittest.main()
