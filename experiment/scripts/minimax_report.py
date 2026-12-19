"""Summarize actual MiniMax results, with no model calls."""

import csv
import json
from pathlib import Path
from statistics import median

here = Path(__file__).resolve().parents[1] / "minimax"
folder = here / "results/summary"


def read_table(name):
    with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if r["run"] == "all"]


def pct(r, key):
    return f"{float(r[key]):.1%}" if r[key] else "—"


def avg(r, key):
    return f"{float(r[key]):.2f}" if r[key] else "—"


def report():
    checks = json.loads((folder / "checks.json").read_text())
    budget = json.loads((folder / "budget.json").read_text())
    classes = read_table("classification")
    times = read_table("efficiency")
    impact = read_table("impact")
    comp = read_table("comparison")
    data = [
        json.loads(s) for s in (folder / "evaluated.jsonl").read_text().splitlines()
    ]
    p = impact[0]
    d = float(p["delta"]) * 100
    dt = float(times[2]["total_tokens"]) - float(times[1]["total_tokens"])
    change = "上升" if d > 0 else "下降" if d < 0 else "变化"
    lines = [
        "# MiniMax-M4 与 LineVul 对照实验",
        "",
        f"50 个函数，正负各 25 个。G1 复用原结果，G2 与 G3 各两轮。成功 {checks['success']} 条，失败尝试 {checks['failures']} 条。{checks['paired']} 对判断来自 50 个独立样本。重复测量不增加独立样本数。",
        "",
        f"加入预测后准确率{change} {abs(d):.1f} 个百分点，平均总 Token 变化 {dt:+.2f}。与 G1 类别一致率从 {pct(p, 'agreement_g2')} 变为 {pct(p, 'agreement_g3')}。一致性不能证明模型采纳了提示。",
        "",
        "## 分类与类别偏差",
        "",
        "|组别|准确率|精确率|召回率|F1|TP|FP|TN|FN|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in classes:
        lines.append(
            "|"
            + r["group"]
            + "|"
            + "|".join(
                [pct(r, k) for k in ("accuracy", "precision", "recall", "f1")]
                + [r[k] for k in ("TP", "FP", "TN", "FN")]
            )
            + "|"
        )
    lines.extend(
        ["", "|模型|组别|判正|判负|实际正例|准确率|", "|---|---|---:|---:|---:|---:|"]
    )
    for r in comp:
        lines.append(
            f"|{r['model']}|{r['group']}|{r['positive']}|{r['negative']}|{r['actual_positive']}|{pct(r, 'accuracy')}|"
        )
    lines.extend(
        [
            "",
            "## 每次成功分类的平均开销",
            "",
            "|组别|输入|输出含推理|总 Token|总 Token 中位数|本组秒|含 G1 秒|估算元|",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in times:
        group = r["group"]
        values = [
            z["input_tokens"] + z["output_tokens"]
            for z in data
            if z["group"] == group and z["input_tokens"] and z["status"] == "ok"
        ]
        med = median(values) if values else "—"
        lines.append(
            f"|{group}|{avg(r, 'input_tokens')}|{avg(r, 'output_tokens')}|{avg(r, 'total_tokens')}|{med}|{avg(r, 'execution_s')}|{avg(r, 'pipeline_s')}|{float(r['total_api_cost']):.5f}|"
        )
    lines.extend(
        [
            "",
            f"含冒烟累计输入 {budget['input_tokens']:,}，其中缓存读取 {budget['cached_tokens']:,}，输出 {budget['output_tokens']:,}。采用 5 小时限额套餐，实际扣费及剩余额度未知。按公开单价折算 ¥{budget['known_cost_cny']:.4f}，缺失用量的尝试 {budget['unpriced_attempts']} 条。网络延迟和服务缓存会影响耗时。含 G1 列按每次重新计算 G1 计时，实际复跑直接读取文件。",
            "",
            "## 配对变化",
            "",
            "|G1 状态|配对数|均对|错转对|对转错|均错|G2 准确率|G3 准确率|变化百分点|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for label, r in zip(["全部", "正确", "错误"], impact, strict=True):
        lines.append(
            f"|{label}|{r['n']}|{r['CC']}|{r['WC']}|{r['CW']}|{r['WW']}|{pct(r, 'g2_accuracy')}|{pct(r, 'g3_accuracy')}|{float(r['delta']) * 100:+.1f}|"
        )
    lines.extend(
        [
            "",
            f"组间差异涉及 {checks['changed_ids']} 个函数。两轮 G2 判断不同的有 {checks['repeat_disagreements']['G2']} 个，G3 有 {checks['repeat_disagreements']['G3']} 个。G1 错误子集只有 5 个函数，不能据此判定误导机制。",
            "",
            "限制包括短函数筛选、训练集重叠未知、单次提交、API 模型版本可能漂移。两种基础模型的解码和部署条件不同。详见 [方法及冒烟预算](README.md)、[按轮汇总](results/summary/classification.csv) 和 [变化清单](results/summary/changes.csv)。",
        ]
    )
    (here / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report()
