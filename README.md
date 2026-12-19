# LineVul 与 mini-SWE-agent 对照实验

| 内容 | 报告与数据 |
|---|---|
| Big-Vul 五组对比 | [完整报告](experiment/context/REPORT.md) · [五组 CSV](experiment/context/results/summary/five_groups.csv) · [原 32 条错误跟踪](experiment/context/results/summary/focus_32.csv) |
| MiniMax-M4 函数分类 | [报告](experiment/minimax/REPORT.md) · [轨迹分析](experiment/minimax/audit/analysis.md) |
| 本地 Qwen 基线 | [报告](experiment/REPORT.md) · [运行环境与依赖](experiment/README.md) |
| JITVul 配对函数验证 | [本地模型验证](experiment/jitvul/REPORT.md) · [数据及复现说明](experiment/jitvul/README.md) |
| RepoAudit 教学样例 | [单例记录](RepoAudit-case03.md) |

本仓库包含实际抽样数据、历史源文件与出处、600 份 Agent 轨迹、原始记录和评测结果。分组的重复轮次不是独立样本。JITVul 仅做给定函数的本地验证。轨迹含公开样本代码与模型响应，分享前请检查数据授权和隐私。

## 复核现有结果

先按 [环境说明](experiment/README.md) 安装依赖及指定版本的 mini-SWE-agent。以下命令从已保存记录重新汇总五组结果，不调用远程模型。

```powershell
python experiment/context/compare.py
python experiment/context/report.py
```

[同文件实验](experiment/context/README.md) 与 [MiniMax 实验](experiment/minimax/README.md) 说明了单独复跑方法。发起新 API 请求需自行配置本地 .env 中的 MINIMAX_API_KEY。不要提交密钥。未提交第三方工具安装目录、模型权重、完整 Big-Vul 原始测试表和本地运行环境。原始资产下载与哈希见下文及 [sha256.json](sha256.json)。本地 Qwen 推理另需 Ollama 模型，版本指纹见 [YAML](experiment/configs/experiment.yaml)。可选的教学样例使用 [RepoAudit 固定版本](https://github.com/PurCL/RepoAudit/tree/160f5bcd378a02a2417e32e999f93ef5fa0f5e64)。

---

# LineVul 官方测试集 CPU 小样本复现

仅运行 [LineVul RQ1](https://github.com/awsm-research/LineVul/tree/9401ec6e60b762a9308645961268203244bee048#how-to-replicate) 的函数级分类。使用原仓库的 `linevul_model.py`，独立脚本负责读取测试集、分词、加载权重和计时。无需远程 API。

## 本机复跑

在 PowerShell 中执行以下命令。评估脚本只读取本地文件。

```powershell
Set-Location 'D:\codex project\new idea'
python -B -X utf8 evaluate.py
```

成功后会覆盖同名的 `predictions.csv` 和 `summary.json`。CSV 的 test_index 是测试集内从 0 开始的数据行序号，不含表头，与源文件的 index 列含义不同。

## 从空目录准备文件

使用 Windows、Python 3.12 和 CPU 版 PyTorch。当前环境的版本见报告。以下命令仅用于新环境。将工作目录放在 D 盘，所有下载直接写入当前目录下的 assets。已准备好文件时跳过此节。

```powershell
git clone https://github.com/awsm-research/LineVul.git LineVul
git -C LineVul checkout 9401ec6e60b762a9308645961268203244bee048
New-Item -ItemType Directory assets
python -m venv .venv
.\.venv\Scripts\python -m pip install torch==2.12.1 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python -m pip install transformers==5.12.1 tokenizers==0.22.2 psutil==7.2.2
curl.exe -fLS 'https://drive.usercontent.google.com/download?id=1oodyQqRb9jEcvLMVVKILmu8qHyNwd-zH&export=download&confirm=t' -o assets/12heads_linevul_model.bin
curl.exe -fLS 'https://drive.usercontent.google.com/download?id=1h0iFJbc5DGXCXXvvR6dru_Dms_b2zW4V&export=download&confirm=t' -o assets/test.csv
foreach ($name in 'config.json','merges.txt','vocab.json') {
    curl.exe -fLS "https://huggingface.co/microsoft/codebert-base/resolve/main/$name" -o "assets/$name"
}
.\.venv\Scripts\python -B -X utf8 evaluate.py
```

保留本目录的 evaluate.py 和 sha256.json。哈希来自首次下载，用于复跑一致性检查，未经作者独立签名认证。校验失败时应检查下载来源和完整性。权重以 weights_only=True 在 CPU 上加载，mmap 延迟读取权重页。

## 评估约定

- 逐条读取官方 Big-Vul test.csv，按 target 分层，使用 Python 随机种子 42 的蓄水池抽样，每类 10 条，按源行号升序执行。不使用作者预存的预测结果。
- 对 processed_func 使用微软 CodeBERT 分词器，保留前 510 个 token，加起止标记并补齐到 512。tokens 列记录截断前长度。正类概率严格大于 0.5 时预测为 1。
- CPU 单样本推理，4 个 PyTorch 计算线程，保留首次前向开销。forward_s 只计模型前向，preprocess_s 计分词和张量构建。load_s 包含分词器、配置和模型初始化。total_s 从导入第三方依赖前计至汇总，含哈希校验和扫描测试集，不含下载和结果写盘。内存为 Windows 进程工作集，单位 MiB，峰值取 PeakWorkingSetSize。
- 平衡抽样改变了正类比例。样本结果只用于验证本机流程，不能与论文全测试集指标直接比较。
