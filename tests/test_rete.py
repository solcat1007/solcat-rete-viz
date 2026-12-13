# -*- coding: utf-8 -*-
"""solcat-rete-viz 单元测试"""
import unittest
from rete_engine import Pattern, ProductionRule, ReteNetwork, WME, build_demo_network, run_benchmark


class TestReteNetwork(unittest.TestCase):
    def test_alpha_and_beta_prefix_sharing(self):
        net = build_demo_network()
        st = net.stats()
        # 4 rules have 4 + 4 + 3 + 2 = 13 raw patterns, but share 电源灯==亮, 风扇==转, 画面==无信号!
        self.assertEqual(st["raw_patterns"], 13)
        self.assertEqual(st["shared_alpha_nodes"], 8)
        # Prefix (电源灯==亮 AND 风扇==转 AND 画面==无信号) is shared across HW-01 & HW-02!
        self.assertLess(st["shared_join_nodes"], st["raw_patterns"])

    def test_incremental_assert_and_retract(self):
        net = build_demo_network()
        f1 = WME("电源灯", "亮")
        f2 = WME("风扇", "转")
        f3 = WME("画面", "无信号")
        f4 = WME("蜂鸣", "1长2短")

        for f in (f1, f2, f3):
            net.assert_fact(f)
        self.assertEqual(len(net.agenda), 0)

        net.assert_fact(f4)
        self.assertEqual(len(net.agenda), 1)
        self.assertEqual(net.agenda[0].rule.id, "HW-01")

        # Retracting f2 must immediately retract HW-01 from agenda without resetting network
        net.retract_fact(f2)
        self.assertEqual(len(net.agenda), 0)

        # Re-asserting f2 restores HW-01 activation from preserved alpha/beta memories
        net.assert_fact(f2)
        self.assertEqual(len(net.agenda), 1)
        self.assertEqual(net.agenda[0].rule.id, "HW-01")

    def test_benchmark_outperforms_naive_scan(self):
        res = run_benchmark(100)
        self.assertGreater(res["evaluation_reduction_ratio"], 5.0)
        self.assertGreater(res["matched_activations"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
