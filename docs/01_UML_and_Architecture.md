# GRID Pre-Pipeline: UML Diagrams and Architecture Documentation

## 1. System Overview

The GRID Pre-Pipeline is a Python-based data processing framework designed for processing raw telemetry data from GRID satellite detectors (GRID-11B, GRID-02, GRID-Ground) into standardized FITS scientific data files suitable for astronomical analysis.

## 2. High-Level Architecture

### 2.1 Pipeline Architecture

The system follows a **linear 4-stage pipeline architecture**:

```
┌──────────────────────┐
│  Raw Data (.dat)     │  Binary telemetry files
└──────────┬───────────┘
           │
           v
┌──────────────────────────────────────────────────┐
│ Stage 1: Packet Extraction (packet_extractor.py)│
│  - Parse LVDS packets                            │
│  - Validate checksums and length                 │
│  - Extract application layer packets             │
│  - Classify by frame type                        │
└──────────┬───────────────────────────────────────┘
           │
           v  FITS (_pac_*.fits)
┌──────────────────────────────────────────────────┐
│ Stage 2: Data Unpacking (data_unpacker.py)      │
│  - Parse packet contents                         │
│  - Extract structured fields                     │
│  - Separate EVENTS/SPECTRA/HOUSEKEEPING          │
└──────────┬───────────────────────────────────────┘
           │
           v  FITS (_unp_*.fits)
┌──────────────────────────────────────────────────┐
│ Stage 3: Event Reconstruction (event_recon*.py) │
│  - ADC calibration                               │
│  - Energy conversion                             │
│  - Channel separation (0-3)                      │
│  - Time precision calculation                    │
└──────────┬───────────────────────────────────────┘
           │
           v  FITS (_tte_*.fits)
┌──────────────────────────────────────────────────┐
│ Stage 4: File Formatting (file_formatter.py)    │
│  - Add FITS metadata                             │
│  - Create EBOUNDS extension                      │
│  - Create GTI extension                          │
│  - Format EVT files                              │
└──────────┬───────────────────────────────────────┘
           │
           v  Final FITS (_evt_*.fits)
```

### 2.2 Design Patterns

1. **Strategy Pattern**: The `Detector` abstract base class defines the interface, with concrete implementations for different payloads (GRID11BDetector, GRIDGroundDetector)

2. **Template Method**: Each pipeline stage follows a consistent pattern:
   - Find unprocessed files
   - Process each file using detector-specific methods
   - Save output to next stage directory
   - Log processed files to avoid reprocessing

3. **Factory Pattern**: The main.py instantiates the appropriate detector based on payload_number

## 3. Class Diagram (UML)

```
┌─────────────────────────────────────────────┐
│              <<abstract>>                   │
│              Detector                       │
├─────────────────────────────────────────────┤
│ - detector_name: str                        │
│ - short_name: str                           │
│ - source_path_pattern: str                  │
│ - output_path: str                          │
│ - gagg_channels: list[int]                  │
├─────────────────────────────────────────────┤
│ + __init__(detector_name, short_name,       │
│            source_pattern, valid_channels)  │
│ + extract_packets(filename): dict           │
│ + unpack_packets(type, packets): dict       │
│ + calibrate_adc(value, channel): float      │
│ + adc_to_energy(adc, channel): float        │
│ + read_ec_coef(): void                      │
└─────────────────┬───────────────────────────┘
                  │
                  │ inheritance
                  │
      ┌───────────┴───────────┐
      │                       │
      v                       v
┌─────────────────┐   ┌─────────────────┐
│ GRID11BDetector │   │GRIDGroundDetector│
├─────────────────┤   ├─────────────────┤
│+ __init__()     │   │+ __init__()     │
│                 │   │                 │
│Private fields:  │   │Private fields:  │
│- lvds_pattern   │   │- lvds_pattern   │
│- app_header_pat │   │- app_header_pat │
│- event_pattern  │   │- event_pattern  │
│- spec_pattern   │   │- spec_pattern   │
│- hk_pattern     │   │- hk_pattern     │
│- ec_low: dict   │   │- ec_low: dict   │
│- ec_high: dict  │   │- ec_high: dict  │
│                 │   │                 │
│Private methods: │   │Private methods: │
│- find_and_unpack│   │- find_and_unpack│
│  _lvds_packets()│   │  _lvds_packets()│
│- find_and_unpack│   │- find_and_unpack│
│  _app_packets() │   │  _app_packets() │
│- find_and_class │   │- find_and_class │
│  ify_tte_frames│   │  ify_tte_frames│
│- find_and_class │   │- find_and_class │
│  ify_spec_frame│   │  ify_spec_frame│
│- find_and_handle│   │- find_and_handle│
│  _hk_frames()   │   │  _hk_frames()   │
└─────────────────┘   └─────────────────┘
```

