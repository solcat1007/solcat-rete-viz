#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SOLCAT Rete Engine — 零依赖 Rete 网络编译器与增量模式匹配内核
==============================================================
完整实现 Charles Forgy (1979) 经典 Rete 算法核心结构：
  • Alpha 网络节点共享 (Structural Alpha Node Sharing)：相同单事实测试在全网只编译一次
  • Alpha Memory (α-记忆区)：缓存通过单属性条件过滤的工作记忆元素 (WME)
  • Beta Join Node & Beta Memory (β-连接与部分匹配记忆区)：增量维护跨条件部分匹配 Token
  • 增量事实断言 (assert_fact) 与增量事实撤回 (retract_fact)：无需全量重扫规则集
  • Rete 增量评估次数 vs 朴素全量扫描评估次数基准对比 (benchmark)
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

EGG_BANNER = r"""
  ____   ___  _     ____    _  _____   ____  _____ _____ _____
 / ___| / _ \| |   / ___|  / \|_   _| |  _ \| ____|_   _| ____|
 \___ \| | | | |  | |     / _ \ | |   | |_) |  _|   | | |  _|
  ___) | |_| | |__| |___ / ___ \| |   |  _ <| |___  | | | |___
 |____/ \___/|_____\____/_/   \_\_|   |_| \_\_____| |_| |_____|
   SOLCAT RETE COMPILER v1.0 · Alpha/Beta Incremental Matcher
   "以空间换时间，用有向无环记忆网消除每一次重复匹配。"
"""


@dataclass(frozen=True)
class WME:
    """Working Memory Element（工作记忆中的一条原子事实）。"""
    attr: str
    op_val: Any
    cf: float = 1.0

    def label(self) -> str:
        return f"{self.attr}={self.op_val}"


@dataclass(frozen=True)
class Pattern:
    """单条件模式测试：测试 WME.attr 与 WME.op_val 是否满足指定算子。"""
    attr: str
    op: str        # "==" | "!=" | ">" | ">=" | "<" | "<=" | "contains"
    value: Any

    def signature(self) -> Tuple[str, str, str]:
        return (self.attr, self.op, json.dumps(self.value, ensure_ascii=False, sort_keys=True))

    def label(self) -> str:
        return f"{self.attr} {self.op} {self.value}"

    def matches(self, wme: WME) -> bool:
        if wme.attr != self.attr:
            return False
        v = wme.op_val
        try:
            if self.op == "==":
                return v == self.value
            if self.op == "!=":
                return v != self.value
            if self.op == ">":
                return v > self.value
            if self.op == ">=":
                return v >= self.value
            if self.op == "<":
                return v < self.value
            if self.op == "<=":
                return v <= self.value
            if self.op == "contains":
                return self.value in v
        except TypeError:
            return False
        return False


@dataclass(frozen=True)
class Token:
    """Beta 网络中的部分匹配链（不可变元组便于精确增删与撤回）。"""
    wmes: Tuple[WME, ...] = ()

    def extend(self, wme: WME) -> "Token":
        return Token(self.wmes + (wme,))

    def contains(self, wme: WME) -> bool:
        return wme in self.wmes

    def min_cf(self) -> float:
        return min((w.cf for w in self.wmes), default=1.0)


@dataclass
class ProductionRule:
    id: str
    name: str
    patterns: List[Pattern]
    conclusion: str
    cf: float = 0.9
    priority: int = 5


class AlphaMemory:
    def __init__(self, node_id: str, pattern: Pattern) -> None:
        self.id = node_id
        self.pattern = pattern
        self.items: List[WME] = []
        self.successors: List[BetaJoinNode] = []

    def activate_add(self, wme: WME) -> None:
        if wme in self.items:
            return
        self.items.append(wme)
        for succ in self.successors:
            succ.right_activate_add(wme)

    def activate_remove(self, wme: WME) -> None:
        if wme not in self.items:
            return
        self.items.remove(wme)
        for succ in self.successors:
            succ.right_activate_remove(wme)


