"工作流"

import os

import numpy as np
from astropy.io import fits

from detectors_b import GRIDBDetectorNew

import grid_pipeline as gp

from pattern_api import (
    BulkIO,
    ElementWise,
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
    save_evt_data,
    # load_energy_edges,
    # create_detector
)

T_REF_ISOT = '2018-01-01T00:00:00.000'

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

    # ================================================================
    # Stage spectra: 能谱模式信息整理
    #     通过 detector.unpack_packets 方法实现
    # ================================================================

    def spec_data_reader(self):
        "读取 stage2 存储的数据文件中能谱模式的信息"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Read unpacked SPECTRA data from FITS."""
            results = []
            for item in batch.data:
                file_path = item
                with fits.open(file_path) as hdu_list:
                    spec_hdu = hdu_list['SPECTRA']
                    data = {
                        'utcs': np.array(spec_hdu.data['UTC'], dtype=np.uint32),
                        'ts_refs': np.array(spec_hdu.data['TIMESTAMP_REF'], dtype=np.uint64),
                        'ts_offsets': np.array(spec_hdu.data['TIMESTAMP_OFFSET'], dtype=np.uint64),
                        'channels': np.array(spec_hdu.data['CHANNEL'], dtype=np.uint16),
                        'event_nums': np.array(spec_hdu.data['EVENT_NUM'], dtype=np.uint32),
                        'long_spectra': np.array(spec_hdu.data['LONG_SPECTRA'], dtype=np.uint16),
                        'short_spectra': np.array(spec_hdu.data['SHORT_SPECTRA'], dtype=np.uint16)
                    }
                    results.append({
                        'file_path': file_path,
                        'data': data
                    })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("spec_data_reader", func)

    def data_deduplication(self):
        "按照 (utc, channel, event_number) 的方式进行去重"
        # TODO: 考虑是否需要提取出 pattern_api
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                data = item['data']
                # 找出所有不重复的 (utc, channel, event_number) 编号
                utcs = data['utcs']
                channels = data['channels']
                event_nums = data['event_nums']
                keys = np.rec.fromarrays(
                    [utcs, channels, event_nums],
                    names='utc,channel,event_number'
                )
                _, unique_idx = np.unique(keys, return_index=True)
                unique_idx = np.sort(unique_idx)
                # 填充所有需要的数据
                data_dedup = {
                    'utcs': data['utcs'][unique_idx],
                    'ts_refs': data['ts_refs'][unique_idx],
                    'ts_offsets': data['ts_offsets'][unique_idx],
                    'channels': data['channels'][unique_idx],
                    'long_spectra': data['long_spectra'][unique_idx],
                    'short_spectra': data['short_spectra'][unique_idx]
                }
                results.append({
                    'file_path': item['file_path'],
                    'data': data_dedup
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("data_deduplication", func)

    def utc_refiner(self):
        "重建时间信息"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            """Refine UTC timestamps using ElementWise."""
            results = []
            # TODO: 确认时间重建函数的表达式
            utc_refine_op = ElementWise(
                func=lambda utc, t_off, t_ref: utc + (t_off - t_ref) / self.detector.crystal_freq,
                input_fields=['utcs', 'ts_offsets', 'ts_refs'],
                output_field='utc_accurate',
            )
            for item in batch.data:
                data = item['data']
                utc_refine_op.apply(data)
                data_new = {
                    'utc_accurate': data['utc_accurate'],
                    'channels': data['channels'],
                    'long_spectra': data['long_spectra'],
                    'short_spectra': data['short_spectra']
                }
                results.append({
                    'file_path': item['file_path'],
                    'data': data_new,
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("utc_refiner", func)

    def spec_organizer(self):
        "把能谱数据组织为 short / long + 4 channel 的结构"
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                data = item['data']
                organized = {'long': {}, 'short': {}}
                # 按 channel 拆分
                for ch in range(4):
                    mask = data['channels'] == ch
                    data_num = np.sum(mask)
                    # 长时间细分辨率能谱
                    organized['long'][f'c{ch}'] = {
                        'counts': data['long_spectra'][mask],
                        'time': data['utc_accurate'][mask] - 1,
                        'endtime': data['utc_accurate'][mask],
                        # TODO: 还需要对能量边界作校正, 下同
                        'bounds': np.tile(self.detector.bin_edges_long[:-1], (data_num, 1))
                    }
                    # 短时间粗分辨率能谱
                    short_spectra = data['short_spectra'][mask]
                    short_counts = short_spectra.reshape(-1, self.detector.short_num)
                    stn = self.detector.short_time_num
                    utc = data['utc_accurate'][mask]
                    base_time = utc[:, None] - 1
                    short_time = (base_time + np.arange(stn) / stn).reshape(-1)
                    short_endtime = (base_time + (np.arange(stn) + 1) / stn).reshape(-1)
                    organized['short'][f'c{ch}'] = {
                        'counts': short_counts,
                        'time': np.array(short_time),
                        'endtime': np.array(short_endtime),
                        'bounds': np.tile(self.detector.bin_edges_short[:-1], (data_num, 1))
                    }
                results.append({
                    'file_path': item['file_path'],
                    'data': organized
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("spec_organizer", func)

    def spec_writer(self):
        "按照 Fermi 格式保存 long/short spectra 到 FITS"
        # TODO: 可以考虑分成两个节点
        # TODO: 还需要补全 header 信息
        def func(batch: gp.DataBatch) -> gp.DataBatch:
            results = []
            for item in batch.data:
                data = item['data']
                file_path = item['file_path']
                basename = os.path.basename(file_path)
                output_path = os.path.join(self.config.output_path, 'spectra')
                mode2filename = {
                    'long': '_cspec_',
                    'short': '_ctime_'
                }
                for mode in ('long', 'short'):
                    all_hdus = [fits.PrimaryHDU()]
                    for ch in range(4):
                        ch_data = data[mode][f'c{ch}']
                        col_counts = fits.Column(
                            name='COUNTS',
                            format=f'{ch_data["counts"].shape[1]}I',
                            array=ch_data['counts']
                        )
                        col_time = fits.Column(
                            name='TIME',
                            format='D',
                            array=ch_data['time']
                        )
                        col_endtime = fits.Column(
                            name='ENDTIME',
                            format='D',
                            array=ch_data['endtime']
                        )
                        col_bounds = fits.Column(
                            name='BOUNDS',
                            format=f'{ch_data["bounds"].shape[1]}E',
                            array=ch_data['bounds']
                        )
                        hdu = fits.BinTableHDU.from_columns(
                            [col_counts, col_time, col_endtime, col_bounds],
                            name=f'SPECTRUM{ch}'
                        )
                        all_hdus.append(hdu)
                    save_file_name = basename.replace('_unp_', mode2filename[mode])
                    # TODO: 暂时借用保存 EVT data 的接口
                    save_evt_data(all_hdus, output_path, save_file_name)
                record_processed_file(file_path, self.config.get_reconstructor_log())
                # TODO: 如果后续需要新的 stage, 可能需要修改传出的参数
                results.append({
                    'file_path': file_path,
                    'output_path': output_path
                })
            return gp.DataBatch(batch.id, results)
        return gp.ProcessNode("spec_writer", func)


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