## 4. Module Structure

```
grid_pre_pipline/
├── src/
│   ├── main.py                 # Entry point, orchestrates pipeline
│   ├── packet_extractor.py     # Stage 1: Extract packets
│   ├── data_unpacker.py        # Stage 2: Unpack data
│   ├── event_reconstructor.py  # Stage 3: Reconstruct events
│   ├── file_formatter.py       # Stage 4: Format files
│   ├── utils.py                # Helper functions
│   ├── paths.py                # Path configuration
│   └── detectors/
│       ├── __init__.py
│       ├── detector.py         # Abstract base class
│       ├── detector_grid_11b.py       # GRID-11B implementation
│       ├── detector_grid_ground.py    # Ground detector implementation
│       ├── detector_utils.py          # CRC16, checksum utilities
│       ├── const_grid_11b.py          # Constants
│       ├── parity_check.py            # Parity checking
│       ├── check_sum.py               # Checksum validation
│       └── print_bytes.py             # Debug utilities
```

## 5. Data Flow Architecture

```
┌──────────────┐
│ Raw .dat file│
└──────┬───────┘
       │
       v
┌──────────────────────────┐
│ LVDS Packet Structure    │
│ Header: 0xEB905716       │
│ Length: 2 bytes          │
│ Data: variable (≤2036B)  │
│ Checksum: 2 bytes        │
│ Footer: 0x10BD59BF       │
└──────┬───────────────────┘
       │ Extract & Validate
       v
┌──────────────────────────┐
│ Application Layer Packet │
│ Header: GRID (4 bytes)   │
│ Frame Type: 1 byte       │
│   0x02: LOG              │
│   0x03: HOUSEKEEPING     │
│   0x04: SCIENCE          │
│   0x05: IV/VBR           │
│ Data: variable           │
│ Checksum: 2 bytes        │
│ Footer: 0x37373377       │
└──────┬───────────────────┘
       │ Parse by frame type
       v
       ├──> HOUSEKEEPING ──> HK Frames
       │    (187 bytes)       ├─ UTC
       │                      ├─ Temperatures
       │                      ├─ Voltages
       │                      └─ Currents
       │
       └──> SCIENCE ────────┐
                            │
            ┌───────────────┴────────────────┐
            v                                v
    ┌───────────────┐              ┌────────────────┐
    │ EVENT Frames  │              │ SPECTRA Frames │
    │ (528 bytes)   │              │ (528 bytes)    │
    ├───────────────┤              ├────────────────┤
    │ Header: 0x1C1C│              │ Header: 0x3F3F │
    │ UTC: 4 bytes  │              │ UTC: 4 bytes   │
    │ Timestamp: 8B │              │ Timestamp: 8B  │
    │ Channel: 2B   │              │ Channel: 2B    │
    │ Events: 41×12B│              │ Long Spec: 82×2│
    │ CRC16: 2 bytes│              │ Short Spec:160 │
    │ Footer: 0xCC11│              │ CRC16: 2 bytes │
    └───────┬───────┘              └────────┬───────┘
            │                               │
            └───────────┬───────────────────┘
                        │
                        v
              ┌──────────────────┐
              │ Unpacked Data    │
              │ (FITS Binary)    │
              ├──────────────────┤
              │ UTC              │
              │ TIMESTAMP_REF    │
              │ TIMESTAMP_OFFSET │
              │ CHANNEL          │
              │ ADC_VALUE        │
              │ SPECTRA arrays   │
              └────────┬─────────┘
                       │
                       v ADC Calibration
              ┌──────────────────┐
              │ Event Data       │
              │ (per channel)    │
              ├──────────────────┤
              │ UTC (accurate)   │
              │ ENERGY (keV)     │
              │ ADC_CALIBRATED   │
              └────────┬─────────┘
                       │
                       v Format to standard
              ┌──────────────────┐
              │ EVT FITS File    │
              ├──────────────────┤
              │ PRIMARY HDU      │
              │ EBOUNDS HDU      │
              │ GTI HDU          │
              │ EVENTS0 HDU      │
              │ EVENTS1 HDU      │
              │ EVENTS2 HDU      │
              │ EVENTS3 HDU      │
              └──────────────────┘
```

