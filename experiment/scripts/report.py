"""Render the measured tables without running either model."""

import csv
import json

from prepare_data import base, read


def report():
    folder = base / "results/summary"

    def rows(name):
        with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            return [r for r in csv.DictReader(f) if r["run"] == "all"]

    def pct(r, key):
        return f"{float(r[key]):.1%}" if r[key] else "—"

    def num(r, key):
        return f"{float(r[key]):.2f}" if r[key] else "—"

    def delta(r):
        return f"{float(r['delta']) * 100:+.1f}" if r["delta"] else "—"

    checks = json.loads((folder / "checks.json").read_text())
    classes = rows("classification")
    times = rows("efficiency")
    effects = rows("impact")
    all_pairs, _right, wrong = effects
    _, g2, g3 = times
    attempts = read(folder / "evaluated.jsonl")
    pos = [
        sum(
            r["group"] == g and r["prediction"] == 1
            for r in attempts
            if r["status"] == "ok"
        )
        for g in ("G2", "G3")
    ]
    repeat = checks["repeat_disagreements"]
    data = [
        "# LineVul 预测对封闭分类的影响",
        "",
        f"Big-Vul 测试集，50 个独立函数，正负各 25 个。G1 运行一次，G2 和 G3 各两轮，共 {checks['success']} 条成功记录、{checks['failures']} 条失败记录。两轮中 G2 有 {repeat['G2']} 个样本改变判断，G3 有 {repeat['G3']} 个。以下合并统计按调用计数，独立样本量仍为 50。",
        "",
        "## RQ1　分类效果",
        "",
        f"加入预测后，准确率从 {pct(all_pairs, 'g2_accuracy')} 变为 {pct(all_pairs, 'g3_accuracy')}，相差 {delta(all_pairs)} 个百分点。G2 和 G3 分别给出 {pos[0]} 和 {pos[1]} 次正类判断，各有 100 次机会。需结合误报数和召回率解读。",
        "",
        "|组别|次数|准确率|精确率|召回率|F1|TP|FP|TN|FN|",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in classes:
        data.append(
            f"|{r['group']}|{r['n']}|{pct(r, 'accuracy')}|{pct(r, 'precision')}|{pct(r, 'recall')}|{pct(r, 'f1')}|{r['TP']}|{r['FP']}|{r['TN']}|{r['FN']}|"
        )
    data.extend(
        [
            "",
            "## RQ2　每次分类的资源消耗",
            "",
            f"加入预测后每次平均增加 {float(g3['total_tokens']) - float(g2['total_tokens']):.2f} 个 Token。每次固定调用一次 LLM，约束输出为单个类别，无法检验减少多步分析的效果。整个实验共使用 {checks['tokens']:,} 个 LLM Token，记录累计用时 {checks['seconds']:.1f} 秒，API 费用为 0。未计入设备、电力、数据准备或 LineVul 初始化。",
            "",
            "|组别|输入|输出|合计|LLM 调用|工具调用|本组秒数|含 G1 秒数|两轮均摊秒数|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in times:
        data.append(
            "|"
            + r["group"]
            + "|"
            + "|".join(
                num(r, key)
                for key in [
                    "input_tokens",
                    "output_tokens",
                    "total_tokens",
                    "llm_calls",
                    "tool_calls",
                    "execution_s",
                    "pipeline_s",
                    "amortized_s",
                ]
            )
            + "|"
        )
    data.extend(
        [
            "",
            "G3 全额时间加上同一样本的 G1 耗时，均摊列只加一半。Ollama 报告完整提示 Token，底层会复用公共前缀。首次载入、缓存命中和系统负载会影响时间比较。冒烟测试前 5 例计入主实验，随后重启本地服务处理其余样本。",
            "",
            "## RQ3　外部预测与判断变化",
            "",
            "|G1 状态|配对数|均对|错转对|对转错|均错|G2 准确率|G3 准确率|变化百分点|G2 与 G1 一致|G3 与 G1 一致|",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for label, r in zip(["全部", "正确", "错误"], effects, strict=True):
        data.append(
            f"|{label}|{r['n']}|{r['CC']}|{r['WC']}|{r['CW']}|{r['WW']}|{pct(r, 'g2_accuracy')}|{pct(r, 'g3_accuracy')}|{delta(r)}|{pct(r, 'agreement_g2')}|{pct(r, 'agreement_g3')}|"
        )
    data.extend(
        [
            "",
            f"共 {checks['changed_ids']} 个不同函数出现组间判断变化。G2 原本错误时，{pct(all_pairs, 'repair_given_wrong')} 转为正确。G2 原本正确时，{pct(all_pairs, 'loss_given_correct')} 转为错误。G1 错误子集只有 {int(wrong['n']) // 2} 个函数，其中对转错出现 {wrong['CW']} 次。样本有限，无法据此判定 Agent 是否采纳提示，或估计其他模型被误导的风险。",
            "",
            "## 适用范围与审计",
            "",
            f"- 种子 42。无注释、40 至 600 字符的短函数，按去空白内容去重并排除标签冲突。G1 截断 {checks['truncated']} 例。短函数及平衡抽样限制了对完整测试集的外推。",
            "- 未找到训练集，无法核实训练测试重叠或预训练污染。未排除语义克隆。使用数据集标签，未对真实仓库或漏洞进行验证。",
            "- 本地 Qwen2.5-Coder 0.5B 量化模型，温度 0。使用官方 DefaultAgent 单次提交，无外部工具。结论仅适用于本设置，不代表多轮 Agent 或更大模型。",
            f"- 核验 {checks['trajectories']} 份请求和轨迹，检查输入消息、模型设置、提交值及用量。评测阶段按样本 ID 和轮次配对。详见 [实验说明](README.md)、[混淆矩阵](results/summary/confusion.csv)、[分组统计](results/summary/impact.csv) 和 [变化样本](results/summary/changes.csv)。",
        ]
    )
    (base / "REPORT.md").write_text("\n".join(data) + "\n", encoding="utf8")


if __name__ == "__main__":
    report()
