GRID-09 高通量模式数据解析与输出任务执行指令
任务概述
为 GRID-09 载荷实现高通量模式（能谱模式）数据的完整解析与标准化输出功能，包括数据包解析、Fits 格式文件生成以及 pipeline 链路集成。

执行步骤
第一阶段：数据包结构分析与解析函数开发
分析 GRID-09 高通量模式数据包结构

查阅 GRID-09 载荷数据包格式文档
确定两类分 bin 模式（50ms/8bin 和 1s/80bin）的二进制结构规范
记录帧头帧尾魔数、各字段偏移量、长度、数据类型和大小端格式
开发数据解析函数

在 detector_new.py 中创建 GRID09_HighFlux_Decoder 类，继承 pattern_api.py 中的 PacketDecoder 类
实现 decode() 方法，按照数据包格式解析时间基准信息、通道号、时间 bin 区间和能量 bin 计数
添加数据校验逻辑，确保数据完整性
第二阶段：Fits 格式输出功能开发
研究 Fermi Fits 格式规范

分析 cspec 和 ctime 两类文件的结构要求
理解 EBOUNDS、SPECTRUM 和 GTI 三个核心模块的数据格式
开发 Fits 输出函数

在 detector_new.py 中实现 GRID09_HighFlux_Fits_Writer 类
实现 EBOUNDS 模块：填充 8/80 个能量 bin 的上下边界
实现 SPECTRUM 模块：存储每个时间 bin 的计数与时间信息
实现 GTI 模块：记录整段数据的总时间边界
适配两类分 bin 模式，分别生成符合规范的 cspec/ctime 格式文件
第三阶段：Pipeline 集成与测试
调整 pipeline_new.py

新增高通量数据解包节点
新增能谱格式化节点
新增 Fits 输出节点
删除 B 方案专属的多层帧解析节点
将新增节点串联至 GRID-09 专属的 pipeline 全链路中
功能测试与验证

使用 GRID-09 的原始二进制高通量测试数据运行 pipeline
验证解析出的 bin 计数和时间信息准确性
验证输出的 Fits 文件可被标准 Fits 读取工具识别
检查 Fits 文件格式是否符合项目规范
代码提交

确保所有修改符合 git commit 规范
提交原子化的 commit，每个 commit 完成一个独立功能点
缺少的信息及需求说明
1. GRID-09 高通量模式数据包的完整二进制帧结构定义
需求原因：这是实现数据解析功能的基础，必须明确每个字段的含义和位置。
功能说明：包括帧头帧尾魔数、各字段的字节偏移、长度、数据类型、大小端格式，用于指导 decode() 方法的实现。

2. GRID-09 8 个 / 80 个能量 bin 对应的能量上下边界标定值
需求原因：Fits 文件的 EBOUNDS 模块需要明确的能量边界信息。
功能说明：这些值用于填充 Fits 文件中的 EBOUNDS 表，定义每个能量 bin 的能量范围，是能谱数据分析的基础。

3. GRID-09 高通量数据包的校验规则
需求原因：确保数据解析的正确性和完整性，避免处理损坏的数据。
功能说明：包括校验和算法、校验字段的位置与计算方式，用于在解析过程中验证数据包的完整性。

4. GRID-09 高通量模式 Fits 输出格式规范细节
需求原因：确保输出的 Fits 文件符合项目标准，能被后续分析工具正确读取。
功能说明：包括 Fits 文件的表结构、关键字定义、数据类型和单位等详细规范，指导 Fits 输出函数的实现。

5. GRID-09 高通量模式数据处理的时间基准信息
需求原因：时间信息是能谱数据分析的关键，需要明确如何从数据包中提取和计算。
功能说明：包括时间戳的格式、精度、参考系以及与 GPS UTC 时间的转换关系，用于正确解析和重建时间信息。

