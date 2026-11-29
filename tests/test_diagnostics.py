import unittest

from server.diagnostics import analyze_metrics


class DiagnosticsTests(unittest.TestCase):
    def test_empty_measurements_wait_for_agent(self):
        findings = analyze_metrics(None)
        self.assertEqual(findings[0]["level"], "info")

    def test_normal_measurements_are_healthy(self):
        findings = analyze_metrics({
            "latency_ms": 35,
            "packet_loss_pct": 0.2,
            "cpu_pct": 40,
        })
        self.assertEqual(findings[0]["level"], "ok")

    def test_high_latency_and_cpu_raise_findings(self):
        findings = analyze_metrics({
            "latency_ms": 250,
            "packet_loss_pct": 0.1,
            "cpu_pct": 92,
        })
        titles = {item["title"] for item in findings}
        self.assertIn("지연 시간 높음", titles)
        self.assertIn("에이전트 CPU 사용량 높음", titles)

    def test_udp_sequence_loss_is_reported(self):
        findings = analyze_metrics({
            "latency_ms": 40,
            "packet_loss_pct": 0.1,
            "cpu_pct": 30,
        }, udp_loss_rate=5.0)
        self.assertIn("패킷 손실 감지", {item["title"] for item in findings})


if __name__ == "__main__":
    unittest.main()
