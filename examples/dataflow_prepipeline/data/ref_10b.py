"一份供参考的 GRID-10B 处理脚本"

import os
import re
import struct
import datetime
import numpy as np

# 输出目录
OUTPUT_DIR = './output/'
if not os.path.exists(OUTPUT_DIR):
    os.makedirs(OUTPUT_DIR)

DATA_ROTATE = 0

output_log_file = os.path.join(OUTPUT_DIR, 'log.txt')
output_lc_csv_dir = os.path.join(OUTPUT_DIR, 'output_lc_csv')
if not os.path.exists(output_log_file):
    with open(output_log_file, 'w', encoding="utf-8") as olf:
        olf.write('')
if not os.path.exists(output_lc_csv_dir):
    os.makedirs(output_lc_csv_dir)

# bin edges for long and short spectrums
bin_edges_long = [46,102,149,153,158,
                  163,172,177,185,191,
                  203,211,219,231,235,
                  241,250,265,277,284,
                  301,308,310,321,330,
                  332,337,342,347,352,
                  358,361,362,366,370,
                  373,378,380,385,388,
                  394,397,402,407,411,
                  424,428,433,442,455,
                  468,479,490,515,543,
                  558,606,651,739,851,
                  903,1031,1222,1323,1485,
                  1602,1793,1863,1959,2236,
                  2596,2822,2970,3086,3238,
                  3501,3818,4253,5144,11062,
                  13000,15000,np.inf]

bin_edges_short = [32,149,271,367,465,1528,2886,5259,np.inf]

# calculate bin widths and middle points
bin_width_long = []
for ib in range(len(bin_edges_long)-1):
    bin_width_long.append(bin_edges_long[ib+1] - bin_edges_long[ib])
bin_width_long = np.array(bin_width_long)
bin_width_short = []
for ib in range(len(bin_edges_short)-1):
    bin_width_short.append(bin_edges_short[ib+1] - bin_edges_short[ib])
bin_width_short = np.array(bin_width_short)

# the following function has bugs, it cannot find all the packs in the file, for unknown reasons
def scan_sci_from_file(filename):
    "扫取 sci 数据"
    pattern1 = re.compile(b'\\x3f\\x3f\\x44\\xcc')
    pattern2 = re.compile(b'\\x33\\xff\\xcc\\x44')
    with open(filename, 'rb') as f:
        data = f.read()
        sci_packs = []
        start_indices = [m.start() for m in pattern1.finditer(data)]
        for si in start_indices:
            if si >= len(data) - 528:
                continue
            if pattern2.match(data[si+524 : si+528]):
                sci_packs.append(data[si : si+528])
        print(f'Found {len(sci_packs)} packs')
    return sci_packs

def scan_hk_from_file(filename):
    "扫取 hk 数据"
    pattern = re.compile(b'\\x1a\\x2b\\x3c\\x4d')
    with open(filename, 'rb') as f:
        print(f'Reading file {filename}')
        data = f.read()
        hk_indices = [m.start() for m in pattern.finditer(data)]
        hk_packs = []
        for hi in range(len(hk_indices)):
            if hi >= len(data) - 187:
                continue
            hk_packs.append(data[hi:hi+187])
        print(f'Found {len(hk_packs)} HKs')
    return hk_packs

def parse_sci(pack):
    "解析 sci"
    # UTC: 4 - 7
    utc = struct.unpack('>I', pack[4:8])[0]
    # channel: 20 - 21
    channel = struct.unpack('>H', pack[20:22])[0]
    # event number: 22 - 25
    event_num = struct.unpack('>I', pack[22:26])[0]
    spectrum_long = []
    spectrum_shorts = []
    # Spectrum: 38 - 201, 2 bytes per channel
    for i in range(82):
        spectrum_long.append(struct.unpack('>H', pack[38+2*i:38+2*i+2])[0])
    # Spectrum: 202 - 521, 20 spectrums, 2 bytes per channel
    for i in range(20):
        spectrum_short = []
        for j in range(8):
            spectrum_short.append(struct.unpack('>H', pack[202+16*i+2*j:202+16*i+2*j+2])[0])
        spectrum_shorts.append(spectrum_short)
    return utc, channel, event_num, spectrum_long, spectrum_shorts

def parse_hk(pack):
    "解析 hk"
    # UTC: 4 - 7
    utc = struct.unpack('>I', pack[4:8])[0]
    # 4 channels, Voltage 2, Current 2, Temperature 2
    voltages = []
    currents = []
    temperatures = []
    for ch in range(4):
        voltage = struct.unpack('>H', pack[82+6*ch:84+6*ch])[0]
        current = struct.unpack('>H', pack[84+6*ch:86+6*ch])[0]
        temperature = struct.unpack('>H', pack[86+6*ch:88+6*ch])[0] / 100 - 273.15
        voltages.append(voltage)
        currents.append(current)
        temperatures.append(temperature)
    return utc, voltages, currents, temperatures


