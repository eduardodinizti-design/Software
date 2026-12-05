"""TESTE OFFLINE / SINTETICO do nucleo de captura do X-Poker (capturar_xpoker_net.XPokerFeed).

HONESTIDADE: tudo aqui e SINTETICO. Montamos mensagens protobuf com os PROPRIOS tipos de mesa do
X-Poker (xpoker_proto), framamos como WebSocket binario (xpoker_ws.build_frame), PARTIMOS o stream
em fragmentos arbitrarios (simulando o que o onLeave do SSL_read entregaria em pedacos) e conferimos
que o WSDeframer remonta e o xpoker_proto decodifica. Isto NAO valida o wire REAL do X-Poker (nenhum
byte de rede real foi capturado): prova apenas que a cadeia de-frame->decode->dump esta correta.

Pula se os .pb vendados do X-Poker nao estiverem presentes.
"""
import os
import tempfile
import unittest

import xpoker_ws as WS
import xpoker_proto as X
import capturar_xpoker_net as CAP

HAVE_PB = os.path.isdir(X.PB_DIR) and any(f.endswith(".pb") for f in os.listdir(X.PB_DIR))


def _fragment(data, size):
    """Parte `data` em chunks de `size` bytes (simula leituras fragmentadas do SSL_read)."""
    return [data[i:i + size] for i in range(0, len(data), size)]


@unittest.skipUnless(HAVE_PB, "schemas .pb do X-Poker ausentes")
class XPokerFeedSynthetic(unittest.TestCase):

    def _payloads(self):
        """Tres mensagens de mesa REAIS (tipos), com campos preenchidos p/ nao serializar vazio."""
        rb = X.get_class("pk.TexasRoundBeginBRC")(round=2, board_cards=[11, 22, 33]).SerializeToString()
        sh = X.get_class("pk.TexasSelfHandBRC")(hands=[41, 42]).SerializeToString()
        ac = X.get_class("pk.TexasGameActionBRC")(
            hand_id="h1", action=1, action_chips=600, remaining_chips=5000, seat_id=3).SerializeToString()
        return [("pk.TexasRoundBeginBRC", rb), ("pk.TexasSelfHandBRC", sh),
                ("pk.TexasGameActionBRC", ac)]

    def test_deframe_remonta_e_decodifica_fragmentado(self):
        pays = self._payloads()
        # stream WS binario (server->client = DESMASCARADO), com 1 frame ping no meio (controle)
        stream = b""
        stream += WS.build_frame(pays[0][1], opcode=0x2)
        stream += WS.build_frame(b"\x01\x02", opcode=0x9)          # ping (controle, nao-binario-util)
        stream += WS.build_frame(pays[1][1], opcode=0x2)
        stream += WS.build_frame(pays[2][1], opcode=0x2)

        feed = CAP.XPokerFeed(sink=None)                           # sem sink: so de-frame+decode
        got = []
        for chunk in _fragment(stream, 3):                        # fragmenta BEM fino (3 bytes)
            got.extend(feed.feed(chunk))

        self.assertEqual(len(got), 3, "deveria remontar exatamente os 3 payloads binarios")
        self.assertEqual(feed.stats["binary"], 3)
        self.assertGreaterEqual(feed.stats["control"], 1, "o frame ping deve contar como controle")
        # cada payload binario deve ter o TIPO CERTO entre os candidatos que try_decode achou
        for (name, _payload), (_pl, types) in zip(pays, got):
            self.assertIn(name, types, "%s nao foi identificado (achou %s)" % (name, types))
        self.assertEqual(feed.stats["decoded"], 3)

    def test_payload_remontado_e_identico_ao_original(self):
        _name, payload = self._payloads()[0]
        stream = WS.build_frame(payload, opcode=0x2)
        feed = CAP.XPokerFeed(sink=None, decode=False)            # so de-frame
        out = []
        for chunk in _fragment(stream, 1):                        # 1 byte por vez (fragmentacao maxima)
            out.extend(feed.feed(chunk))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0][0], payload, "o payload remontado byte-a-byte deve ser identico")

    def test_sink_bounded_grava_e_capa(self):
        pays = self._payloads()
        stream = b"".join(WS.build_frame(p, opcode=0x2) for _n, p in pays)
        with tempfile.TemporaryDirectory() as td:
            # teto baixo DE PROPOSITO (max_msgs=2) p/ provar o bounded (LEI: nao baixar threshold
            # p/ passar — aqui o teto baixo e justamente o que o teste exige comprovar).
            sink = CAP.BoundedRawSink(out_dir=td, max_msgs=2)
            feed = CAP.XPokerFeed(sink=sink)
            for chunk in _fragment(stream, 5):
                feed.feed(chunk)
            self.assertEqual(sink.msgs_written, 2, "deveria gravar 2 e capar no 3o")
            self.assertTrue(sink.capped, "o sink deve marcar capped ao atingir o teto")
            sink.close()
            self.assertTrue(os.path.exists(sink.bin_path))
            self.assertTrue(os.path.exists(sink.jsonl_path))
            # o .bin tem [len u32][bytes] por registro: 2 registros
            import struct
            raw = open(sink.bin_path, "rb").read()
            n, off, recs = len(raw), 0, 0
            while off + 4 <= n:
                ln = struct.unpack_from("<I", raw, off)[0]
                off += 4 + ln
                recs += 1
            self.assertEqual(recs, 2)


if __name__ == "__main__":
    unittest.main()
