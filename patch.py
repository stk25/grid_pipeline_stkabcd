import sys
with open(sys.argv[1], "r", encoding="utf-8") as f:
    lines = f.readlines()

new_content = """        self.spec_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be'},
            {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be'},
            {'name': 'TIMESTAMP_OFFSET', 'offset': 30, 'dtype': 'uint64_be'},
            {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be'},
            {'name': 'LONG_SPECTRA',     'offset': 38, 'dtype': 'uint16_be',
             'repeat': 82},
            {'name': 'SHORT_SPECTRA',    'offset': 202, 'dtype': 'uint16_be',
             'repeat': 160, 'reshape': (20, 8)},
        ])

        self.hk_decoder = PacketDecoder(field_spec=[
            {'name': 'UTC',        'offset': 4,   'dtype': 'uint32_be'},
            {'name': 'SIPM_TEMP0', 'offset': 84,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP1', 'offset': 90,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP2', 'offset': 96,  'dtype': 'int16_be'},
            {'name': 'SIPM_TEMP3', 'offset': 102, 'dtype': 'int16_be'},
            {'name': 'VMON0',      'offset': 80,  'dtype': 'uint16_be'},
            {'name': 'VMON1',      'offset': 86,  'dtype': 'uint16_be'},
            {'name': 'VMON2',      'offset': 92,  'dtype': 'uint16_be'},
            {'name': 'VMON3',      'offset': 98,  'dtype': 'uint16_be'},
            {'name': 'IMON0',      'offset': 82,  'dtype': 'uint16_be'},
            {'name': 'IMON1',      'offset': 88,  'dtype': 'uint16_be'},
            {'name': 'IMON2',      'offset': 94,  'dtype': 'uint16_be'},
            {'name': 'IMON3',      'offset': 100, 'dtype': 'uint16_be'},
            {'name': 'GPS_ORBIT_X', 'offset': 120, 'dtype': 'float32_be'},
            {'name': 'GPS_ORBIT_Y', 'offset': 124, 'dtype': 'float32_be'},
            {'name': 'GPS_ORBIT_Z', 'offset': 128, 'dtype': 'float32_be'},
            {'name': 'ATTITUDE_ROLL',  'offset': 152, 'dtype': 'float32_be'},
            {'name': 'ATTITUDE_PITCH', 'offset': 156, 'dtype': 'float32_be'},
            {'name': 'ATTITUDE_YAW',   'offset': 160, 'dtype': 'float32_be'},
        ])
"""

# Replace lines 608 to 644 (0-indexed indices)
lines[608:645] = [new_content]

with open(sys.argv[1], "w", encoding="utf-8") as f:
    f.writelines(lines)