def main():
    "主进程"
    # 文件读取
    sci_file_list = []
    hk_file_list = []
    for root, _, files in os.walk('./'):
        for file in files:
            if file.endswith('.dat') and '_EVT_' in file and '_081_' in file:
                sci_file_list.append(os.path.join(root, file))
            if file.endswith('.dat') and '_EVT_' in file and '_083_' in file:
                hk_file_list.append(os.path.join(root, file))

    # 记录已处理过的文件
    with open(output_log_file, 'r', encoding="utf-8") as f:
        processed_files = f.readlines()
        processed_files = [file.strip() for file in processed_files]

    # 处理 hk 文件
    for file in hk_file_list:
        if file in processed_files:
            continue
        print(f'Processing file {file}')
        packs = scan_hk_from_file(file)
        if len(packs) == 0:
            print(f'No HKs found in file {file}')
            continue
        utc_list = []
        voltages_list = [[], [], [], []]
        currents_list = [[], [], [], []]
        temperatures_list = [[], [], [], []]

        for pack in packs:
            utc, voltages, currents, temperatures = parse_hk(pack)
            utc_list.append(utc)
            for channel in range(4):
                voltages_list[channel].append(voltages[channel])
                currents_list[channel].append(currents[channel])
                temperatures_list[channel].append(temperatures[channel])

        with open(output_log_file, 'a', encoding="utf-8") as f:
            f.write(file + '\n')

    # 处理 sci 文件
    for file in sci_file_list:
        if file in processed_files:
            continue
        print(f'Processing file {file}')
        packs = scan_sci_from_file(file)
        if len(packs) == 0:
            print(f'No packs found in file {file}')
            continue
        cps = [{}, {}, {}, {}]
        total_spectrum_long = np.zeros((4, 82), dtype=float)
        total_spectrum_short = np.zeros((4, 8), dtype=float)
        duplicate_checker_set = set()

        for pack in packs:
            utc, channel, event_num, spectrum_long, spectrum_shorts = parse_sci(pack)
            if (utc, channel, event_num) in duplicate_checker_set:
                continue
            else:
                duplicate_checker_set.add((utc, channel, event_num))

            spec_count_sum = 0
            for i in range(82):
                spec_count_sum += spectrum_long[i]

            if utc in cps[channel]:
                cps[channel][utc] += spec_count_sum
            else:
                cps[channel][utc] = spec_count_sum
            for spec_ch in range(82):
                total_spectrum_long[channel][spec_ch] += spectrum_long[spec_ch]
            for spec_num in range(20):
                for spec_ch in range(8):
                    total_spectrum_short[channel][spec_ch] += spectrum_shorts[spec_num][spec_ch]

        for channel in range(4):
            for spec_ch in range(82):
                total_spectrum_long[channel][spec_ch] /= bin_width_long[spec_ch]
            for spec_ch in range(8):
                total_spectrum_short[channel][spec_ch] /= bin_width_short[spec_ch]

        utc_min = min([min(cps[channel].keys()) for channel in range(4) if len(cps[channel]) > 0])
        utc_max = max([max(cps[channel].keys()) for channel in range(4) if len(cps[channel]) > 0])
        date_min = datetime.datetime.fromtimestamp(utc_min, tz=datetime.timezone.utc)
        date_max = datetime.datetime.fromtimestamp(utc_max, tz=datetime.timezone.utc)

        utc_in_filename = date_min.strftime('%Y%m%d%H%M') + '_' + date_max.strftime('%Y%m%d%H%M')
        csv_filename = os.path.join(output_lc_csv_dir,
                                    utc_in_filename + '_' + file.split('/')[-1] + '.csv')
        with open(csv_filename, 'w', encoding="utf-8") as f:
            f.write('UTC,Channel,Counts\n')
            all_utc = set()
            for channel in range(4):
                all_utc.update(cps[channel].keys())
            all_utc = sorted(list(all_utc))
            for utc in all_utc:
                for channel in range(4):
                    if utc in cps[channel]:
                        f.write(f'{utc, channel, cps[channel][utc]}\n')
                    else:
                        f.write(f'{utc, channel, 0}\n')

        with open(output_log_file, 'a', encoding="utf-8") as f:
            f.write(file + '\n')

if __name__ == "__main__":
    local_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print('----------------\nScript started. Time:', local_time)
    main()
    local_time = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print('All done. Time:', local_time)
