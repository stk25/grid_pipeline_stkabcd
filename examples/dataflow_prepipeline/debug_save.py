#!/usr/bin/env python3
"""
Debug script for saving GRID-09 packets to FITS.
"""

import os
import sys
import traceback
import numpy as np
from astropy.io import fits

# Add current directory to path
sys.path.insert(0, os.path.dirname(__file__))

from detectors_new import GRID09DetectorNew

def debug_save():
    """Debug packet saving."""
    print("=" * 60)
    print("GRID-09 Packet Saving Debug")
    print("=" * 60)

    # Create detector instance
    detector = GRID09DetectorNew()

    # Test data file path
    data_file = "/home/stk25/GridPipeline/grid-pipeline/examples/dataflow_prepipeline/__pycache__/onorbit_test2.dat"

    # Extract packets
    print("\nExtracting packets...")
    packets = detector.extract_packets(data_file)

    # Try to save EVENTS packets
    if 'EVENTS' in packets:
        print("\nSaving EVENTS packets...")
        events = packets['EVENTS']
        print(f"  Number of packets: {len(events[2])}")
        print(f"  Packet length: {events[3]}")
        print(f"  UTCs length: {len(events[0])}")
        print(f"  Timestamps length: {len(events[1])}")

        try:
            hdu_primary = fits.PrimaryHDU()
            all_hdus = [hdu_primary]

            packet_utc_arr = np.array(events[0], dtype=np.int32)
            packet_timestamp_arr = np.array(events[1], dtype=np.int64)
            packets_arr = np.frombuffer(
                b''.join(events[2]), dtype=np.uint8
            ).reshape(-1, events[3])

            print(f"  UTC array shape: {packet_utc_arr.shape}")
            print(f"  Timestamp array shape: {packet_timestamp_arr.shape}")
            print(f"  Packets array shape: {packets_arr.shape}")

            col_utc = fits.Column(name='UTC', format='J', unit='s', array=packet_utc_arr)
            col_ts = fits.Column(name='TIMESTAMP', format='K', array=packet_timestamp_arr)
            col_pkt = fits.Column(
                name='PACKET', format=f'{events[3]}B', array=packets_arr
            )

            hdu = fits.BinTableHDU.from_columns(
                [col_utc, col_ts, col_pkt], name='EVENTS'
            )
            all_hdus.append(hdu)

            output_dir = "./output"
            os.makedirs(output_dir, exist_ok=True)
            output_file = os.path.join(output_dir, "09_events_debug.fits")
            fits.HDUList(all_hdus).writeto(output_file, overwrite=True)
            print(f"  Saved: {output_file}")
        except Exception as e:
            print(f"  ERROR: {e}")
            traceback.print_exc()

    # Try to save HOUSEKEEPING packets
    if 'HOUSEKEEPING' in packets:
        print("\nSaving HOUSEKEEPING packets...")
        hk = packets['HOUSEKEEPING']
        print(f"  Number of packets: {len(hk[2])}")
        print(f"  Packet length: {hk[3]}")
        print(f"  UTCs length: {len(hk[0])}")
        print(f"  Timestamps length: {len(hk[1])}")

        try:
            hdu_primary = fits.PrimaryHDU()
            all_hdus = [hdu_primary]

            packet_utc_arr = np.array(hk[0], dtype=np.int32)
            packets_arr = np.frombuffer(
                b''.join(hk[2]), dtype=np.uint8
            ).reshape(-1, hk[3])

            print(f"  UTC array shape: {packet_utc_arr.shape}")
            print(f"  Packets array shape: {packets_arr.shape}")

            col_utc = fits.Column(name='UTC', format='J', unit='s', array=packet_utc_arr)
            col_pkt = fits.Column(
                name='PACKET', format=f'{hk[3]}B', array=packets_arr
            )

            hdu = fits.BinTableHDU.from_columns(
                [col_utc, col_pkt], name='HOUSEKEEPING'
            )
            all_hdus.append(hdu)

            output_dir = "./output"
            os.makedirs(output_dir, exist_ok=True)
            output_file = os.path.join(output_dir, "09_hk_debug.fits")
            fits.HDUList(all_hdus).writeto(output_file, overwrite=True)
            print(f"  Saved: {output_file}")
        except Exception as e:
            print(f"  ERROR: {e}")
            traceback.print_exc()

    print("\n" + "=" * 60)
    print("Debug completed!")
    print("=" * 60)

if __name__ == "__main__":
    debug_save()