class BetaMemory:
    def __init__(self, node_id: str, is_dummy_root: bool = False) -> None:
        self.id = node_id
        self.tokens: List[Token] = [Token(())] if is_dummy_root else []
        self.successors: List[BetaJoinNode] = []
        self.terminals: List[TerminalNode] = []

    def add_token(self, tok: Token) -> None:
        if tok in self.tokens:
            return
        self.tokens.append(tok)
        for j in self.successors:
            j.left_activate_add(tok)
        for term in self.terminals:
            term.activate_add(tok)

    def remove_token_with_wme(self, wme: WME) -> None:
        removed = [t for t in self.tokens if t.contains(wme)]
        if not removed:
            return
        self.tokens = [t for t in self.tokens if not t.contains(wme)]
        for j in self.successors:
            j.propagate_retract(wme)
        for term in self.terminals:
            term.retract_wme(wme)


class BetaJoinNode:
    def __init__(
        self,
        node_id: str,
        left_mem: BetaMemory,
        right_alpha: AlphaMemory,
        out_mem: BetaMemory,
        eval_hook: Callable[[], None],
    ) -> None:
        self.id = node_id
        self.left_mem = left_mem
        self.right_alpha = right_alpha
        self.out_mem = out_mem
        self._eval_hook = eval_hook

    def left_activate_add(self, tok: Token) -> None:
        for wme in list(self.right_alpha.items):
            self._eval_hook()
            self.out_mem.add_token(tok.extend(wme))

    def right_activate_add(self, wme: WME) -> None:
        for tok in list(self.left_mem.tokens):
            self._eval_hook()
            self.out_mem.add_token(tok.extend(wme))

    def right_activate_remove(self, wme: WME) -> None:
        self.out_mem.remove_token_with_wme(wme)

    def propagate_retract(self, wme: WME) -> None:
        self.out_mem.remove_token_with_wme(wme)


@dataclass
class Activation:
    rule: ProductionRule
    token: Token
    effective_cf: float


class TerminalNode:
    def __init__(self, node_id: str, rule: ProductionRule, agenda_cb: Callable[[str, Activation], None]) -> None:
        self.id = node_id
        self.rule = rule
        self.activations: List[Activation] = []
        self._agenda_cb = agenda_cb

    def activate_add(self, tok: Token) -> None:
        act = Activation(self.rule, tok, round(tok.min_cf() * self.rule.cf, 4))
        self.activations.append(act)
        self._agenda_cb("ADD", act)

    def retract_wme(self, wme: WME) -> None:
        kept = []
        for act in self.activations:
            if act.token.contains(wme):
                self._agenda_cb("REMOVE", act)
            else:
                kept.append(act)
        self.activations = kept


