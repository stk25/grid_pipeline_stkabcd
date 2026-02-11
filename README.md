# GRID Pipeline Project

> 仓库维护者：**Zeng Xian, GRID team**

> 用途：统一的 GRID 数据处理与可视化流水线（pipeline）工程，涵盖载荷处理、快速质检（quicklook）、与部署说明。

---

## 参考输入原始文件的下载链接：
https://cloud.tsinghua.edu.cn/d/e47e6d0d828e464d89d6/

---

## 项目目录结构

```
.
├─docs                          # 说明文档
│  ├─GIRD-11B                   # GRID-11B 说明文档
│  ├─GRID-02                    # GRID-02  说明文档
│  ├─GRID-09B                   # GRID-09B 说明文档
│  └─温度偏压标定数据
│      ├─03B
│      ├─04
│      ├─05B
│      ├─07
│      ├─10B_ch012
│      └─11B_ch012
|
├─grid11b_quicklook             # 基于 pipeline 产出的“快速浏览”可视化
│  └─quicklook-frontend         # 轻量可视化 Web 网页前端
|
├─readme                        # 部署与运维说明文档（补充 README 的细节）
│  ├─MD                         # markdown 格式
│  └─PDF                        # pdf 格式
|
└─src                           # 核心源码：pipeline 及各类“载荷”处理模块
|   ├─detectors                 # 探测器类定义
|   └─temp_bias_data            # 温度偏压标定数据
|   
| README.md                     # 本文件
```

---

## 环境与依赖

### Python 环境

- 推荐使用 Python 3.8 及以上版本。

### 必需依赖

流水线依赖以下第三方库：

- `numpy`：数值运算与数组处理
- `astropy`：FITS 文件读写与时间处理
- `tqdm`：进度条显示
- `numba`：CRC 等耗时计算的加速
- `crc32c`：CRC32 校验（部分校验代码会调用）

使用 `pip` 安装示例：

```bash
pip install numpy astropy tqdm numba crc32c
```

---

## 代码结构概览

本目录下的主要文件/模块：

- `main.py`：程序入口，控制 4 个处理阶段的执行顺序，并选择使用哪一种探测器配置。
- `packet_extractor.py`：从原始 `.dat` 数据中提取 LVDS 报文，并保存为 FITS。
- `data_unpacker.py`：读取报文 FITS，解包为中间物理量数据。
- `event_reconstructor.py`：根据探测器标定系数重建事件能量和时间。
- `file_formatter.py`：将重建后的事件写为标准 evt FITS 文件。
- `paths.py`：输入/输出路径与日志路径配置。
- `utils.py`：查找未处理文件、记录已处理文件等通用工具函数。
- `detectors/`：不同载荷/试验环境对应的探测器定义与解析逻辑。

---

## 配置与参数说明

### 1. 选择探测器（payload）

在 `main.py` 中，通过修改 `payload_number` 选择使用哪一种探测器：

```python
payload_number = 'GRID-11B'
# payload_number = 'NanJinDaXue-GRID-Ground-Test'
```

可选值：

- `'GRID-11B'`：GRID-11B 星上载荷数据
- `'NanJinDaXue-GRID-Ground-Test'`：南京大学 GRID 地面测试数据

不同的探测器会使用不同的解析规则和输出路径。

### 2. 输出目录配置（paths.py）

输出路径主要由 `paths.py` 控制，其中：

- `output_dir`：流水线最终的输出根目录
- 各阶段输出子目录：
  - `path_packets = 'packets'`
  - `path_unpacked_data = 'unpacked_data'`
  - `path_events = 'events'`
  - `path_evt_files = 'evt_files'`

当前开发环境下，`paths.py` 中的默认配置为：

```python
output_dir = join(r'E:\GRID\PROJECT\PRE_PIPELINE\output_files')
```

如果希望将结果保存到其他磁盘或路径，请修改上述路径为你自己的输出目录。

> 注意：在各个阶段的代码中，实际使用的是 `detector.output_path` 与 `paths.path_*` 组合后的路径。  
> 对于 `GRID-11B` 探测器，其 `output_path` 默认也指向 `E:\GRID\PROJECT\PRE_PIPELINE\output_files`，如有需要也可以在 `detectors/detector_grid_11b.py` 中修改。

### 3. 输入原始数据路径与批处理方式

原始数据文件的查找模式定义在 `packet_extractor.py` 的 `extract_packets` 函数中：

```python
path_pattern = os.path.join(
    r'E:\GRID\PROJECT\PRE_PIPELINE\input_files',
    'JL1PT02A03_*',
    '*.dat'
)
```

- 请将 `E:\GRID\PROJECT\PRE_PIPELINE\input_files` 修改为你实际存放原始数据的根目录；
- `JL1PT02A03_*` 一般对应某个星次或批次的子目录，可按实际情况调整。

