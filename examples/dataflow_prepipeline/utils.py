"工具函数"

import os
import glob

import numpy as np
from astropy.io import fits

from detector_10b import GRID10BDetectorNew
from detector_11b import GRID11BDetectorNew

# ============================================================================
# Configuration (unchanged from pipeline.py)
# ============================================================================

class PipelineConfig:
    """Configuration for the GRID pre-pipeline."""

    def __init__(
        self,
        input_pattern: str = "*.dat",
        output_path: str = "./output",
        detector_type: str = "11B",
        processed_log: str = None,
    ):
        self.input_pattern = input_pattern
        self.output_path = output_path
        self.detector_type = detector_type
        self.processed_log = processed_log or os.path.join(
            output_path, 'log', 'processed_raw_data.log'
        )

    def get_unpacker_log(self) -> str:
        "获取 unpacker 的日志"
        return os.path.join(self.output_path, 'log', 'processed_packets.log')

    def get_reconstructor_log(self) -> str:
        "获取 reconstructor 的日志"
        return os.path.join(self.output_path, 'log', 'processed_unpacked_data.log')

    def get_formatter_log(self) -> str:
        "获取 formatter 的日志"
        return os.path.join(self.output_path, 'log', 'processed_events.log')


# ============================================================================
# Utility Functions (re-used from pipeline.py)
# ============================================================================

def find_unprocessed_files(path_pattern: str, processed_log: str) -> list[str]:
    """Find files matching pattern that haven't been processed yet."""
    processed_files = []
    if os.path.exists(processed_log):
        with open(processed_log, 'r', encoding="utf-8") as f:
            processed_files = [line.strip() for line in f.readlines()]
    files = glob.glob(path_pattern)
    return sorted([f for f in files if f not in processed_files])


def record_processed_file(file_path: str, processed_log: str):
    """Record a file as processed in the log."""
    os.makedirs(os.path.dirname(processed_log), exist_ok=True)
    with open(processed_log, 'a', encoding="utf-8") as f:
        f.write(file_path + '\n')


# ============================================================================
# FITS I/O helpers (same output format as pipeline.py)
# ============================================================================

def save_packets_to_fits(packets_all_info, output_path, filename):
    """Save extracted packets to a FITS file."""
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]

    for packet_type in packets_all_info:
        packet_utc = packets_all_info[packet_type][0]
        packet_timestamp = packets_all_info[packet_type][1]
        packets = packets_all_info[packet_type][2]
        packet_length = packets_all_info[packet_type][3]

        if not packets:
            packet_utc_arr = np.array([], dtype=np.int32)
            packet_timestamp_arr = np.array([], dtype=np.int64)
            packets_arr = np.array([], dtype=np.uint8).reshape(0, packet_length)
        else:
            packet_utc_arr = np.array(packet_utc, dtype=np.int32)
            packet_timestamp_arr = np.array(packet_timestamp, dtype=np.int64)
            packets_arr = np.frombuffer(
                b''.join(packets), dtype=np.uint8
            ).reshape(-1, packet_length)

        col_utc = fits.Column(name='UTC', format='J', unit='s', array=packet_utc_arr)
        col_ts = fits.Column(name='TIMESTAMP', format='K', array=packet_timestamp_arr)
        col_pkt = fits.Column(
            name='PACKET', format=f'{packet_length}B', array=packets_arr
        )
        hdu = fits.BinTableHDU.from_columns(
            [col_utc, col_ts, col_pkt], name=packet_type
        )
        all_hdus.append(hdu)

    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved: {save_path}")


def load_packets_from_fits(file_path: str) -> dict:
    """Load extracted packets from a FITS file."""
    packets_all_info = {}
    with fits.open(file_path) as hdul:
        for hdu in hdul:
            if hdu.name == 'PRIMARY':
                continue
            packet_type = hdu.name
            data = hdu.data
            if len(data) == 0:
                packets_all_info[packet_type] = [[], [], [], 0]
                continue
            utcs = data['UTC'].tolist()
            timestamps = (
                data['TIMESTAMP'].tolist()
                if 'TIMESTAMP' in data.columns.names else []
            )
            packets = [pkt.tobytes() for pkt in data['PACKET']]
            packet_length = len(packets[0]) if packets else 0
            packets_all_info[packet_type] = [utcs, timestamps, packets, packet_length]
    return packets_all_info


def create_spectrum_column(
    field_name: str,
    data_type: str,
    all_info: dict[str, dict[str, list]]
) -> fits.Column:
    """
    Create a FITS column for spectrum data (LONG_SPECTRA or SHORT_SPECTRA).
    
    Args:
        field_name: 'LONG_SPECTRA' or 'SHORT_SPECTRA'
        data_type: The packet type key in all_info
        all_info: Full unpacked data structure
        
    Returns:
        fits.Column object for the spectrum data
    """
    base_format = all_info[data_type][field_name][0]
    unit = all_info[data_type][field_name][1]
    data = all_info[data_type][field_name][2]

    data = np.array(data)

    if len(data) == 0:
        # Empty data: create empty column with correct shape
        if field_name == 'LONG_SPECTRA':
            n_channels = 82
            col = fits.Column(
                name=field_name,
                format=f'{n_channels}{base_format}',
                unit=unit,
                array=np.zeros((0, n_channels), dtype=np.int32)
            )
        elif field_name == 'SHORT_SPECTRA':
            total_elements = 160  # 20x8
            col = fits.Column(
                name=field_name,
                format=f'{total_elements}{base_format}',
                unit=unit,
                array=np.zeros((0, total_elements), dtype=np.int32)
            )
        else:
            raise ValueError(f"Unknown field name: {field_name}")
        return col

    if field_name == 'LONG_SPECTRA':
        n_rows, n_channels = data.shape
        col = fits.Column(
            name=field_name,
            format=f'{n_channels}{base_format}',
            unit=unit,
            array=data,
            dim=f'({n_channels})'
        )
    elif field_name == 'SHORT_SPECTRA':
        n_rows, dim1, dim2 = data.shape
        total_elements = dim1 * dim2
        data_reshaped = data.reshape(n_rows, total_elements)
        col = fits.Column(
            name=field_name,
            format=f'{total_elements}{base_format}',
            unit=unit,
            array=data_reshaped,
            dim=f'({dim2}, {dim1})'  # FITS dimension order is reversed
        )
    else:
        raise ValueError(f"Unknown field name: {field_name}")
    return col


