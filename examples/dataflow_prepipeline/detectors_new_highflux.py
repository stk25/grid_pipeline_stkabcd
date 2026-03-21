"""
GRID-09 High-Flux Data Processing Module
========================================

This module implements high-flux (spectrum mode) data processing for GRID-09,
including parsing, energy calibration, and FITS format output.
"""

import os
import numpy as np
from astropy.io import fits
from astropy.time import Time
from pattern_api import (
    BulkIO,
    PacketDecoder,
)


class GRID09HighFluxProcessor:
    """GRID-09 high-flux data processor with energy calibration."""

    def __init__(self, output_path='./output'):
        """Initialize the high-flux processor.

        Args:
            output_path: Directory for output FITS files
        """
        self.output_path = output_path
        self.crystal_freq = 2.0e7  # 20 MHz

        # Load energy bin boundaries from CSV files
        self.energy_bins_50ms = self._load_energy_bins(
            '/home/stk25/GridPipeline/grid-pipeline/examples/dataflow_prepipeline/09/09/8bins50ms_09.csv'
        )
        self.energy_bins_1s = self._load_energy_bins(
            '/home/stk25/GridPipeline/grid-pipeline/examples/dataflow_prepipeline/09/09/80bins1s_09.csv'
        )

    def _load_energy_bins(self, csv_path):
        """Load energy bin boundaries from CSV file.

        Args:
            csv_path: Path to CSV file containing energy bin boundaries

        Returns:
            Dictionary with 'lower' and 'upper' arrays for energy boundaries (keV)
        """
        try:
            data = np.genfromtxt(csv_path, delimiter=',', names=True)
            return {
                'lower': data['energy_min'],
                'upper': data['energy_max']
            }
        except Exception as e:
            print(f"Warning: Could not load energy bins from {csv_path}: {e}")
            # Return default linear bins
            if '50ms' in csv_path:
                n_bins = 8
            else:
                n_bins = 80
            return {
                'lower': np.linspace(0, 1000, n_bins),
                'upper': np.linspace(0, 1000, n_bins)[1:]
            }

    def process_highflux_50ms(self, raw_packets, hk_data=None):
        """Process 50ms high-flux packets.

        Each packet contains:
        - Header: channel (1B), usc (8B), utc (4B), pps (8B)
        - Data: 60 time bins, each with 8 energy bins (1B each)
        - Footer: validbin (1B), CRC16 (2B)

        Args:
            raw_packets: List of raw packet bytes
            hk_data: Housekeeping data for temperature/bias calibration

        Returns:
            Dictionary with processed data ready for FITS output
        """
        if not raw_packets:
            return {
                'time': [],
                'energy_bins': [],
                'counts': [],
                'channel': [],
            }

        n_pkts = len(raw_packets)
        max_time_bins = 60
        max_energy_bins = 8

        # Use decoder to extract all fields
        decoder = PacketDecoder(field_spec=[
            {'name': 'CHANNEL', 'offset': 3, 'dtype': 'uint8'},
            {'name': 'USC', 'offset': 4, 'dtype': 'uint64_be'},
            {'name': 'UTC', 'offset': 12, 'dtype': 'uint32_be'},
            {'name': 'PPS', 'offset': 16, 'dtype': 'uint64_be'},
            {'name': 'VALIDBIN', 'offset': 504, 'dtype': 'uint8'},
            {'name': 'SPEC', 'offset': 24, 'dtype': 'uint8', 
             'repeat': 480, 'reshape': (60, 8)},
        ])

        decoded = decoder.decode(raw_packets)
        spec_data = decoded['SPEC']  # shape: (n_pkts, 60, 8)

        # Build output arrays
        time_list = []
        energy_bins_list = []
        counts_list = []
        channel_list = []

        # Get energy bin boundaries
        energy_lower = self.energy_bins_50ms['lower']
        energy_upper = self.energy_bins_50ms['upper']

        for i in range(n_pkts):
            channel = decoded['CHANNEL'][i]
            usc_base = decoded['USC'][i]
            utc = decoded['UTC'][i]
            pps = decoded['PPS'][i]
            validbin = decoded['VALIDBIN'][i]
            packet_spec = spec_data[i]

            # Process each valid time bin
            for j in range(validbin):
                # Calculate USC for this time bin
                usc = usc_base + int(j * 0.05 * self.crystal_freq)

                # Calculate absolute time
                time_abs = utc + usc / self.crystal_freq

                # Extract spectrum for this time bin
                counts = packet_spec[j, :]

                # Store data
                time_list.append(time_abs)
                energy_bins_list.append({
                    'lower': energy_lower.copy(),
                    'upper': energy_upper.copy(),
                })
                counts_list.append(counts.copy())
                channel_list.append(channel)

        return {
            'time': np.array(time_list),
            'energy_bins': energy_bins_list,
            'counts': np.array(counts_list),
            'channel': np.array(channel_list),
        }

    def process_highflux_1s(self, raw_packets, hk_data=None):
        """Process 1s high-flux packets.

        Each packet contains:
        - 5 time bins, each with:
          - Header: usc (8B), utc (4B), pps (8B)
          - Data: 80 energy bins (1B each)
        - Footer: validbin (1B), CRC16 (2B)

        Args:
            raw_packets: List of raw packet bytes
            hk_data: Housekeeping data for temperature/bias calibration

        Returns:
            Dictionary with processed data ready for FITS output
        """
        if not raw_packets:
            return {
                'time': [],
                'energy_bins': [],
                'counts': [],
                'channel': [],
            }

        n_pkts = len(raw_packets)
        max_time_bins = 5
        max_energy_bins = 80

        # Use decoder to extract all fields
        decoder = PacketDecoder(field_spec=[
            {'name': 'CHANNEL', 'offset': 3, 'dtype': 'uint8'},
            {'name': 'VALIDBIN', 'offset': 504, 'dtype': 'uint8'},
            {'name': 'TIME_BINS', 'offset': 24, 'dtype': 'uint8', 
             'repeat': 500, 'reshape': (5, 100)},
        ])

        decoded = decoder.decode(raw_packets)
        time_bins_data = decoded['TIME_BINS']  # shape: (n_pkts, 5, 100)

        # Build output arrays
        time_list = []
        energy_bins_list = []
        counts_list = []
        channel_list = []

        # Get energy bin boundaries
        energy_lower = self.energy_bins_1s['lower']
        energy_upper = self.energy_bins_1s['upper']

        for i in range(n_pkts):
            channel = decoded['CHANNEL'][i]
            validbin = decoded['VALIDBIN'][i]
            packet_time_bins = time_bins_data[i]

            # Process each valid time bin
            for j in range(validbin):
                # Extract time info from bin header
                bin_bytes = packet_time_bins[j]
                usc = int.from_bytes(bin_bytes[0:8], byteorder='big')
                utc = int.from_bytes(bin_bytes[8:12], byteorder='big')
                pps = int.from_bytes(bin_bytes[12:20], byteorder='big')

                # Calculate absolute time
                time_abs = utc + usc / self.crystal_freq

                # Extract spectrum (80 energy bins)
                counts = np.frombuffer(bin_bytes[20:100].tobytes(), dtype=np.uint8)

                # Store data
                time_list.append(time_abs)
                energy_bins_list.append({
                    'lower': energy_lower.copy(),
                    'upper': energy_upper.copy(),
                })
                counts_list.append(counts.copy())
                channel_list.append(channel)

        return {
            'time': np.array(time_list),
            'energy_bins': energy_bins_list,
            'counts': np.array(counts_list),
            'channel': np.array(channel_list),
        }

    def save_to_fits_ctime(self, data, filename):
        """Save 50ms high-flux data to FITS in ctime format.

        CTIME format: narrow time bins (50ms) with wide energy bins (8).

        Args:
            data: Processed data dictionary from process_highflux_50ms
            filename: Output filename
        """
        n_records = len(data['time'])
        if n_records == 0:
            print(f"Warning: No data to save for {filename}")
            return

        # Create primary HDU
        hdu_primary = fits.PrimaryHDU()

        # Create EBOUNDS extension
        energy_lower = self.energy_bins_50ms['lower']
        energy_upper = self.energy_bins_50ms['upper']
        n_bins = len(energy_lower)

        col_channel = fits.Column(name='CHANNEL', format='I', 
                               array=np.array([0, 1, 2, 3]))
        col_e_min = fits.Column(name='E_MIN', format='D', unit='keV', 
                              array=energy_lower)
        col_e_max = fits.Column(name='E_MAX', format='D', unit='keV', 
                              array=energy_upper)

        hdu_ebounds = fits.BinTableHDU.from_columns(
            [col_channel, col_e_min, col_e_max],
            name='EBOUNDS'
        )

        # Create SPECTRUM extension
        # Each row: time, energy_bins (lower, upper), counts
        time_arr = data['time']
        counts_arr = data['counts']
        channel_arr = data['channel']

        col_time = fits.Column(name='TIME', format='D', unit='s', array=time_arr)
        col_channel = fits.Column(name='CHANNEL', format='I', array=channel_arr)

        # Store energy bin boundaries for each time bin
        n_energy_bins = len(data['energy_bins'][0]['lower'])
        e_min_arr = np.array([eb['lower'] for eb in data['energy_bins']])
        e_max_arr = np.array([eb['upper'] for eb in data['energy_bins']])

        for i in range(n_energy_bins):
            col_e_min = fits.Column(name=f'E_MIN_{i}', format='D', unit='keV', 
                                  array=e_min_arr[:, i])
            col_e_max = fits.Column(name=f'E_MAX_{i}', format='D', unit='keV', 
                                  array=e_max_arr[:, i])

        # Create counts columns for each energy bin
        counts_columns = []
        for i in range(n_energy_bins):
            col_counts = fits.Column(name=f'COUNTS_{i}', format='I', 
                                     array=counts_arr[:, i])
            counts_columns.append(col_counts)

        hdu_spectrum = fits.BinTableHDU.from_columns(
            [col_time, col_channel] + 
            [fits.Column(name=f'E_MIN_{i}', format='D', unit='keV', 
                     array=e_min_arr[:, i]) for i in range(n_energy_bins)] +
            [fits.Column(name=f'E_MAX_{i}', format='D', unit='keV', 
                     array=e_max_arr[:, i]) for i in range(n_energy_bins)] +
            counts_columns,
            name='SPECTRUM'
        )

        # Create GTI extension
        time_min = np.min(time_arr)
        time_max = np.max(time_arr)

        col_start = fits.Column(name='START', format='D', unit='s', 
                                array=np.array([time_min]))
        col_stop = fits.Column(name='STOP', format='D', unit='s', 
                               array=np.array([time_max]))

        hdu_gti = fits.BinTableHDU.from_columns(
            [col_start, col_stop],
            name='GTI'
        )

        # Create header
        header = fits.Header()
        header['DATE'] = Time.now().isot
        header['FILE_VER'] = 'PRELIMINARY'
        header['MISSION'] = 'GRID'
        header['CUBESAT'] = 'GRID-09'
        header['DATE_OBS'] = Time(time_min, format='unix', scale='utc').isot
        header['DATE_END'] = Time(time_max, format='unix', scale='utc').isot
        header['TIME_BIN'] = '50ms'
        header['N_ENERGY_BINS'] = str(n_energy_bins)

        # Update HDUs with header
        hdu_ebounds.header.update(header)
        hdu_spectrum.header.update(header)
        hdu_gti.header.update(header)

        # Save to file
        all_hdus = [hdu_primary, hdu_ebounds, hdu_spectrum, hdu_gti]
        save_path = os.path.join(self.output_path, filename)
        os.makedirs(self.output_path, exist_ok=True)
        fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
        print(f"Saved CTIME FITS: {save_path}")

    def save_to_fits_cspec(self, data, filename):
        """Save 1s high-flux data to FITS in cspec format.

        CSPEC format: wide time bins (1s) with narrow energy bins (80).

        Args:
            data: Processed data dictionary from process_highflux_1s
            filename: Output filename
        """
        n_records = len(data['time'])
        if n_records == 0:
            print(f"Warning: No data to save for {filename}")
            return

        # Create primary HDU
        hdu_primary = fits.PrimaryHDU()

        # Create EBOUNDS extension
        energy_lower = self.energy_bins_1s['lower']
        energy_upper = self.energy_bins_1s['upper']
        n_bins = len(energy_lower)

        col_channel = fits.Column(name='CHANNEL', format='I', 
                               array=np.array([0, 1, 2, 3]))
        col_e_min = fits.Column(name='E_MIN', format='D', unit='keV', 
                              array=energy_lower)
        col_e_max = fits.Column(name='E_MAX', format='D', unit='keV', 
                              array=energy_upper)

        hdu_ebounds = fits.BinTableHDU.from_columns(
            [col_channel, col_e_min, col_e_max],
            name='EBOUNDS'
        )

        # Create SPECTRUM extension
        # Each row: time, energy_bins (lower, upper), counts
        time_arr = data['time']
        counts_arr = data['counts']
        channel_arr = data['channel']

        col_time = fits.Column(name='TIME', format='D', unit='s', array=time_arr)
        col_channel = fits.Column(name='CHANNEL', format='I', array=channel_arr)

        # Store energy bin boundaries for each time bin
        n_energy_bins = len(data['energy_bins'][0]['lower'])
        e_min_arr = np.array([eb['lower'] for eb in data['energy_bins']])
        e_max_arr = np.array([eb['upper'] for eb in data['energy_bins']])

        # Create counts columns for each energy bin
        counts_columns = []
        for i in range(n_energy_bins):
            col_counts = fits.Column(name=f'COUNTS_{i}', format='I', 
                                     array=counts_arr[:, i])
            counts_columns.append(col_counts)

        hdu_spectrum = fits.BinTableHDU.from_columns(
            [col_time, col_channel] + 
            [fits.Column(name=f'E_MIN_{i}', format='D', unit='keV', 
                     array=e_min_arr[:, i]) for i in range(n_energy_bins)] +
            [fits.Column(name=f'E_MAX_{i}', format='D', unit='keV', 
                     array=e_max_arr[:, i]) for i in range(n_energy_bins)] +
            counts_columns,
            name='SPECTRUM'
        )

        # Create GTI extension
        time_min = np.min(time_arr)
        time_max = np.max(time_arr)

        col_start = fits.Column(name='START', format='D', unit='s', 
                                array=np.array([time_min]))
        col_stop = fits.Column(name='STOP', format='D', unit='s', 
                               array=np.array([time_max]))

        hdu_gti = fits.BinTableHDU.from_columns(
            [col_start, col_stop],
            name='GTI'
        )

        # Create header
        header = fits.Header()
        header['DATE'] = Time.now().isot
        header['FILE_VER'] = 'PRELIMINARY'
        header['MISSION'] = 'GRID'
        header['CUBESAT'] = 'GRID-09'
        header['DATE_OBS'] = Time(time_min, format='unix', scale='utc').isot
        header['DATE_END'] = Time(time_max, format='unix', scale='utc').isot
        header['TIME_BIN'] = '1s'
        header['N_ENERGY_BINS'] = str(n_bins)

        # Update HDUs with header
        hdu_ebounds.header.update(header)
        hdu_spectrum.header.update(header)
        hdu_gti.header.update(header)

        # Save to file
        all_hdus = [hdu_primary, hdu_ebounds, hdu_spectrum, hdu_gti]
        save_path = os.path.join(self.output_path, filename)
        os.makedirs(self.output_path, exist_ok=True)
        fits.HDUList(all_hdus).writeto(save_path, overwrite=True)
        print(f"Saved CSPEC FITS: {save_path}")