程序会根据该通配符模式查找所有原始文件，并使用日志文件自动跳过已经处理过的文件。


### 4. 通过 `unprocessed_files` 指定单个原始文件（可选）

如果你只想对某一个（或少数几个）原始数据文件进行处理，而不是整批运行，可以在 `packet_extractor.py` 中手动指定 `unprocessed_files` 列表。

在 `extract_packets` 函数中，默认逻辑如下：

```python
processed_log = os.path.join(detector.output_path, paths.path_log, paths.log_processed_raw_data)
unprocessed_files = utils.find_unprocessed_files(path_pattern, processed_log)
```

你可以改为手动指定，例如：

```python
processed_log = os.path.join(detector.output_path, paths.path_log, paths.log_processed_raw_data)

# 只处理一个特定的原始文件
unprocessed_files = [
    r'E:\GRID\PROJECT\PRE_PIPELINE\input_files\JL1PT02A03_20250101_0001\raw_0001.dat',
]
```

或者指定多个文件：

```python
unprocessed_files = [
    r'path-1\raw_0001.dat',
    r'path-2\raw_0002.dat',
]
```

这样，第一阶段将只会处理你列出的这些文件。  
后续阶段（`data_unpacker.py`、`event_reconstructor.py`、`file_formatter.py`）会自动读取上一阶段生成的 FITS 文件作为输入，无需额外更改。


### 5. 日志与增量处理机制

每个阶段都会在 `log` 子目录中记录已处理文件的列表，例如：

- `processed_raw_data.log`
- `processed_packets.log`
- `processed_unpacked_data.log`
- `processed_events.log`

`utils.find_unprocessed_files` 会根据这些日志文件跳过已处理的输入，实现增量处理。  
如果希望重新处理某个文件，可以：

- 删除对应日志文件中的该行；
- 或者直接删除整个日志文件，重新从头处理该阶段所有输入。

---

## 运行程序

### 1. 准备工作

1. 按前文说明安装好 Python 及所需依赖包；
2. 根据实际情况修改：
   - `main.py` 中的 `payload_number`；
   - `paths.py` 中的 `output_dir`；
   - `packet_extractor.py` 中的 `path_pattern`（以及可选的 `unprocessed_files`）。
3. 确认原始数据文件已经放到对应目录。

### 2. 命令行运行

在 `src` 目录下执行：

```bash
python main.py
```

程序将按顺序执行四个阶段，并在终端打印类似信息：

- `Extracting packets...`
- `Unpacking data...`
- `Reconstructing events...`
- `Formatting files...`
- `Process complete.`

### 3. 输出结果位置

以 `GRID-11B` 为例，最终的目录结构大致如下（路径仅供参考）：

- `E:\GRID\PROJECT\PRE_PIPELINE\output_files\packets\`：报文提取结果（FITS）
- `E:\GRID\PROJECT\PRE_PIPELINE\output_files\unpacked_data\`：解包后的中间数据（FITS）
- `E:\GRID\PROJECT\PRE_PIPELINE\output_files\events\`：重建的事件文件（FITS）
- `E:\GRID\PROJECT\PRE_PIPELINE\output_files\evt_files\`：最终标准 evt FITS 文件
- `E:\GRID\PROJECT\PRE_PIPELINE\output_files\log\`：各阶段处理日志

你可以根据科学分析需求，重点使用 `evt_files` 目录中的事件文件，或在中间阶段的 FITS 文件上做进一步调试与检查。

---

## 分支策略与提交规范

### 分支说明

* **`master`**：受保护的稳定分支，对应**已发布**或**可随时发布**状态；仅通过 PR 合并，需通过 CI。
* **`dev`**：日常开发集成分支；功能分支合并目标。
* **`grid-xx-feature/*`**：功能开发分支（从 `dev` 切出），分支名中需包含分支开发的载荷名称，完成后发起 PR 合并至 `dev`。

### 提交信息（Commit）

* 请在每条提交信息里加上如下关键词 (key-word)：
  * `feat:` 新功能
  * `fix:` 缺陷修复
  * `docs:` 文档更新
  * `refactor:` 重构
  * `test:` 测试

* 示例提交：
- `feat(grid-11b): 支持 grid-11b 载荷的完整日志查看`
- `fix(grid-11b): 修复 gird-11b 载荷在输入文件中缺少 housekeeping 文件时报错的问题`
- `refactor(grid-11b): 重构 grid-11b 载荷处理程序在 extractor 部分的代码，提升代码性能`
- `docs(repo): 更新了仓库整体的 README.md 文档，增加了团队协作要求的说明`

---

## 许可证
本项目采用 **PolyForm Noncommercial 1.0.0** 许可：允许学术/研究用途的使用、修改与再分发，但**禁止任何商业用途**。  
若有商业合作或再授权需求，请联系仓库维护者（Zeng Xian, GRID）。

---
