# Big-Vul 同文件上下文实验

## 数据来源与范围

原 50 个样本全部按原始索引和 processed_func 与 test.csv 对齐。原始数据集的 [字段说明](https://github.com/ZeoVan/MSR_20_Code_vulnerability_CSV_Dataset) 将 func_before 定义为修复前函数，lines_before 是修改行。CSV 本身没有完整源文件。sources.json 仅供本地获取和验证，记录历史仓库、版本、文件名和函数。只取原记录指向的历史文件，没有扫描项目或获取其他文件。files 内每个 .txt 是历史文件，配套 .json 记录 URL 和 SHA-256。不同样本可能来自同一文件。

[覆盖表](coverage.csv) 显示 50/50 个样本可找回所在的修复前源文件。去注释及空白后 49 个 func_before 可唯一匹配。第 4 个 befa462781a16d45 在历史文件中比数据集多 5 行。其函数首尾唯一定位，保留原 processed_func 作为目标，额外代码仅在历史上下文中可见。comparison.csv 的 matched_only 行剔除此例。历史文件用于上下文，未从补丁重建。原始文件含开源版权声明，保留在本机。

完整上下文在本实验中限定为同一源文件的完整代码，去注释和空白行，未展开头文件、调用方、构建配置或运行期信息。模型看不到文件路径、修复内容、元数据、标签、轨迹或其他样本。代码中的常量、include 等保留。函数在单独的目标区给出，源文件中保留其所在位置。只要求分类目标函数。未执行任何样本代码。

## 冒烟结果

原顺序前五例，3 个负例和 2 个正例，G1 全对。每组两轮共 10 次判断。历史 G2/G3 读取原有记录，G4/G5 用 [新版系统提示](prompt.yaml) 和相同的用户消息结构。G4 的 Classifier estimate 为 unavailable，G5 为原 G1 整数。均采用 MiniMax-M4，温度 0.01、low、最大输出 4096、单次提交、无工具。按 sample_id 和 run_id 配对。

|组别|准确率|平均输入|平均输出含推理|平均总 Token|平均秒|
|---|---:|---:|---:|---:|---:|
|G2 原函数|9/10|333.3|642.7|976.0|9.74|
|G3 原函数加预测|10/10|338.0|144.1|482.1|3.23|
|G4 同文件|10/10|19747.4|282.6|20030.0|6.58|
|G5 同文件加预测|10/10|19748.4|184.9|19933.3|4.68|

G4 相对 G2 纠正 570252f960782954 第一轮的一次漏报，平均总 Token 达 20.52 倍。G5 相对 G3 无类别变化，平均总 Token 达 41.35 倍。G5 比 G4 少 96.7 个 Token，约 0.48%。排除第 4 例后，G2 为 7/8，其余为 8/8。样本数小且 G3 已满分，无法据此判定外部预测是否有额外帮助。旧组和新组的 Prompt、上下文、服务调用时段同时变化，不支持把差异单独归因于上下文。验证纯上下文效应需补充同版提示的函数组。

G4/G5 新增 399633 Token，其中缓存命中输入 172796。按前轮公开单价估算合计 1.256 元，套餐实际扣费未知。按输入字符数与实测 Token 比例，全量仅作约 400 万 Token 的数量级预估，实际取决于不同文件内容。

[对比表](results/smoke/comparison.csv) · [逐样本结果](results/smoke/pairs.csv) · [配对变化](results/smoke/changes.csv) · [审计](results/smoke/checks.json)

## 本地复核

在项目根目录使用既有 experiment 环境。prepare.py 离线检查已下载文件。第二条命令读取原轨迹核对全部请求、真实提示和服务用量，不调用 API。

    python experiment/context/prepare.py
    python experiment/context/analyze.py 5

fetch.py 50 仅补下载缺少的原始文件。run_context.py 5 使用项目 .env 的密钥，仅对缺失的记录调用 MiniMax。参数 50 表示补齐全量，需先完成 5 例检查。不要并发运行。pending.json 表示有在途或用量未确认请求。评测结果目录的 evaluated.jsonl 在评测端合并标签，轨迹路径以 experiment/context 为基准。原有 G1/G2/G3 结果没有修改。