## 6. Key Algorithms

### 6.1 Multi-Level Packet Parsing

The system uses a hierarchical parsing approach:

1. **LVDS Layer** (Physical Layer)
   - Uses regex pattern matching with header/footer validation
   - Checksum validation using custom checksum_11b function
   - Length validation (4 < data_len ≤ 2036)

2. **Application Layer** (Data Link Layer)
   - Frame type identification (0x02-0x05)
   - CRC16-XMODEM checksum validation
   - Segregation into HK and Science data

3. **Frame Layer** (Presentation Layer)
   - Event frame identification (header: 0x1C1C2288, footer: 0xCC118822)
   - Spectrum frame identification (header: 0x3F3F44CC, footer: 0x33FFCC44)
   - Housekeeping frame identification (header: 0x1A2B3C4D)
   - CRC16 validation for each frame type

### 6.2 Energy Calibration Algorithm

```python
def adc_to_energy(adc_calibrated, channel):
    """
    Piecewise polynomial energy conversion
    Threshold: 50.2 keV
    """
    if channel == 3:
        return NaN  # Channel 3 is invalid
    
    # Low energy range: E ≤ 50.2 keV
    ec_low = coefficients_low[channel]  # [a, b, c]
    energy = a * adc² + b * adc + c
    
    if energy <= 50.2:
        return energy
    
    # High energy range: E > 50.2 keV
    ec_high = coefficients_high[channel]  # [a, b, c]
    energy = a * adc² + b * adc + c
    return energy
```

**Physical Meaning**: The detector's response is non-linear due to:
- SiPM saturation effects at high energies
- Temperature-dependent gain variations
- Different scintillation efficiency at different energy ranges

### 6.3 Time Precision Calculation

```python
# Crystal oscillator frequency (measured)
mean_value = 99998665  # Hz

# Accurate UTC time calculation
utc_accurate = utc_integer + timestamp_offset / mean_value
```

**Physical Meaning**:
- `utc_integer`: Coarse second-level timestamp
- `timestamp_offset`: Sub-second offset in clock ticks
- Result: Microsecond-precision timestamp for event arrival time

## 7. Component Responsibilities

### 7.1 packet_extractor.py
**Responsibility**: Raw data ingestion and packet extraction

**Key Functions**:
- `extract_packets(detector)`: Main loop over unprocessed files
- `save_packets_tmp()`: Serializes packets to FITS format

**Input**: Raw `.dat` binary files
**Output**: `*_pac_*.fits` files with three HDU extensions: EVENTS, SPECTRA, HOUSEKEEPING

### 7.2 data_unpacker.py
**Responsibility**: Binary packet parsing into structured fields

**Key Functions**:
- `unpack_data(detector)`: Main loop over packet FITS files
- `save_unpacked_data()`: Creates multi-HDU FITS with structured columns
- `create_spectrum_column()`: Handles multi-dimensional spectrum arrays

**Input**: `*_pac_*.fits` files
**Output**: `*_unp_*.fits` files with parsed fields (UTC, CHANNEL, ADC_VALUE, etc.)

### 7.3 event_reconstructor.py
**Responsibility**: Physical calibration and energy conversion

