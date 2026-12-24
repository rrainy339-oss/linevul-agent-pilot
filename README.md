# LineVul 与 Agent 实验数据

| 实验 | 结果 | 范围 |
|---|---|---|
| 函数定位预实验 | [结果与复核说明](experiment/locate_fusion_90/publication/REPORT.md) · [分批汇总](experiment/locate_fusion_90/publication/summary.csv) | 20 个项目，60 次 Agent 尝试 |
| LineVul 输入清洗复测 | [清洗报告](experiment/controlled_fusion_90_clean/publication/REPORT.md) · [清洗前后指标](experiment/controlled_fusion_90_clean/publication/metrics.csv) | 90 对样本，180 次本地推理 |
| JITVul 受控上下文融合 · 全量 | [报告与格式泄漏说明](experiment/controlled_fusion_90/publication/REPORT.md) · [分类指标](experiment/controlled_fusion_90/metrics.csv) · [效率汇总](experiment/controlled_fusion_90/summary.csv) | 39 个项目，90 对样本，540 条预测，含首批 10 对 |
| JITVul 受控上下文融合 | [实验报告](experiment/controlled_fusion/REPORT.md) · [分类指标](experiment/controlled_fusion/metrics.csv) · [效率汇总](experiment/controlled_fusion/summary.csv) | 10 个项目，10 对样本，60 条预测 |
| Exiv2 融合预实验（12 月 22 日） | [两轮对照与费用](experiment/agent_fusion/results/README.md) · [逐次指标](experiment/agent_fusion/results/run_metrics.csv) | 2 个版本，11 次运行记录 |
| Tree-sitter 函数提取 | [统计报告](experiment/jitvul_stats/REPORT.md) · [函数索引](experiment/jitvul_stats/functions/index.csv) | 4 个版本，28,580 个函数定义 |
| LineVul 评估 | [实验报告](experiment/linevul_repo_eval/README.md) · [分类汇总](experiment/linevul_repo_eval/data/coverage_summary.csv) | 两个引入版本，已覆盖 7,556 / 14,199 个函数 |
| 输入长度 | [Token 分布](experiment/linevul_repo_eval/data/token_histogram.csv) · [截断统计](experiment/linevul_repo_eval/data/token_stats.csv) | 两个引入版本的全部函数 |

截至 2026-12-21 18:58（北京时间），Exiv2 引入版已全部覆盖，Tor 引入版仍有 6,643 个函数未预测。12 月 22 日的融合预实验另行评估了 Exiv2 修复版。

当前分支保留本轮结果、共用输入和实验代码。早期实验结果可在提交 c9bff78 中查阅。
