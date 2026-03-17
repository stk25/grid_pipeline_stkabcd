"GRID-10B 探测器"

from pattern_api import PacketDecoder

from detectors_b import GRIDBDetectorNew

class GRID10BDetectorNew(GRIDBDetectorNew):
    "GRID-10B 探测器"
    def __init__(self):
        super().__init__(
            detector_name = 'GRID-10B',
            short_name = '10B',
            source_pattern = 'unknown',  # TODO: 确定 source_pattern
            gagg_channels = [0, 1, 2],  # TODO: 确定 gagg_channels 是否与 11B 相同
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
            # TODO: 确认 hk_decoder 所需的条目
            {'name': 'ORBIT_X',    'offset':115,  'dtype': 'float_be'},
            {'name': 'ORBIT_Y',    'offset':119,  'dtype': 'float_be'},
            {'name': 'ORBIT_Z',    'offset':123,  'dtype': 'float_be'},
            {'name': 'ORBIT_VX',   'offset':127,  'dtype': 'float_be'},
            {'name': 'ORBIT_VY',   'offset':131,  'dtype': 'float_be'},
            {'name': 'ORBIT_VZ',   'offset':135,  'dtype': 'float_be'},
            {'name': 'ATT_Q1',     'offset':147,  'dtype': 'float_be'},
            {'name': 'ATT_Q2',     'offset':151,  'dtype': 'float_be'},
            {'name': 'ATT_Q3',     'offset':155,  'dtype': 'float_be'},
            {'name': 'ATT_Q4',     'offset':159,  'dtype': 'float_be'},
            {'name': 'ATT_RATE_X', 'offset':163,  'dtype': 'float_be'},
            {'name': 'ATT_RATE_Y', 'offset':167,  'dtype': 'float_be'},
            {'name': 'ATT_RATE_Z', 'offset':171,  'dtype': 'float_be'},
            {'name': 'LONGITUDE',  'offset': 176, 'dtype': 'float_be'},
            {'name': 'LATITUDE',   'offset': 180, 'dtype': 'float_be'},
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
            # TODO: 确认 hk_decoder 所需的条目
            'ORBIT_X':    ['E', 'm',      decoded['ORBIT_X']],
            'ORBIT_Y':    ['E', 'm',      decoded['ORBIT_Y']],
            'ORBIT_Z':    ['E', 'm',      decoded['ORBIT_Z']],
            'ORBIT_VX':   ['E', 'm/s',    decoded['ORBIT_VX']],
            'ORBIT_VY':   ['E', 'm/s',    decoded['ORBIT_VY']],
            'ORBIT_VZ':   ['E', 'm/s',    decoded['ORBIT_VZ']],
            'ATT_Q1':     ['E', '',       decoded['ATT_Q1']],
            'ATT_Q2':     ['E', '',       decoded['ATT_Q2']],
            'ATT_Q3':     ['E', '',       decoded['ATT_Q3']],
            'ATT_Q4':     ['E', '',       decoded['ATT_Q4']],
            'ATT_RATE_X': ['E', 'rad/s',  decoded['ATT_RATE_X']],
            'ATT_RATE_Y': ['E', 'rad/s',  decoded['ATT_RATE_Y']],
            'ATT_RATE_Z': ['E', 'rad/s',  decoded['ATT_RATE_Z']],
            'LONGITUDE':  ['E', 'degree', decoded['LONGITUDE']],
            'LATITUDE':   ['E', 'degree', decoded['LATITUDE']],
        }