**Key Functions**:
- `reconstruct_events(detector)`: Main loop with ThreadPoolExecutor for parallel processing
- `process_event()`: Worker function for single-event calibration
- `get_utc_pps()`: Extracts PPS (pulse-per-second) timestamps

**Input**: `*_unp_*.fits` files
**Output**: `*_tte_*.fits` files with calibrated energy values per channel

### 7.4 file_formatter.py
**Responsibility**: FITS standardization for astronomical analysis

**Key Functions**:
- `save_evt_files(detector)`: Formats events into standard EVT structure

**Input**: `*_tte_*.fits` files
**Output**: Final `*_evt_*.fits` files with:
- EBOUNDS: Energy bin boundaries
- GTI: Good Time Intervals
- EVENTS[0-3]: Per-channel event lists

### 7.5 utils.py
**Responsibility**: File tracking and logging

**Key Functions**:
- `find_unprocessed_files(pattern, log)`: Returns files not yet processed
- `record_processed_file(file, log)`: Appends to processing log

**Purpose**: Enables incremental processing and crash recovery

### 7.6 paths.py
**Responsibility**: Centralized path management

**Configuration**:
- `source_dir`: Raw data input directory
- `output_dir`: Processed data output directory
- `path_packets`, `path_unpacked_data`, `path_events`, `path_evt_files`: Stage-specific subdirectories

## 8. Concurrency Model

### 8.1 Pipeline-Level Parallelism
Currently **sequential**: Stages 1-4 execute serially. Each stage must complete before the next begins.

### 8.2 File-Level Parallelism
Currently **sequential**: Files are processed one at a time within each stage.

### 8.3 Event-Level Parallelism
**Implemented** in event_reconstructor.py using ThreadPoolExecutor:
```python
with ThreadPoolExecutor() as executor:
    futures = [executor.submit(process_event, i) for i in range(len(utcs))]
    for future in as_completed(futures):
        # Collect results
```

**Rationale**: Energy calibration is CPU-bound and embarrassingly parallel.

## 9. Error Handling Strategy

The system uses **graceful degradation**:

1. **Packet-Level Validation**:
   - Length errors → Skip packet, continue processing
   - Checksum errors → Skip packet, continue processing
   - Time errors (UTC=0) → Skip packet, continue processing

2. **File-Level Logging**:
   - Successfully processed files → Logged to prevent reprocessing
   - Failed files → Remain unlogged, will be retried on next run

3. **Channel-Level Handling**:
   - Invalid channel 3 → Return NaN for energy, don't crash

## 10. Extensibility Points

### 10.1 Adding New Detectors
1. Create new detector class inheriting from `Detector`
2. Implement abstract methods:
   - `extract_packets()`
   - `unpack_packets()`
   - `calibrate_adc()`
   - `adc_to_energy()`
3. Define detector-specific regex patterns and packet structures
4. Update `main.py` to instantiate new detector

### 10.2 Adding New Frame Types
1. Add regex pattern to detector class
2. Implement frame extraction method
3. Implement unpacking function
4. Update `unpack_packets()` dispatcher

### 10.3 Adding New Calibration Methods
1. Override `calibrate_adc()` in detector subclass
2. Add calibration coefficient loading in `read_ec_coef()`
3. Implement temperature-dependent corrections if needed

## 11. Dependencies

### External Libraries
- **astropy**: FITS file I/O and time conversion
- **numpy**: Numerical array operations
- **tqdm**: Progress bars for user feedback
- **concurrent.futures**: Thread-based parallelism

### Standard Library
- **os**: File path manipulation
- **re**: Regular expression pattern matching
- **struct**: Binary data unpacking
- **json**: Calibration coefficient loading

## 12. Testing Strategy (Currently Not Implemented)

**Recommended Tests**:
1. **Unit Tests**:
   - Checksum validation functions
   - Energy calibration accuracy
   - Time precision calculation

2. **Integration Tests**:
   - End-to-end pipeline on small test files
   - FITS file structure validation
   - Cross-validation with ground truth

3. **Performance Tests**:
   - Processing throughput (files/hour)
   - Memory usage profiling
   - Parallelism scaling efficiency