预期成果
完整的 GRID-09 高通量模式数据解析功能，能够从原始二进制数据中提取时间基准、通道号、时间 bin 和能量 bin 计数信息。
符合 Fermi 规范的 Fits 格式输出功能，能够生成包含 EBOUNDS、SPECTRUM 和 GTI 模块的 cspec/ctime 文件。
集成到 pipeline 中的完整处理链路，能够自动处理 GRID-09 高通量模式数据并输出标准格式文件。
完整的测试验证结果，确保功能正确性和数据准确性。
注意事项
在开发过程中，严格遵循项目代码规范和 git 管理规范,在此项全部完成后commet提交。
充分利用 AI agent 的优势，加快开发速度，但遇到不确定的情况及时在项目群中讨论。
在 1-2 周的开发周期内完成基本功能，为后续代码合并讨论做好准备。





GRID-09高通量模式数据解析实现方案
一、代码结构分析
根据代码分析,当前项目采用以下架构:

pipeline_new.py: 定义整个pipeline的节点及其连接关系
detector_new.py: 实现各节点具体使用的函数,主要使用pattern_api.py中的类和方法
pattern_api.py: 提供数据处理通用范式API,包括ProtocolParser、PacketDecoder、BulkIO等核心类
二、GRID-09高通量模式数据包结构
根据GRID-HFlux_QuickProcess.py文件,GRID-09高通量模式有两种分bin模式:

1. 50ms/8bin模式 (HFlux50ms)
帧头: 0x1A 0x2B 0x3C (3字节)
帧尾: 0x4D 0x5E 0x6F (3字节)
总长度: 510字节
数据结构:
字节3: channel (1字节)
字节4-11: usc (8字节,大端)
字节12-15: utc (4字节,大端)
字节16-23: pps (8字节,大端)
字节24-503: 能谱数据区
每个时间bin占8字节,包含8个能量bin的计数(每个1字节)
最多60个时间bin,有效bin数由字节504指定
字节504: validbin (1字节,有效时间bin数)
字节506-509: CRC16校验 (2字节,大端)
2. 1s/80bin模式 (HFlux1000ms)
帧头: 0xA1 0xB2 0xC3 (3字节)
帧尾: 0xD4 0xE5 0xF6 (3字节)
总长度: 510字节
数据结构:
每个时间bin占100字节,包含:
字节0-7: usc (8字节,大端)
字节8-11: utc (4字节,大端)
字节12-19: pps (8字节,大端)
字节20-99: 能谱数据(80个能量bin,每个1字节)
最多5个时间bin,有效bin数由字节504指定
字节504: validbin (1字节,有效时间bin数)
字节506-509: CRC16校验 (2字节,大端)
三、实现步骤
步骤1: 在detector_new.py中添加GRID09_HighFlux_Decoder类
python
 复制
 插入
 新文件

class GRID09_HighFlux_Decoder(PacketDecoder):
    """GRID-09高通量模式数据解码器"""
    
    def __init__(self, mode='50ms'):
        """
        Args:
            mode: '50ms' or '1s',指定分bin模式
        """
        self.mode = mode
        if mode == '50ms':
            self.time_bin_width = 0.05  # 50ms
            self.num_energy_bins = 8
            self.max_time_bins = 60
        else:  # '1s'
            self.time_bin_width = 1.0   # 1s
            self.num_energy_bins = 80
            self.max_time_bins = 5
步骤2: 在detector_new.py中添加GRID09_HighFlux_Fits_Writer类
python
 复制
 插入
 新文件

class GRID09_HighFlux_Fits_Writer:
    """GRID-09高通量模式FITS格式输出器"""
    
    def __init__(self, mode='50ms'):
        """
        Args:
            mode: '50ms' or '1s',指定分bin模式
        """
        self.mode = mode
        if mode == '50ms':
            self.energy_bins = 8
            self.fits_type = 'ctime'  # 窄时间bin-宽能量bin
        else:
            self.energy_bins = 80
            self.fits_type = 'cspec'  # 宽时间bin-窄能量bin
步骤3: 在pipeline_new.py中添加高通量处理节点
需要添加以下节点:

