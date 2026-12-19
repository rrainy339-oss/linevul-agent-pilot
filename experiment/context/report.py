"""Generate the Markdown report from verified summary files."""

import json

from compare import base, dest, load


def report():
    stats = load(dest / "five_groups.csv")
    _a, b, c, d, e = stats
    split = load(dest / "focus_breakdown.csv")
    funcs = load(dest / "focus_20_functions.csv")
    delta = load(dest / "paired_effects.csv")
    checks = json.loads((dest / "checks.json").read_text())
    overall = split[0]

    def fmt(r, key):
        return f"{float(r[key]):,.2f}" if r[key] else "—"

    def pct(r, key):
        return f"{float(r[key]):.1%}"

    def change(r):
        return f"{float(r['delta_pp']):+.1f}"

    def ratio(x, y):
        return float(x["avg_tokens"]) / float(y["avg_tokens"])

    def count(g):
        fixed = [int(r[g + "_recovered"]) for r in funcs]
        return (
            sum(x > 0 for x in fixed),
            sum(
                x == int(r["original_errors"])
                for x, r in zip(fixed, funcs, strict=True)
            ),
            sum(int(r[g + "_both_rounds_correct"]) for r in funcs),
        )

    lines = [
        "# 同文件上下文与外部预测对分类的影响",
        "",
        f"50 个 Big-Vul 函数，正负各 25 个。G1 复用一次 LineVul 结果。G2 至 G5 各两轮，按函数和轮次配对。核对 {checks['trajectories']} 份成功轨迹，失败尝试 {checks['failed_attempts']} 条。前 5 例计入总数。",
        "",
        f"旧版 G3 准确率 {pct(c, 'accuracy')}，新版 G5 为 {pct(e, 'accuracy')}。G1 正确但 G3 错误的 32 次中，G5 答对 {overall['G5_correct']} 次，G4 答对 {overall['G4_correct']} 次。全体 100 个配对中，G3 到 G5 共有 {delta[1]['recovered']} 次由错转对、{delta[1]['lost']} 次由对转错。",
        "",
        "## 五组对比",
        "",
        "|组别|分类数|准确率|精确率|召回率|F1|TP|FP|TN|FN|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in stats:
        lines.append(
            f"|{r['group']}|{r['n']}|{pct(r, 'accuracy')}|{pct(r, 'precision')}|{pct(r, 'recall')}|{pct(r, 'f1')}|{r['TP']}|{r['FP']}|{r['TN']}|{r['FN']}|"
        )
    lines.extend(
        [
            "",
            "G2 和 G3 使用旧版函数提示，G4 和 G5 使用新版提示及修复前同文件代码。G3 和 G5 额外收到 G1 类别。各 Agent 都使用 MiniMax-M4，温度 0.01、low、最多输出 4096 Token、一次提交、无工具。",
            "",
            "|组别|平均输入|平均输出|平均合计|合计中位数|平均秒|中位秒|含 G1 平均秒|累计秒|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in stats:
        lines.append(
            "|"
            + r["group"]
            + "|"
            + "|".join(
                fmt(r, k)
                for k in [
                    "avg_input",
                    "avg_output",
                    "avg_tokens",
                    "median_tokens",
                    "avg_s",
                    "median_s",
                    "pipeline_s",
                    "sum_s",
                ]
            )
            + "|"
        )
    lines.extend(
        [
            "",
            f"G4 和 G5 平均总 Token 分别为 G2 和 G3 的 {ratio(d, b):.2f} 倍、{ratio(e, c):.2f} 倍。G4/G5 合计 {checks['new_tokens']:,} Token，其中 {checks['new_cached']:,} 个输入 Token 命中缓存。按历史公开单价折算约 ¥{checks['new_cost_cny']:.2f}。套餐实际扣费未知。",
            "",
            "G1 只做本地前向分类，不产生 LLM Token。Agent 时间包括服务请求与轨迹保存，原始输入文件准备和下载不计时。含 G1 列假设每次重新计算一次预测，实际复跑直接读取旧文件。缓存、时段及服务负载影响耗时。累计秒为成功调用时间之和。",
            "",
            "## 原 32 条错误的去向",
            "",
            "该集合与此前保存的错误清单逐键相同，涉及 20 个函数。G2、G3 在这些轮次均答错。只将同一函数、同一轮次的新判断与旧判断比较。",
            "",
            "|原始错误类型|次数|G4 正确|G5 正确|两者均对|仅 G5 对|仅 G4 对|两者均错|",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name, r in zip(
        ["全部", "漏报", "误报", "第一轮", "第二轮"], split, strict=True
    ):
        lines.append(
            f"|{name}|{r['n']}|{r['G4_correct']}|{r['G5_correct']}|{r['both_correct']}|{r['recovered']}|{r['lost']}|{r['both_wrong']}|"
        )
    lines.append("")
    for g in ["G4", "G5"]:
        any_ok, all_ok, stable = count(g)
        lines.append(
            f"- {g} 在 {any_ok}/20 个函数上至少纠正一次，其中 {all_ok} 个函数的原错误轮次全部纠正。按新组两轮都正确的更严格标准，有 {stable}/20 个。"
        )
    lines.extend(
        [
            "",
            "[逐配对轨迹索引](results/summary/focus_32.csv) · [按函数去重](results/summary/focus_20_functions.csv)",
            "",
            "## 纠正与新增错误",
            "",
            "|对比|均对|错转对|对转错|均错|准确率变化，百分点|95% 重采样区间|",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in delta[:3]:
        lines.append(
            f"|{r['before']} → {r['after']}|{r['both_correct']}|{r['recovered']}|{r['lost']}|{r['both_wrong']}|{change(r)}|[{float(r['bootstrap_lower']):.1f}, {float(r['bootstrap_upper']):.1f}]|"
        )
    lines.extend(
        [
            "",
            f"以原始提交链接为单位聚类，共 {delta[0]['clusters']} 个簇，簇内保留同一提交的所有函数及两轮判断。随机种子 42，10,000 次有放回重采样，用百分位法给出描述性区间。两轮判断并非独立样本。",
            "",
            f"G1 正确的 90 次中，G3 到 G5 的错转对为 {delta[4]['recovered']} 次，对转错为 {delta[4]['lost']} 次。G1 错误的 10 次中，相应次数为 {delta[7]['recovered']} 和 {delta[7]['lost']}。仅观察旧错子集会遗漏新增错误。",
            "",
            f"剔除历史版本比目标多 5 行的 befa462781a16d45 后，G2 到 G4、G3 到 G5 的准确率分别变化 {change(delta[9])}、{change(delta[10])} 个百分点。该样本不在原 32 条错误内。",
            "",
            "## 解释边界",
            "",
            "新版同时改动了输入范围与提示措辞。G3 到 G5 衡量两项变化及调用时段的合并差异，不能单独归因于增加文件上下文。G4 与 G5 使用同一新版提示，变化仅为分类器字段从 unavailable 变为 G1 类别。观察到一致性不代表模型必然采纳。若需分离上下文效果，应在相同新版提示下加入仅函数的对照。",
            "",
            "上下文限定为去注释的历史源文件，未展开跨文件依赖。请求均按保存的文件、目标函数和模板核验。无法从接口证明模型关注了文件的每一部分。训练测试重叠仍未知。",
            "",
            "[五组明细](results/summary/five_groups.csv) · [按轮与敏感性分析](results/summary/comparison.csv) · [配对分析](results/summary/paired_effects.csv) · [数据与方法](README.md)",
        ]
    )
    (base / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    report()