class ReteNetwork:
    """完整的 Rete 编译与增量工作记忆推理机。"""

    def __init__(self) -> None:
        self.rules: List[ProductionRule] = []
        self.working_memory: Set[WME] = set()
        self.alpha_by_attr: Dict[str, List[AlphaMemory]] = {}
        self.alpha_pool: Dict[Tuple[str, str, str], AlphaMemory] = {}
        self.beta_root = BetaMemory("B0", is_dummy_root=True)
        self.join_pool: Dict[Tuple[str, str], BetaJoinNode] = {}
        self.beta_memories: List[BetaMemory] = [self.beta_root]
        self.join_nodes: List[BetaJoinNode] = []
        self.terminals: List[TerminalNode] = []
        self.agenda: List[Activation] = []
        self.eval_count: int = 0
        self.events: List[str] = []

    def _bump_eval(self) -> None:
        self.eval_count += 1

    def _on_agenda_change(self, op: str, act: Activation) -> None:
        if op == "ADD":
            self.agenda.append(act)
            self.events.append(f"+AGENDA [{act.rule.id}] {act.rule.conclusion} (CF={act.effective_cf:.2f})")
        else:
            self.agenda = [a for a in self.agenda if not (a.rule.id == act.rule.id and a.token == act.token)]
            self.events.append(f"-AGENDA [{act.rule.id}] 撤回 {act.rule.conclusion}")
        self.agenda.sort(key=lambda a: (-a.rule.priority, -a.effective_cf, a.rule.id))

    def compile_rule(self, rule: ProductionRule) -> TerminalNode:
        self.rules.append(rule)
        curr_beta = self.beta_root
        for pat in rule.patterns:
            sig = pat.signature()
            if sig not in self.alpha_pool:
                am = AlphaMemory(f"A{len(self.alpha_pool) + 1}", pat)
                self.alpha_pool[sig] = am
                self.alpha_by_attr.setdefault(pat.attr, []).append(am)
            else:
                am = self.alpha_pool[sig]

            jkey = (curr_beta.id, am.id)
            if jkey in self.join_pool:
                curr_beta = self.join_pool[jkey].out_mem
            else:
                next_bm = BetaMemory(f"B{len(self.beta_memories)}")
                self.beta_memories.append(next_bm)
                jn = BetaJoinNode(f"J{len(self.join_nodes) + 1}", curr_beta, am, next_bm, self._bump_eval)
                self.join_nodes.append(jn)
                self.join_pool[jkey] = jn
                curr_beta.successors.append(jn)
                am.successors.append(jn)
                curr_beta = next_bm

        term = TerminalNode(f"T_{rule.id}", rule, self._on_agenda_change)
        curr_beta.terminals.append(term)
        self.terminals.append(term)
        return term

    def assert_fact(self, wme: WME) -> None:
        if wme in self.working_memory:
            return
        self.working_memory.add(wme)
        self.events.append(f"ASSERT {wme.label()} (CF={wme.cf:.2f})")
        for am in self.alpha_by_attr.get(wme.attr, []):
            self._bump_eval()
            if am.pattern.matches(wme):
                am.activate_add(wme)

    def retract_fact(self, wme: WME) -> None:
        if wme not in self.working_memory:
            return
        self.working_memory.remove(wme)
        self.events.append(f"RETRACT {wme.label()}")
        for am in self.alpha_by_attr.get(wme.attr, []):
            am.activate_remove(wme)

    def stats(self) -> Dict[str, int]:
        total_raw_patterns = sum(len(r.patterns) for r in self.rules)
        return {
            "rules": len(self.rules),
            "raw_patterns": total_raw_patterns,
            "shared_alpha_nodes": len(self.alpha_pool),
            "shared_join_nodes": len(self.join_nodes),
            "wme_count": len(self.working_memory),
            "active_agenda": len(self.agenda),
            "rete_evaluations": self.eval_count,
        }

    def to_mermaid(self) -> str:
        lines = ["flowchart LR", '  ROOT(("WME Root"))']
        for am in self.alpha_pool.values():
            lbl = am.pattern.label().replace('"', "'")
            lines.append(f'  {am.id}["α {am.id}: {lbl} ({len(am.items)})"]')
            lines.append(f"  ROOT --> {am.id}")
        for jn in self.join_nodes:
            lines.append(f'  {jn.id}{{"β {jn.id} (tokens={len(jn.out_mem.tokens)})"}}')
            if jn.left_mem.id != "B0":
                parent_j = next((x.id for x in self.join_nodes if x.out_mem.id == jn.left_mem.id), None)
                if parent_j:
                    lines.append(f"  {parent_j} --> {jn.id}")
            lines.append(f"  {jn.right_alpha.id} --> {jn.id}")
            for term in jn.out_mem.terminals:
                concl = term.rule.conclusion.replace('"', "'")
                lines.append(f'  {term.id}(["{term.rule.id}: {concl}"])')
                lines.append(f"  {jn.id} ==> {term.id}")
        return "\n".join(lines)


