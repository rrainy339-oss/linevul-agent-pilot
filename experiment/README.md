# LineVul 与 mini-SWE-agent 的封闭分类预实验

在 Windows PowerShell 中，从项目根目录运行。当前机器已就绪，使用系统 Python 3.12.5 和 experiment/vendor 内的官方 Agent。无需启动 Ollama 桌面应用，也无需 API Key。

## 复现

```powershell
python experiment/pilot.py --fresh
```

这条命令在 experiment/replications/时间戳 下从头抽样、测试、推理和汇总。复用同一份模型文件，保留原始实验。若中断，在相同目录继续运行时指定 `python experiment/pilot.py --output experiment/replications/时间戳`。请用实际目录名替换时间戳。

| 操作 | 命令 |
|---|---|
| 续跑主实验并重新汇总 | `python experiment/pilot.py` |
| 只检查主实验前五例 | `python experiment/pilot.py --smoke` |
| 只做评测 | `python experiment/scripts/evaluate.py 50` |
| 运行回归测试，包含独立重抽样 | `python experiment/scripts/test_pilot.py` |

每个阶段先执行 G1，再读取其成功记录执行 G2 和 G3，最后合并标签。每个样本成功后追加写入。按组、样本 ID 和轮次跳过成功记录。失败保留，重启可重试。服务故障时先记下当前失败再停止。请勿并发启动多个实验，固定本机端口为 11557。不要使用 Python -O，数据审计依赖 assert。

## 环境与资源

- Windows 11，Python 3.12.5，PyTorch 2.12.1+cpu，4 个推理线程，无 CUDA。实验代码位于普通目录，未初始化 Git。LineVul 使用父目录的官方检出，commit 为 `9401ec6e60b762a9308645961268203244bee048`。模型定义见 ../LineVul/linevul/linevul_model.py，预处理依据同目录 linevul_main.py。复用了 ../evaluate.py 的本地加载思路。
- 官方 [mini-SWE-agent v3.1.0](https://github.com/SWE-agent/mini-swe-agent/tree/v3.1.0) 来自 PyPI wheel。对应 Git 标签指向 `eea7bc9f9c5eed05a176203c4eb8734c95d26e1e`，已用 git ls-remote 核对。实际 default.py SHA-256 为 `a8e54eb99303cf95fde5910138a2839e9c1a1a517f8b5721197dae374ce5c649`。使用原始 DefaultAgent 和 FullContext。仅适配模型与封闭环境，不依赖官方 CLI、云模型或容器功能。
- Ollama 0.30.11，Qwen2.5-Coder 0.5B Q4_K_M，模型存放于 experiment/models。启动本地服务时禁用云功能、单并发、只绑定回环地址。配置中的 digest 校验模型清单。所有实验请求仅发送至该服务。没有付费 API 或密钥读取逻辑。
- ../assets 内必须有 12heads_linevul_model.bin、config.json、merges.txt、vocab.json、test.csv，校验依据 ../sha256.json。权重为完整 PyTorch state_dict，含编码器，无需另下载基础权重。离线初始化 RoBERTa，校验两个旧位置缓冲区，再严格加载 402 个状态项。词表大小 50265，特殊符号 ID 为 0、1、2，最多 510 个正文 Token，再补至 512。eval 与 inference_mode 下执行，正类概率严格大于 0.5 判为 1。

迁移环境时复制上述目录和模型。若本机尚未配置 Python 依赖，可在干净的 Python 3.12 环境中运行以下命令。第二条只在缺少 vendor 时需要。官方包仅安装本实验使用的核心路径，未安装全套可选运行后端。

```powershell
python -m pip install -r experiment/requirements.lock.txt
python -m pip install --target experiment/vendor --no-deps mini-swe-agent==3.1.0
```

requirements.txt 记录直接依赖，requirements.lock.txt 另外固定其依赖树。实验结束时自动生成 REPORT.md。单独刷新报告可运行 `python experiment/scripts/report.py`。changes.csv 是 pairs.csv 中判断发生变化的配对。

## 数据与控制变量

抽样脚本是评测端的数据准备步骤。读取 Big-Vul test.csv 的 processed_func 和 target，使用去首尾空白后 40 至 600 字符、含左花括号且以右花括号结尾的函数。排除注释标记和可能直接提示标签的词，规则见 scripts/prepare_data.py。去除全部空白后做 SHA-256 去重，冲突标签整组排除。按原始次序建立负类、正类候选池，依次随机抽取各 25 个再打乱，种子 42。前五例属于正式样本。未使用旧 predictions.csv。合成函数仅用于启动验证。

data/samples.jsonl 只含代码及内容哈希 ID。data/private 保存抽样索引和标准答案。模型输入仅包含函数内容和共同提示，G3 在用户消息末尾追加一行 External classifier prediction 和离线类别。没有传入 ID、文件名、项目名、置信度或评测信息。样本内容不执行。各次调用均创建新 Agent、环境和消息。使用同一推理进程时底层前缀缓存可能复用，无法据此主张计算资源完全隔离。

两组均为一次模型调用，零工具，温度 0，种子 42，上下文 2048，最多生成 6 个 Token，整数枚举 0 或 1。HTTP 超时和 Agent 时间限制均为 90 秒。每个批次按样本奇偶交替组别，再交换组别，重复两轮。按样本与轮次配对。确定性重复不能视作独立样本。

## 输出

- results/G1.jsonl、G2.jsonl、G3.jsonl 为无标签原始运行记录。G1 保存 logits、概率、原长度、截断和前向时间。trajectories 存储官方轨迹、请求及服务原始响应。
- results/smoke 和 results/summary 下的 evaluated.jsonl 为评测后记录，failures.jsonl 为失败尝试，checks.json 给出覆盖数。缺失或失败不会当作预测 0，统计以成功项为分母，未完成时返回非零状态。
- classification.csv 与 confusion.csv 按轮及合并输出。未定义指标留空。efficiency.csv 为每条成功记录均值。G1 不使用 LLM，Token 项留空。Agent 时间含请求和轨迹写入，G1 含分词和前向，不含加载。pipeline_s 为每次全额计入 G1，amortized_s 按两轮复用同一份 G1 均摊。费用只计 API，未计电力或硬件折旧。
- pairs.csv 中 change 为 G3 正确性减 G2 正确性。impact.csv 中 C 为正确，W 为错误，顺序为 G2、G3。improved 和 harmed 的分母是组内全部配对，repair_given_wrong 和 loss_given_correct 分别以 G2 错误和正确的次数为分母。agreement 为类别一致率，无法直接识别采纳行为。
