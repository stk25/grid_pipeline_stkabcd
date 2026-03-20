#!/usr/bin/env python3
import re

with open('grid-09onorbit_test2.dat', 'rb') as f:
    data = f.read(10000)

# 查找SCI数据包
pattern_sci = re.compile(rb'\xAA\xBB\xCC.{504}\xDD\xEE\xFF', re.S)
matches_sci = list(pattern_sci.finditer(data))
print(f'SCI数据包数量: {len(matches_sci)}')
if matches_sci:
    for i, match in enumerate(matches_sci[:3]):
        start = match.start()
        end = match.end()
        print(f'  包{i+1}: 位置 {start}-{end}, 长度 {end-start}')
        print(f'  帧头: {data[start:start+3].hex()}')
        print(f'  帧尾: {data[end-3:end].hex()}')

# 查找TEL数据包
pattern_tel = re.compile(rb'\x12\x34\x56.{490}\x78\x9A\xBC', re.S)
matches_tel = list(pattern_tel.finditer(data))
print(f'\nTEL数据包数量: {len(matches_tel)}')
if matches_tel:
    for i, match in enumerate(matches_tel[:3]):
        start = match.start()
        end = match.end()
        print(f'  包{i+1}: 位置 {start}-{end}, 长度 {end-start}')
        print(f'  帧头: {data[start:start+3].hex()}')
        print(f'  帧尾: {data[end-3:end].hex()}')

# 查找50ms高通量数据包
pattern_50ms = re.compile(rb'\x1A\x2B\x3C.{502}\x4D\x5E\x6F', re.S)
matches_50ms = list(pattern_50ms.finditer(data))
print(f'\n50ms数据包数量: {len(matches_50ms)}')

# 查找1s高通量数据包
pattern_1s = re.compile(rb'\xA1\xB2\xC3.{502}\xD4\xE5\xF6', re.S)
matches_1s = list(pattern_1s.finditer(data))
print(f'1s数据包数量: {len(matches_1s)}')
