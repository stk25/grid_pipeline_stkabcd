"工作流"

import os

from detectors_b import GRIDBDetectorNew

import grid_pipeline as gp

from pattern_api import (
    BulkIO,
    # ElementWise,
    # Aggregate,
    # GroupBy,
    # LookupTable,
    # Classifier,
)

from utils import (
    PipelineConfig,
    # find_unprocessed_files,
    record_processed_file,
    save_packets_to_fits,
    load_packets_from_fits,
    # create_spectrum_column,
    save_unpacked_data,
    # save_reconstructed_events,
    # save_evt_data,
    # load_energy_edges,
    # create_detector
)

class PatternNodes():
    "常用的 ProcessNode 实例"
    def __init__(self, config: PipelineConfig, detector: GRIDBDetectorNew):
        self.config = config
        self.detector = detector

    # 桥接节点
    def bridge(self, node_name: str):
        "连接两个 stage 的节点"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            "把文件名与 output_path 组装到一起"
            results = []
            for item in batch.data:
                results.append(
                    os.path.join(item['output_path'], item['output_file'])
                )
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode(node_name, func)

    # ================================================================
    # Stage 1: 数据提取
    #     使用 ProtocolParser 通过具体的 detector 方法实现
    # ================================================================

    def file_reader(self):
        "读入数据文件"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read raw data from file using BulkIO."""
            results = []
            for item in batch.data:
                file_path = item
                data = BulkIO.read(file_path, fmt='binary')
                results.append({
                    'file_path': file_path,
                    'data': data,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("file_reader", func)

    def lvds_unpacker(self):
        "使用 ProtocolParser 提取所有的 LVDS 协议帧"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack LVDS packets using ProtocolParser."""
            results = []
            for item in batch.data:
                data = self.detector.find_and_unpack_lvds_packets(item['data'])
                results.append({
                    'file_path': item['file_path'],
                    'data': data,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("lvds_unpacker", func)

    def app_unpacker(self):
        "使用 ProtocolParser 提取所有的应用层协议帧"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack application-layer packets using ProtocolParser."""
            results = []
            for item in batch.data:
                data = self.detector.find_and_unpack_app_packets(item['data'])
                results.append({
                    'file_path': item['file_path'],
                    'data': data,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("app_unpacker", func)

    def tte_classifier(self):
        "使用 ProtocolParser.parse_batch 提取所有的特征量模式数据帧"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Classify TTE frames using ProtocolParser.parse_batch."""
            results = []
            for item in batch.data:
                data = item['data']
                data_sci = data['sci'] if isinstance(data, dict) else data
                valid_frame_data = item.get('valid_frame_data', {})
                self.detector.find_and_classify_tte_frames(
                    data_sci, valid_frame_data
                )
                results.append({
                    'file_path': item['file_path'],
                    'data': item['data'],
                    'valid_frame_data': valid_frame_data,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("tte_classifier", func)

    def spec_classifier(self):
        "使用 ProtocolParser.parse_batch 提取所有的能谱模式 (高通量模式) 数据帧"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Classify SPEC frames using ProtocolParser.parse_batch."""
            results = []
            for item in batch.data:
                data = item['data']
                data_sci = data['sci'] if isinstance(data, dict) else data
                valid_frame_data = item.get('valid_frame_data', {})
                self.detector.find_and_classify_spec_frames(
                    data_sci, valid_frame_data
                )
                results.append({
                    'file_path': item['file_path'],
                    'data': item['data'],
                    'valid_frame_data': valid_frame_data,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("spec_classifier", func)

    def hk_handler(self):
        "使用 ProtocolParser.parse_batch 提取所有的 HK 数据帧"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Handle HK frames using ProtocolParser.parse_batch."""
            results = []
            for item in batch.data:
                data = item['data']
                data_hk = data['hk'] if isinstance(data, dict) else data
                valid_frame_data = item.get('valid_frame_data', {})
                self.detector.find_and_handle_hk_frames(
                    data_hk, valid_frame_data
                )
                results.append({
                    'file_path': item['file_path'],
                    'data': item['data'],
                    'valid_frame_data': valid_frame_data,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("hk_handler", func)

    def packet_saver(self):
        "把所提取出的数据帧保存为 FITS 文件"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save packets to FITS using BulkIO."""
            results = []
            for item in batch.data:
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                base_name = basename.split('.')[0] if '.' in basename else basename
                output_filename = f"{self.detector.short_name}_pac_{base_name}.fits"
                save_packets_to_fits(
                    item['valid_frame_data'], self.config.output_path, output_filename
                )
                record_processed_file(file_path, self.config.processed_log)
                results.append({
                    'file_path': file_path,
                    'output_path': self.config.output_path,
                    'output_file': output_filename,
                    'packets': item['valid_frame_data'],
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("packet_saver", func)

    # ================================================================
    # Stage 2: 数据解包
    #     使用 PacketDecoder 通过 detector.unpack_packets 方法实现
    # ================================================================

    def packet_reader(self):
        "读取 stage1 存储的原始数据文件"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read packets from FITS using BulkIO helpers."""
            results = []
            for item in batch.data:
                file_path = item
                packets_all_info = load_packets_from_fits(file_path)
                results.append({
                    'file_path': file_path,
                    'packets_all_info': packets_all_info,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("packet_reader", func)

    def event_unpacker(self):
        "解包特征量模式的数据"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack EVENT packets using PacketDecoder."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked = item.get('unpacked_data_all_info', {})
                if 'EVENTS' in packets_all_info:
                    pkts = packets_all_info['EVENTS'][2]
                    if pkts:
                        unpacked['EVENTS'] = self.detector.unpack_packets('EVENTS', pkts)
                results.append({
                    'file_path': item['file_path'],
                    'packets_all_info': packets_all_info,
                    'unpacked_data_all_info': unpacked,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("event_unpacker", func)

    def spec_unpacker(self):
        "解包能谱 (高通量) 模式的数据"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack SPECTRA packets using PacketDecoder."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked = item.get('unpacked_data_all_info', {})
                if 'SPECTRA' in packets_all_info:
                    pkts = packets_all_info['SPECTRA'][2]
                    if pkts:
                        unpacked['SPECTRA'] = self.detector.unpack_packets('SPECTRA', pkts)
                results.append({
                    'file_path': item['file_path'],
                    'packets_all_info': packets_all_info,
                    'unpacked_data_all_info': unpacked,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("spec_unpacker", func)

    def hk_unpacker(self):
        "解包 HK 数据"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Unpack HOUSEKEEPING packets using PacketDecoder."""
            results = []
            for item in batch.data:
                packets_all_info = item['packets_all_info']
                unpacked = item.get('unpacked_data_all_info', {})
                if 'HOUSEKEEPING' in packets_all_info:
                    pkts = packets_all_info['HOUSEKEEPING'][2]
                    if pkts:
                        unpacked['HOUSEKEEPING'] = self.detector.unpack_packets(
                            'HOUSEKEEPING', pkts
                        )
                results.append({
                    'file_path': item['file_path'],
                    'unpacked_data_all_info': unpacked,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("hk_unpacker", func)

    def unpacked_data_saver(self):
        "把解包出的数据帧保存为 FITS 文件"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Save unpacked data to FITS."""
            results = []
            for item in batch.data:
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                if basename.startswith(f"{self.detector.short_name}_pac_"):
                    output_filename = basename.replace('_pac_', '_unp_')
                else:
                    base_name = basename.split('.')[0] if '.' in basename else basename
                    output_filename = f"{self.detector.short_name}_unp_{base_name}.fits"
                output_path = os.path.join(self.config.output_path, 'unpacked_data')
                save_unpacked_data(
                    item['unpacked_data_all_info'],
                    output_path, output_filename,
                )
                record_processed_file(file_path, self.config.get_unpacker_log())
                results.append({
                    'file_path': file_path,
                    'output_path': output_path,
                    'output_file': output_filename,
                    'unpacked_data': item['unpacked_data_all_info'],
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("unpacked_data_saver", func)


class Workflow():
    "天格计划 pipeline 的 workflow"
    def __init__(self, config: PipelineConfig, detector: GRIDBDetectorNew, name: str):
        self.config = config
        self.detector = detector
        # 初始化 workflow
        self.workflow = gp.Workflow(name)
        wf_config = gp.WorkflowConfig()
        wf_config.execution_mode = "sequential"
        wf_config.metrics_enabled = True
        self.workflow.configure(wf_config)

    def build(self, nodes: list):
        "构建 workflow"
        for node in nodes:
            self.workflow.add_node(node)
        for src, dst in zip(nodes[:-1], nodes[1:]):
            self.workflow.connect(src.name, dst.name, gp.EdgeMode.STREAM)