highflux_unpacker: 高通量数据解包节点
highflux_formatter: 能谱格式化节点
highflux_fits_writer: FITS输出节点
四、缺少的信息清单
根据任务需求和现有代码分析,以下信息是完成GRID-09高通量模式数据解析所必需的:

1. GRID-09高通量模式数据包的完整二进制帧结构定义
需求原因: 这是实现数据解析功能的基础,必须明确每个字段的含义和位置。

需要的信息:

✓ 帧头帧尾魔数: 已从GRID-HFlux_QuickProcess.py获取
✓ 各字段的字节偏移、长度、数据类型、大小端格式: 已从GRID-HFlux_QuickProcess.py获取
✓ 数据包总长度: 已确认(510字节)
✗ 校验字段的位置与计算方式: 需要确认CRC16算法是否与SCI/TEL包一致
✗ 有效时间bin数的含义: 需要确认validbin字段是否表示实际有效的时间bin数量
2. GRID-09 8个/80个能量bin对应的能量上下边界标定值
需求原因: FITS文件的EBOUNDS模块需要明确的能量边界信息。

需要的信息:

✗ 8个能量bin的能量边界值(keV): 需要标定组提供
✗ 80个能量bin的能量边界值(keV): 需要标定组提供
✗ 能量bin的划分规则: 线性分布还是对数分布
3. GRID-09高通量数据包的校验规则
需求原因: 确保数据解析的正确性和完整性,避免处理损坏的数据。

需要的信息:

✗ 校验和算法: 是否与SCI/TEL包使用相同的CRC16算法
✗ 校验字段的位置: 字节506-509的完整定义
✗ 校验数据范围: 是对整个数据包还是仅对特定区域进行校验
4. GRID-09高通量模式FITS输出格式规范细节
需求原因: 确保输出的FITS文件符合项目标准,能被后续分析工具正确读取。

需要的信息:

✗ FITS文件的表结构: EBOUNDS、SPECTRUM、GTI三个模块的详细字段定义
✗ 关键字定义: FITS头部的标准关键字及其含义
✗ 数据类型和单位: 各字段的数据类型、单位和格式规范
✗ cspec/ctime文件的具体差异: 两种文件格式在字段上的具体区别
5. GRID-09高通量模式数据处理的时间基准信息
需求原因: 时间信息是能谱数据分析的关键,需要明确如何从数据包中提取和计算。

需要的信息:

✓ 时间戳格式: 已确认(UTC为4字节大端,PPS为8字节大端,USC为8字节大端)
✗ 时间精度: USC的分辨率(已知为20MHz晶振)
✗ 时间参考系: GPS UTC时间的具体格式和参考系
✗ 时间同步机制: USC、UTC、PPS三者之间的同步关系
✗ 时间bin的时间计算: 如何从USC计算每个时间bin的绝对时间
6. GRID-09高通量模式的触发条件
需求原因: 了解何时会进入高通量模式,以便在pipeline中正确处理。

需要的信息:

✗ 高通量模式的触发条件: 计数率阈值或其他触发条件
✗ 模式切换机制: 如何在特征量模式和高通量模式之间切换
✗ 数据包的混合情况: 同一数据文件中是否可能同时存在特征量和高通量数据包
五、建议的实施顺序
第一阶段: 完成数据包解析功能

实现GRID09_HighFlux_Decoder类
使用测试数据验证解析结果的正确性
第二阶段: 实现FITS格式输出

实现GRID09_HighFlux_Fits_Writer类
生成符合规范的FITS文件
第三阶段: 集成到pipeline

在pipeline_new.py中添加相关节点
调整节点连接关系
进行全流程测试
六、测试验证计划
使用GRID-09的原始二进制高通量测试数据运行pipeline
验证解析出的bin计数和时间信息准确性
验证输出的FITS文件可被标准FITS读取工具识别
检查FITS文件格式是否符合项目规范
以上是基于现有代码分析和任务需求得出的完整实现方案和缺少的信息清单。建议先获取缺少的关键信息,特别是能量边界标定值和FITS格式规范,然后再开始编码实现。