def build_demo_network() -> ReteNetwork:
    net = ReteNetwork()
    rules = [
        ProductionRule("HW-01", "内存或显卡自检报警", [
            Pattern("电源灯", "==", "亮"), Pattern("风扇", "==", "转"), Pattern("画面", "==", "无信号"), Pattern("蜂鸣", "==", "1长2短")
        ], "显卡或显存自检失败", cf=0.94, priority=10),
        ProductionRule("HW-02", "静默黑屏排障", [
            Pattern("电源灯", "==", "亮"), Pattern("风扇", "==", "转"), Pattern("画面", "==", "无信号"), Pattern("蜂鸣", "==", "无")
        ], "视频线材或内存金手指接触不良", cf=0.86, priority=8),
        ProductionRule("HW-03", "高温过载保护", [
            Pattern("电源灯", "==", "亮"), Pattern("风扇", "==", "转"), Pattern("CPU温度", ">=", 92)
        ], "散热器失效触发热降频", cf=0.91, priority=9),
        ProductionRule("PSU-01", "完全断电故障", [
            Pattern("电源灯", "==", "灭"), Pattern("风扇", "==", "停")
        ], "PSU 电源供应器或开关跳线故障", cf=0.95, priority=10),
    ]
    for r in rules:
        net.compile_rule(r)
    return net


def run_benchmark(num_rules: int = 120) -> Dict[str, Any]:
    """对比共享前缀规则集上 Rete 增量推理与朴素全量线性扫描的条件比较次数。"""
    net = ReteNetwork()
    rules: List[ProductionRule] = []
    for i in range(num_rules):
        rules.append(ProductionRule(
            f"R-{i+1:03d}",
            f"复合监控规则 #{i+1}",
            [
                Pattern("集群状态", "==", "在线"),
                Pattern("网关探针", "==", "正常"),
                Pattern(f"分片_{i % 12}", "==", "告警"),
                Pattern("错误率档位", ">=", (i % 5) + 1),
            ],
            f"触发分片_{i % 12}自动熔断#{i+1}",
        ))
        net.compile_rule(rules[-1])

    stream = [
        WME("集群状态", "在线"),
        WME("网关探针", "正常"),
        WME("分片_3", "告警"),
        WME("错误率档位", 4),
        WME("无关指标_A", 100),
        WME("无关指标_B", 200),
    ]

    naive_evals = 0
    wm_list: List[WME] = []
    for w in stream:
        net.assert_fact(w)
        wm_list.append(w)
        # Naive full scan re-evaluates all rules against current WM on every fact update
        for r in rules:
            for pat in r.patterns:
                for cand in wm_list:
                    naive_evals += 1
                    if pat.matches(cand):
                        break

    st = net.stats()
    speedup = round(naive_evals / max(1, st["rete_evaluations"]), 2)
    return {
        "rules": num_rules,
        "raw_patterns": st["raw_patterns"],
        "shared_alpha_nodes": st["shared_alpha_nodes"],
        "shared_join_nodes": st["shared_join_nodes"],
        "rete_evaluations": st["rete_evaluations"],
        "naive_full_scan_evaluations": naive_evals,
        "evaluation_reduction_ratio": speedup,
        "matched_activations": st["active_agenda"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="SOLCAT Rete 网络编译器与增量推理工具")
    parser.add_argument("--demo", action="store_true", help="运行断言与撤回增量演示")
    parser.add_argument("--benchmark", type=int, nargs="?", const=120, metavar="N", help="运行 N 条规则的 Rete vs 朴素扫描基准对比")
    parser.add_argument("--graph", action="store_true", help="输出示例 Rete 网络的 Mermaid DAG 拓扑图")
    parser.add_argument("--easter", action="store_true", help="显示 SOLCAT 隐藏署名")
    args = parser.parse_args(argv)

    if args.easter:
        print(EGG_BANNER)
        return 0

    if args.benchmark:
        res = run_benchmark(args.benchmark)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    net = build_demo_network()
    if args.graph:
        print(net.to_mermaid())
        return 0

    # Default or --demo
    for w in (WME("电源灯", "亮"), WME("风扇", "转"), WME("画面", "无信号"), WME("蜂鸣", "1长2短")):
        net.assert_fact(w)
    print("=== 初始断言后状态 ===")
    print(json.dumps(net.stats(), ensure_ascii=False, indent=2))
    net.retract_fact(WME("蜂鸣", "1长2短"))
    net.assert_fact(WME("蜂鸣", "无"))
    print("\n=== 增量撤回并切换蜂鸣事实后事件流 ===")
    for ev in net.events:
        print("  " + ev)
    return 0


if __name__ == "__main__":
    sys.exit(main())
