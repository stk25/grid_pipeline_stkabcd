"GRID-11B 探测器"

from pattern_api import PacketDecoder

from detectors_b import GRIDBDetectorNew

class GRID11BDetectorNew(GRIDBDetectorNew):
    "GRID-11B 探测器"
    def __init__(self):
        super().__init__(
            detector_name = 'GRID-11B',
            short_name = '11B',
            source_pattern = 'JL1PT02A03_*',
            gagg_channels = [0, 1, 2],
            output_path = './output'
        )

        self.hk_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',        'offset': 4,   'dtype': 'uint32_be'},
            {'name': 'SIPM_TEMP0', 'offset': 86,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP1', 'offset': 92,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP2', 'offset': 98,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP3', 'offset': 104, 'dtype': 'int16_be'},
            {'name': 'VMON0',      'offset': 82,  'dtype': 'uint16_be'},
            {'name': 'VMON1',      'offset': 88,  'dtype': 'uint16_be'},
            {'name': 'VMON2',      'offset': 94,  'dtype': 'uint16_be'},
            {'name': 'VMON3',      'offset': 100, 'dtype': 'uint16_be'},
            {'name': 'IMON0',      'offset': 84,  'dtype': 'uint16_be'},
            {'name': 'IMON1',      'offset': 90,  'dtype': 'uint16_be'},
            {'name': 'IMON2',      'offset': 96,  'dtype': 'uint16_be'},
            {'name': 'IMON3',      'offset': 102, 'dtype': 'uint16_be'},
            {'name': 'SCTR_1_Q1', 'offset': 142, 'dtype': 'uint32_be'},
            {'name': 'SCTR_1_Q2', 'offset': 146, 'dtype': 'uint32_be'},
            {'name': 'SCTR_1_Q3', 'offset': 150, 'dtype': 'uint32_be'},
            {'name': 'SCTR_1_Q4', 'offset': 154, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q1', 'offset': 165, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q2', 'offset': 169, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q3', 'offset': 173, 'dtype': 'uint32_be'},
            {'name': 'SCTR_2_Q4', 'offset': 177, 'dtype': 'uint32_be'},
            {'name': 'LONGITUDE',  'offset': 181, 'dtype': 'uint16_be'},
            {'name': 'LATITUDE',   'offset': 183, 'dtype': 'uint16_be'},
        ])

    def _unpack_hk(self, raw_packets) -> dict:
        decoded = self.hk_decoder.decode(raw_packets)
        return {
            'UTC':        ['J', 's',      decoded['UTC']],
            'SIPM_TEMP0': ['I', '0.01K',  decoded['SIPM_TEMP0']],
            'SIPM_TEMP1': ['I', '0.01K',  decoded['SIPM_TEMP1']],
            'SIPM_TEMP2': ['I', '0.01K',  decoded['SIPM_TEMP2']],
            'SIPM_TEMP3': ['I', '0.01K',  decoded['SIPM_TEMP3']],
            'VMON0':      ['I', 'mV',     decoded['VMON0']],
            'VMON1':      ['I', 'mV',     decoded['VMON1']],
            'VMON2':      ['I', 'mV',     decoded['VMON2']],
            'VMON3':      ['I', 'mV',     decoded['VMON3']],
            'IMON0':      ['I', 'uA',     decoded['IMON0']],
            'IMON1':      ['I', 'uA',     decoded['IMON1']],
            'IMON2':      ['I', 'uA',     decoded['IMON2']],
            'IMON3':      ['I', 'uA',     decoded['IMON3']],
            'SCTR_1_Q1':  ['J', '',       decoded['SCTR_1_Q1']],
            'SCTR_1_Q2':  ['J', '',       decoded['SCTR_1_Q2']],
            'SCTR_1_Q3':  ['J', '',       decoded['SCTR_1_Q3']],
            'SCTR_1_Q4':  ['J', '',       decoded['SCTR_1_Q4']],
            'SCTR_2_Q1':  ['J', '',       decoded['SCTR_2_Q1']],
            'SCTR_2_Q2':  ['J', '',       decoded['SCTR_2_Q2']],
            'SCTR_2_Q3':  ['J', '',       decoded['SCTR_2_Q3']],
            'SCTR_2_Q4':  ['J', '',       decoded['SCTR_2_Q4']],
            'LONGITUDE':  ['I', 'degree', decoded['LONGITUDE']],
            'LATITUDE':   ['I', 'degree', decoded['LATITUDE']],
        }
