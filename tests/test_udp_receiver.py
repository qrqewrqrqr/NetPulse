import json
import unittest

from server.app import NetPulseState


class UdpReceiverTests(unittest.TestCase):
    def setUp(self):
        self.state = NetPulseState()
        self.addr = ("127.0.0.1", 40000)

    def packet(self, seq):
        return json.dumps({
            "type": "telemetry",
            "device_id": "test-device",
            "seq": seq,
            "timestamp": 1000 + seq,
            "latency_ms": 20.5,
            "packet_loss_pct": 0.1,
            "bandwidth_mbps": 75.0,
            "cpu_pct": 30.0,
        }).encode()

    def test_sequence_gap_is_counted_as_estimated_loss(self):
        self.state.process_udp(self.packet(1), self.addr)
        self.state.process_udp(self.packet(4), self.addr)
        self.assertEqual(self.state.stats["udp_datagrams_received"], 2)
        self.assertEqual(self.state.stats["udp_estimated_lost"], 2)

    def test_malformed_datagram_is_counted_and_ignored(self):
        self.state.process_udp(b"not-json", self.addr)
        self.assertEqual(self.state.stats["udp_malformed"], 1)
        self.assertEqual(self.state.stats["udp_datagrams_received"], 0)


if __name__ == "__main__":
    unittest.main()
