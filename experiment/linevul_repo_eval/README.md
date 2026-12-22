# LineVul 阶段性实验结果

截至 2026-12-21 18:58（北京时间），两个引入版本共 14,199 个函数定义，已有 7,556 个得到预测。修复版本未纳入本轮推理。

| 项目 | 已预测 / 总数 | 正类 | 负类 | 已预测中的正类比例 | 已预测中超过 510 Token |
|---|---:|---:|---:|---:|---:|
| Exiv2 | 3,900 / 3,900 | 372 | 3,528 | 9.54% | 646 |
| Tor | 3,656 / 10,299 | 44 | 3,612 | 1.20% | 0 |

Tor 尚有 6,643 个函数没有预测，其中包括全部 2,397 个超长函数。当前覆盖的样本偏短，两个项目的正类比例不能直接比较。正类表示模型给出的预测。缺少全量真实标签，无法据此计算准确率或实际漏洞比例。

## 统计与复核

- [覆盖率与分类分布](data/coverage_summary.csv) 汇总主文件和两个分片，以项目和函数正文 SHA-256 去重后关联[函数索引](../jitvul_stats/functions/index.csv)，按函数定义计数。重复记录的分类结果一致。不同正文数分别为 3,870 和 3,581。
- [数据准备](data/data_prep.csv)和[归档校验](data/input_integrity_archives.csv)记录版本与输入规模。两个引入版的正文哈希不匹配和索引缺失均为 0。
- [长度分布](data/token_histogram.csv)和[截断统计](data/token_stats.csv)涵盖两个引入版本的全部函数。正文窗口为 510 Token。
- 批量与逐条推理的 44 个验证样本全部同类，记录的最大概率绝对差为 0。该检查只衡量两种推理方式的一致性。
- [早期测速](data/inference_timing.csv)只覆盖 Exiv2 的 968 个不同正文，前向计算耗时 167.8 秒，平均每秒处理 5.77 个正文。

## 早期记录

[16:55 的分类汇总](data/classification_summary.csv)只记录了 Exiv2 的前 989 个函数。[运行元数据](data/run_meta.json)中的计数为零，不能代表最终进度。最新覆盖率以 coverage_summary.csv 为准。[批量一致性明细](data/batch_consistency.csv)保留每条验证的概率差和标签一致性。[正文校验记录](data/input_integrity_bodies.csv)中的 index_rows_for_project 与全量索引行数不符，函数总数以 data_prep.csv 和实际索引为准。
