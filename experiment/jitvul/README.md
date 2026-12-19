# JITVul 发布数据核验与固定函数验证

已完成数据核验和 LineVul 本地验证。仅使用公开数据中给定的函数对。未下载待审计项目快照、启动仓库探索 Agent、生成仓库风险排名或调用远程模型。没有 A/B 实验数据。原 Big-Vul 实验见 [单独报告](../context/REPORT.md)。

## 复现

在项目根目录使用已有 Python 3.12.5 环境和 experiment/requirements.lock.txt。运行下列命令。dataset.py 只在本机缺少对应 JSONL 时读取固定版本的公开数据。校验失败时停止。保留 release_tree.json，以便验证下载版本。脚本不需要 API Key。

    python experiment/jitvul/dataset.py
    python experiment/jitvul/validate.py
    python experiment/jitvul/check.py
    python experiment/jitvul/overlap.py

validate.py 复用 ../scripts/linevul_cpu.py 和 ../.. 下的 LineVul 检出与 assets 资源，先保存首对，再累计到 5 对。按完整输入内容哈希复用 observations.jsonl 中该实验的成功记录。该缓存仅适用于本目录的固定权重、分词器和预处理。更换模型或输入规则须另建输出目录。单条串行推理，不训练，不使用 GPU 批处理。check.py 从发布文件重新分词，核对输入、截断和两种准确率。overlap.py 只检查机器上现有的 Big-Vul 测试表。

[实验报告](REPORT.md) · [字段与类型](schema.json) · [原始记录](observations.jsonl) · [单对结果](single_pair.json) · [配对结果](paired.csv) · [指标](metrics.json) · [重叠检查](overlap.json) · [一致性检查](checks.json)

Git 仓库保留 [本次五对输入](selected_inputs.jsonl)，其中 10 条函数文本的 SHA-256 均与 paired.csv 一致。上游完整 benchmark.jsonl 的未入选记录包含私钥格式文本，因此不纳入 Git。运行 dataset.py 可以从第一作者固定版本恢复并核验完整数据。
