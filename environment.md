# 本地环境检查记录

2026-12-19，Windows PowerShell 终端环境下只读检查。容量按 GiB 计算，可用量为检查时的快照。

| 项目 | 实测结果 |
| --- | --- |
| 系统 | Windows 11 专业版 10.0.26300 |
| CPU | AMD Ryzen 5 3500U，4 核 8 线程 |
| 内存 | 安装 12 GiB（4 + 8），系统可见 9.94 GiB，检查时可用 1.16 GiB |
| GPU | AMD Radeon Vega 8 Graphics，Windows 报告 AdapterRAM 为 2 GiB，核显共享内存，不能据此确定独立显存容量 |
| GPU 驱动 | 26.20.14048.2 |
| Python | 3.12.5 |
| Git | 2.54.0.windows.1 |
| Conda | 当前命令路径和用户目录下的 miniconda3、anaconda3 默认位置均未找到 |
| PyTorch | 2.12.1+cpu，torch.version.cuda 为 None，torch.cuda.is_available() 返回 False |
| CUDA 工具 | 当前命令路径未找到 nvidia-smi 和 nvcc |
| 磁盘可用 | C 盘 13.41 GiB，D 盘 183.49 GiB |

当前 PyTorch 环境可使用 CPU。普通本地推理可从 batch size 1 开始，先释放内存再测量峰值。该配置未经模型实测。

本记录为初始环境快照。后续 LineVul 离线分类实测结果见 [报告](REPORT.md)。