def save_unpacked_data(
    unpacked_data_all_info: dict[str, dict[str, list]],
    output_path: str,
    filename: str
):
    """
    Save unpacked data to a FITS file.
    
    Args:
        unpacked_data_all_info: Dict with packet types as keys and
                               field dicts as values. Each field is
                               {field_name: [format, unit, data_list]}
        output_path: Directory to save the FITS file
        filename: Output filename
    """
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]

    for data_type in unpacked_data_all_info.keys():
        all_columns = []
        for key in unpacked_data_all_info[data_type].keys():
            if key in ['LONG_SPECTRA', 'SHORT_SPECTRA']:
                # Special handling for spectrum arrays
                column = create_spectrum_column(
                    field_name=key,
                    data_type=data_type,
                    all_info=unpacked_data_all_info
                )
            else:
                # Regular scalar fields
                array_data = unpacked_data_all_info[data_type][key][2]
                array_data = np.array(array_data)
                # FITS format codes: J=signed 32-bit, K=signed 64-bit, I=signed 16/32-bit,
                # E=float32, D=float64. Map to NumPy dtypes for array creation.
                dtype_map = {
                    'J': np.int32, 'K': np.int64, 'I': np.int32,
                    'E': np.float32, 'D': np.float64
                }
                col_format = unpacked_data_all_info[data_type][key][0]
                dtype_t = dtype_map.get(col_format, np.float64)

                if len(array_data) == 0:
                    array_data = np.zeros((0,), dtype=dtype_t)

                column = fits.Column(
                    name=key,
                    format=col_format,
                    unit=unpacked_data_all_info[data_type][key][1],
                    array=array_data
                )
            all_columns.append(column)

        if len(all_columns) == 0:
            continue

        hdu_unpacked_data = fits.BinTableHDU.from_columns(
            all_columns, name=data_type
        )
        all_hdus.append(hdu_unpacked_data)

    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved unpacked data: {save_path}")


def save_reconstructed_events(
    events: list[dict[str, list]],
    output_path: str,
    filename: str
):
    """
    Save reconstructed events to a FITS file.
    
    Events are organized per channel (0-3), each channel stored as a
    separate FITS binary table extension (EVENTS0, EVENTS1, EVENTS2, EVENTS3).
    
    This matches the output format of the original event_reconstructor.py.
    
    Args:
        events: List of 4 dicts (one per channel), each containing:
                'UTC' (list of float), 'ENERGY' (list of float),
                'ADC_VALUE' (list of int), 'ADC_CALIBRATED' (list of float)
        output_path: Directory to save the FITS file
        filename: Output filename
    """
    hdu_primary = fits.PrimaryHDU()
    all_hdus = [hdu_primary]

    for channel in range(4):
        column_utc = fits.Column(
            name='UTC', format='D', unit='s',
            array=events[channel]['UTC']
        )
        column_energy = fits.Column(
            name='ENERGY', format='D', unit='keV',
            array=events[channel]['ENERGY']
        )
        column_adc_value = fits.Column(
            name='ADC_VALUE', format='I',
            array=events[channel]['ADC_VALUE']
        )
        column_adc_calibrated = fits.Column(
            name='ADC_CALIBRATED', format='D',
            array=events[channel]['ADC_CALIBRATED']
        )
        hdu_events = fits.BinTableHDU.from_columns(
            [column_utc, column_energy, column_adc_value, column_adc_calibrated],
            name='EVENTS' + str(channel)
        )
        all_hdus.append(hdu_events)

    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved reconstructed events: {save_path}")


def save_evt_data(all_hdus, output_path, filename):
    """Save EVT formatted data to a FITS file."""
    save_path = os.path.join(output_path, filename)
    os.makedirs(output_path, exist_ok=True)
    fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
    print(f"  Saved EVT file: {save_path}")


def load_energy_edges() -> np.ndarray:
    """Load energy bin edges."""
    edges_path = os.path.join(
        os.path.dirname(__file__), '..', '..', 'grid_pre_pipline',
        'src', 'G02_output_bound_v03.npy'
    )
    return np.load(edges_path)


def create_detector(detector_type: str):
    """Factory function to create detector instances."""
    if detector_type == '10B':
        return GRID10BDetectorNew()
    if detector_type == '11B':
        return GRID11BDetectorNew()
    raise ValueError(f"Unknown detector type: {detector_type}")
