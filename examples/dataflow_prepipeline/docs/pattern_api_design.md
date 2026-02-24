# Pattern API Design for the Dataflow Pre-Pipeline

This document defines high-level APIs for the data access and analysis patterns
identified in [`computation_patterns.md`](computation_patterns.md). The goal is
to **decouple the scientific computation representation from underlying
optimizations** — users express *what* computation to perform, and the framework
decides *how* to execute it (vectorization, parallelization, GPU offload, etc.).

Each pipeline node is then re-expressed using these APIs, demonstrating that the
entire pipeline can be described through a small set of composable building
blocks.

---

## 1. Design Principles

| Principle | Description |
|-----------|-------------|
| **Declarative** | Users describe the computation pattern and its parameters, not the loop structure or memory layout. |
| **Composable** | Patterns can be combined within a single node (e.g., scan → validate → extract). |
| **Backend-agnostic** | The same API call can be lowered to NumPy, Numba, CUDA, or a distributed runtime without changing user code. |
| **Schema-aware** | Field names, data types, and units are first-class metadata, enabling automatic validation and serialization. |

---

## 2. Data Access Pattern APIs

### 2.1 `StreamScan` — Sequential Stream Scan

Traverse a byte stream or array sequentially, locating frames that match a
structural pattern.

```python
class StreamScan:
    """Scan a byte stream to find and extract frames matching a pattern.

    The framework may choose regex, SIMD, or hardware-accelerated scanning
    depending on the backend.
    """

    def __init__(self, frame_pattern: bytes, frame_size: int):
        """
        Args:
            frame_pattern: Byte pattern (with wildcards) that marks a valid frame.
            frame_size: Expected size of each matched frame in bytes.
        """
        self.frame_pattern = frame_pattern
        self.frame_size = frame_size

    def find_all(self, data: bytes) -> list[bytes]:
        """Return all non-overlapping frame matches in `data`."""
        ...
```

**Used by:** `lvds_unpacker`, `app_unpacker`, `tte_classifier`, `spec_classifier`, `hk_handler`

---

### 2.2 `ElementWise` — Independent Per-Element Operation

Apply a function independently to every element (or row) of an array, with no
cross-element dependencies.

```python
class ElementWise:
    """Apply a function to each element of an input array.

    The framework may auto-vectorize with NumPy, JIT-compile with Numba,
    or dispatch to GPU kernels.
    """

    def __init__(self, func, input_fields: list[str], output_field: str):
        """
        Args:
            func: Callable (element) -> value. Pure, no side effects.
            input_fields: Names of input columns consumed from the data dict.
            output_field: Name of the output column produced.
        """
        self.func = func
        self.input_fields = input_fields
        self.output_field = output_field

    def apply(self, data: dict) -> dict:
        """Apply `func` element-wise and add `output_field` to `data`."""
        ...
```

**Used by:** `utc_refiner`, `adc_calibrator`, `energy_converter`, `events_formatter`

---

### 2.3 `Aggregate` — Full-Scan Reduction

Read all elements to compute summary statistics (min, max, count, sum, etc.).

```python
class Aggregate:
    """Reduce an array or set of arrays to summary values.

    The framework may use tree reduction, parallel prefix sums, or
    distributed reduce depending on data size.
    """

    def __init__(self, reducers: dict):
        """
        Args:
            reducers: Mapping from output name to (input_field, reduce_func).
                      reduce_func can be a callable (e.g., np.min) or a
                      string shorthand ('min', 'max', 'sum', 'count', 'mean').
                      Example: {'utc_min': ('UTC', 'min'),
                                'utc_max': ('UTC', 'max')}
        """
        self.reducers = reducers

    def compute(self, data: dict) -> dict:
        """Compute all reductions and return summary dict."""
        ...
```

**Used by:** `metadata_builder`, `gti_builder`, `event_writer`

---

### 2.4 `GroupBy` — Key-Based Partitioning

Split a dataset into disjoint subsets based on a categorical key.

```python
class GroupBy:
    """Partition arrays by a key column.

    The framework may use hash partitioning, radix sort, or masked
    selection depending on cardinality.
    """

    def __init__(self, key_field: str, key_values: list = None):
        """
        Args:
            key_field: Column name to group by.
            key_values: Optional explicit list of key values to expect.
        """
        self.key_field = key_field
        self.key_values = key_values

    def partition(self, data: dict) -> dict:
        """Return {key_value: subset_dict} for each distinct key."""
        ...
```

**Used by:** `event_writer`

---

### 2.5 `LookupTable` — Table-Driven Mapping

Map input values to output values using a pre-loaded coefficient table or bin
edge array.

```python
class LookupTable:
    """Map values through a pre-computed table or coefficient set.

    The framework may use interpolation tables, hash maps, or binary
    search depending on the table structure.
    """

    def __init__(self, table, method: str = 'digitize'):
        """
        Args:
            table: Array of bin edges, dict of coefficients, or similar.
            method: 'digitize' for binning, 'polynomial' for coefficient
                    evaluation, 'direct' for index lookup.
        """
        self.table = table
        self.method = method

    def lookup(self, values):
        """Map each value through the table."""
        ...
```

**Used by:** `ebounds_builder`, `energy_converter`, `adc_calibrator`, `events_formatter`

---

### 2.6 `BulkIO` — File Read / Write

Read or write an entire dataset in one operation. Abstracts the on-disk format
(FITS, HDF5, Parquet, raw binary) from the in-memory representation.

```python
class BulkIO:
    """Read/write complete datasets between memory and storage.

    The framework may use memory-mapped I/O, async I/O, or distributed
    file systems depending on the backend.
    """

    @staticmethod
    def read(path: str, format: str = 'fits', extensions: list = None) -> dict:
        """Read a file into a dict of arrays.

        Args:
            path: File path.
            format: 'fits', 'hdf5', 'binary', etc.
            extensions: For multi-extension formats, which extensions to read.
        """
        ...

    @staticmethod
    def write(data: dict, path: str, format: str = 'fits',
              schema: dict = None) -> None:
        """Write a dict of arrays to a file.

        Args:
            data: Column-oriented data dict.
            path: Output file path.
            format: Target format.
            schema: Column metadata (name, format code, unit).
        """
        ...
```

**Used by:** `file_reader`, `packet_reader`, `event_data_reader`, `evt_reader`,
`packet_saver`, `unpacked_data_saver`, `event_saver`, `evt_writer`

---

## 3. Analysis Pattern APIs

### 3.1 `ProtocolParser` — Binary Protocol Parsing

Combine stream scanning with structural validation (length, checksum, CRC) to
extract valid frames from raw telemetry.

```python
class ProtocolParser:
    """Parse binary protocol frames with integrity checking.

    Composes StreamScan + validation into a single declarative unit.
    The framework may batch-validate checksums using SIMD or GPU.
    """

    def __init__(
        self,
        frame_pattern: bytes,
        frame_size: int,
        header_spec: dict = None,
        checksum: dict = None,
        crc: dict = None,
        filters: list = None
    ):
        """
        Args:
            frame_pattern: Byte pattern for frame detection.
            frame_size: Expected frame length.
            header_spec: Field extraction spec for frame headers.
                         Example: {'utc': {'offset': 4, 'size': 4, 'endian': 'big'}}
            checksum: Checksum config.
                      Example: {'func': 'sum16', 'data_range': (4, 2042),
                                'stored_offset': 2042}
            crc: CRC config.
                 Example: {'func': 'crc16_xmodem', 'data_range': (0, 522),
                           'stored_offset': 522}
            filters: Post-validation predicates.
                     Example: [lambda fields: fields['utc'] != 0]
        """
        self.frame_pattern = frame_pattern
        self.frame_size = frame_size
        self.header_spec = header_spec or {}
        self.checksum = checksum
        self.crc = crc
        self.filters = filters or []

    def parse(self, raw_data: bytes) -> list[dict]:
        """Scan, validate, filter, and return list of parsed frames."""
        ...
```

**Used by:** `lvds_unpacker`, `app_unpacker`, `tte_classifier`, `spec_classifier`, `hk_handler`

---

### 3.2 `PacketDecoder` — Fixed-Layout Binary Decoding

Decode binary packets with known fixed layouts into structured columnar arrays.

```python
class PacketDecoder:
    """Decode fixed-layout binary packets into structured arrays.

    Uses a declarative field specification to extract fields. The
    framework may use vectorized NumPy, struct-based unpacking, or
    compiled decoders.
    """

    def __init__(self, field_spec: list[dict]):
        """
        Args:
            field_spec: List of field definitions, each a dict:
                {
                    'name': str,           # Output field name
                    'offset': int,         # Byte offset within the packet
                    'dtype': str,          # 'uint8', 'uint16_be', 'uint32_be', etc.
                    'unit': str,           # Physical unit (optional)
                    'repeat': int,         # Number of elements (default 1)
                    'transform': callable, # Optional post-decode transform
                }
        """
        self.field_spec = field_spec

    def decode(self, packets: list[bytes]) -> dict:
        """Decode all packets and return a dict of arrays.

        Returns:
            dict mapping field name to numpy array.
        """
        ...
```

**Used by:** `event_unpacker`, `spec_unpacker`, `hk_unpacker`

---

### 3.3 `Calibrator` — Element-Wise Calibration with Coefficients

Apply a calibration function element-wise using per-channel (or per-group)
coefficients.

```python
class Calibrator:
    """Apply calibration functions per element with channel-specific coefficients.

    Composes ElementWise + LookupTable into a calibration-specific API.
    The framework may vectorize per-channel polynomial evaluation using
    masked operations or GPU kernels.
    """

    def __init__(
        self,
        func,
        coefficients: dict = None,
        channel_field: str = 'CHANNEL'
    ):
        """
        Args:
            func: Callable (value, coeffs) -> calibrated_value.
                  Or a string identifier: 'linear', 'polynomial',
                  'piecewise_polynomial'.
            coefficients: Per-channel coefficient dict.
                          Example: {0: [a, b, c], 1: [a, b, c], ...}
            channel_field: Name of the field that identifies the channel.
        """
        self.func = func
        self.coefficients = coefficients or {}
        self.channel_field = channel_field

    def calibrate(self, values, channels=None) -> 'np.ndarray':
        """Apply calibration to each element.

        Args:
            values: Array of raw values.
            channels: Array of channel identifiers (same length as values).

        Returns:
            Array of calibrated values.
        """
        ...
```

**Used by:** `utc_refiner`, `adc_calibrator`, `energy_converter`

---

### 3.4 `Classifier` — Binning and Category Assignment

Assign each element to a discrete bin or category based on its value.

```python
class Classifier:
    """Bin or categorize elements based on value ranges or rules.

    The framework may use np.digitize, binary search, or hash-based
    dispatch.
    """

    def __init__(
        self,
        bins: 'np.ndarray' = None,
        rules: list[tuple] = None,
        default: int = 0
    ):
        """
        Args:
            bins: Array of bin edges for digitization.
            rules: List of (condition_func, label) pairs for rule-based
                   classification.
            default: Default category for unmatched values.
        """
        self.bins = bins
        self.rules = rules or []
        self.default = default

    def classify(self, values) -> 'np.ndarray':
        """Assign each value to a bin index or category label."""
        ...
```

**Used by:** `events_formatter` (PI binning, event type classification)

---

## 4. Pipeline Nodes Expressed with Pattern APIs

Below, each node from the pipeline is re-expressed using the APIs defined above.
This demonstrates that every node can be described declaratively through pattern
composition, with no explicit loops, NumPy calls, or I/O format details in the
scientific logic.

### Stage 1: Packet Extraction

```python
# ── file_reader ──────────────────────────────────────────────────────
file_reader = BulkIO.read(path=input_path, format='binary')

# ── lvds_unpacker ────────────────────────────────────────────────────
lvds_parser = ProtocolParser(
    frame_pattern=b'\xeb\x90\x57\x16' + b'.' * 2040 + b'\x10\xbd\x59\xbf',
    frame_size=2048,
    header_spec={
        'data_length': {'offset': 4, 'size': 2, 'endian': 'big',
                        'transform': lambda v: v + 1},
    },
    checksum={'func': 'sum16', 'data_range': (4, 2042),
              'stored_offset': 2042},
    filters=[
        lambda f: 4 < f['data_length'] <= 2036,
    ]
)
lvds_payloads = lvds_parser.parse(raw_data)

# ── app_unpacker ─────────────────────────────────────────────────────
app_parser = ProtocolParser(
    frame_pattern=b'\x47\x52\x49\x44' + b'.' * 14,   # header
    frame_size=None,  # variable length, determined from header
    header_spec={
        'data_length': {'offset': 14, 'size': 4, 'endian': 'big'},
        'frame_type':  {'offset': 12, 'size': 1},
    },
    checksum={'func': 'sum16', 'data_range': (4, -6),
              'stored_offset': -6},
    filters=[
        lambda f: f['data_length'] <= 8192,
        lambda f: f['tail'] == b'\x37\x37\x33\x77',
    ]
)
app_frames = app_parser.parse(lvds_payload)

# ── tte_classifier ───────────────────────────────────────────────────
tte_parser = ProtocolParser(
    frame_pattern=b'\x1c\x1c\x22\x88' + b'.' * 520 + b'\xcc\x11\x88\x22',
    frame_size=528,
    header_spec={
        'utc': {'offset': 4, 'size': 4, 'endian': 'big'},
        'timestamp': {'offset': 28, 'size': 4, 'endian': 'big'},
    },
    crc={'func': 'crc16_xmodem', 'data_range': (0, 522),
         'stored_offset': 522},
    filters=[lambda f: f['utc'] != 0]
)
tte_events = tte_parser.parse(sci_data)

# ── spec_classifier ──────────────────────────────────────────────────
spec_parser = ProtocolParser(
    frame_pattern=b'\x3f\x3f\x44\xcc' + b'.' * 520 + b'\x33\xff\xcc\x44',
    frame_size=528,
    header_spec={
        'utc': {'offset': 4, 'size': 4, 'endian': 'big'},
        'timestamp': {'offset': 28, 'size': 4, 'endian': 'big'},
    },
    crc={'func': 'crc16_xmodem', 'data_range': (0, 522),
         'stored_offset': 522},
    filters=[lambda f: f['utc'] != 0]
)
spec_frames = spec_parser.parse(sci_data)

# ── hk_handler ───────────────────────────────────────────────────────
hk_parser = ProtocolParser(
    frame_pattern=b'\x1a\x2b\x3c\x4d' + b'.' * 183,
    frame_size=187,
    header_spec={
        'utc': {'offset': 4, 'size': 4, 'endian': 'big'},
    },
    crc={'func': 'crc16_xmodem', 'data_range': (0, 185),
         'stored_offset': 185},
    filters=[lambda f: f['utc'] != 0]
)
hk_frames = hk_parser.parse(hk_data)

# ── packet_saver ─────────────────────────────────────────────────────
BulkIO.write(
    data={'EVENTS': tte_events, 'SPECTRA': spec_frames,
          'HOUSEKEEPING': hk_frames},
    path=output_path,
    format='fits',
    schema={
        'EVENTS':       {'UTC': 'J', 'TIMESTAMP': 'K', 'PACKET': '528B'},
        'SPECTRA':      {'UTC': 'J', 'TIMESTAMP': 'K', 'PACKET': '528B'},
        'HOUSEKEEPING': {'UTC': 'J', 'PACKET': '187B'},
    }
)
```

### Stage 2: Data Unpacker

```python
# ── packet_reader ────────────────────────────────────────────────────
packets = BulkIO.read(path=packet_fits_path, format='fits',
                      extensions=['EVENTS', 'SPECTRA', 'HOUSEKEEPING'])

# ── event_unpacker ───────────────────────────────────────────────────
event_decoder = PacketDecoder(field_spec=[
    {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be',
     'unit': 's',    'scope': 'header'},
    {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be',
     'scope': 'header'},
    {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be',
     'scope': 'header'},
    # 41 events starting at byte 28, 12 bytes each
    {'name': 'TIMESTAMP_OFFSET', 'offset': 0,  'dtype': 'uint32_be',
     'scope': 'event', 'event_offset': 28, 'event_stride': 12,
     'event_count': 41},
    {'name': 'ADC_MAX',          'offset': 4,  'dtype': 'uint16_be',
     'scope': 'event', 'event_offset': 28, 'event_stride': 12,
     'event_count': 41},
    {'name': 'ADC_BASE',         'offset': 6,  'dtype': 'uint16_be',
     'scope': 'event', 'event_offset': 28, 'event_stride': 12,
     'event_count': 41,
     'transform': lambda v: round(v / 4)},
])
event_data = event_decoder.decode(packets['EVENTS'])
# Derived field: ADC_VALUE = ADC_MAX - ADC_BASE
event_data['ADC_VALUE'] = ElementWise(
    func=lambda adc_max, adc_base: adc_max - adc_base,
    input_fields=['ADC_MAX', 'ADC_BASE'],
    output_field='ADC_VALUE'
).apply(event_data)

# ── spec_unpacker ────────────────────────────────────────────────────
spec_decoder = PacketDecoder(field_spec=[
    {'name': 'UTC',              'offset': 4,  'dtype': 'uint32_be',
     'unit': 's'},
    {'name': 'TIMESTAMP_REF',    'offset': 12, 'dtype': 'uint64_be'},
    {'name': 'TIMESTAMP_OFFSET', 'offset': 30, 'dtype': 'uint64_be'},
    {'name': 'CHANNEL',          'offset': 20, 'dtype': 'uint16_be'},
    {'name': 'LONG_SPECTRA',     'offset': 38, 'dtype': 'uint16_be',
     'repeat': 82},
    {'name': 'SHORT_SPECTRA',    'offset': 202, 'dtype': 'uint16_be',
     'repeat': 160, 'reshape': (20, 8)},
])
spec_data = spec_decoder.decode(packets['SPECTRA'])

# ── hk_unpacker ──────────────────────────────────────────────────────
hk_decoder = PacketDecoder(field_spec=[
    {'name': 'UTC',        'offset': 4,   'dtype': 'uint32_be', 'unit': 's'},
    {'name': 'SIPM_TEMP0', 'offset': 86,  'dtype': 'int16_be',  'unit': '0.01K'},
    {'name': 'SIPM_TEMP1', 'offset': 92,  'dtype': 'int16_be',  'unit': '0.01K'},
    {'name': 'SIPM_TEMP2', 'offset': 98,  'dtype': 'int16_be',  'unit': '0.01K'},
    {'name': 'SIPM_TEMP3', 'offset': 104, 'dtype': 'int16_be',  'unit': '0.01K'},
    {'name': 'VMON0',      'offset': 82,  'dtype': 'uint16_be', 'unit': 'mV'},
    {'name': 'VMON1',      'offset': 88,  'dtype': 'uint16_be', 'unit': 'mV'},
    {'name': 'VMON2',      'offset': 94,  'dtype': 'uint16_be', 'unit': 'mV'},
    {'name': 'VMON3',      'offset': 100, 'dtype': 'uint16_be', 'unit': 'mV'},
    {'name': 'IMON0',      'offset': 84,  'dtype': 'uint16_be', 'unit': 'uA'},
    {'name': 'IMON1',      'offset': 90,  'dtype': 'uint16_be', 'unit': 'uA'},
    {'name': 'IMON2',      'offset': 96,  'dtype': 'uint16_be', 'unit': 'uA'},
    {'name': 'IMON3',      'offset': 102, 'dtype': 'uint16_be', 'unit': 'uA'},
    {'name': 'LONGITUDE',  'offset': 181, 'dtype': 'uint16_be', 'unit': 'degree'},
    {'name': 'LATITUDE',   'offset': 183, 'dtype': 'uint16_be', 'unit': 'degree'},
    # Star tracker quaternions omitted for brevity (same pattern)
])
hk_data = hk_decoder.decode(packets['HOUSEKEEPING'])

# ── unpacked_data_saver ──────────────────────────────────────────────
BulkIO.write(
    data={'EVENTS': event_data, 'SPECTRA': spec_data,
          'HOUSEKEEPING': hk_data},
    path=unpacked_output_path,
    format='fits'
)
```

### Stage 3: Event Reconstructor

```python
# ── ec_coef_loader ───────────────────────────────────────────────────
ec_coefficients = BulkIO.read(
    path=ec_coef_dir, format='json',
    extensions=['ec_coef_sci_ch0', 'ec_coef_sci_ch1',
                'ec_coef_sci_ch2', 'ec_coef_sci_ch3']
)
# Result: {channel: {'EC_low': [a,b,c], 'EC_high': [a,b,c]}}

# ── event_data_reader ────────────────────────────────────────────────
events = BulkIO.read(path=unpacked_fits_path, format='fits',
                     extensions=['EVENTS'])

# ── utc_refiner ──────────────────────────────────────────────────────
CRYSTAL_FREQ = 99998665  # Hz

utc_calibrator = Calibrator(
    func='linear',   # utc_accurate = utc + offset / freq
    coefficients={'scale': 1.0 / CRYSTAL_FREQ},  # applied to offset
    channel_field=None   # no per-channel variation
)
# Expressed as ElementWise:
utc_refine = ElementWise(
    func=lambda utc, ts_offset: utc + ts_offset / CRYSTAL_FREQ,
    input_fields=['UTC', 'TIMESTAMP_OFFSET'],
    output_field='UTC_ACCURATE'
)
events = utc_refine.apply(events)

# ── adc_calibrator ───────────────────────────────────────────────────
adc_cal = Calibrator(
    func='identity_with_mask',  # pass-through for ch 0-2, NaN for ch 3
    coefficients={0: 'passthrough', 1: 'passthrough',
                  2: 'passthrough', 3: 'nan'},
    channel_field='CHANNEL'
)
events['ADC_CALIBRATED'] = adc_cal.calibrate(
    events['ADC_VALUE'], events['CHANNEL']
)

# ── energy_converter ─────────────────────────────────────────────────
energy_cal = Calibrator(
    func='piecewise_polynomial',
    coefficients={
        ch: {
            'low':  {'poly': ec_coefficients[ch]['EC_low'],  'threshold': 50.2},
            'high': {'poly': ec_coefficients[ch]['EC_high']},
        }
        for ch in [0, 1, 2]
    },
    channel_field='CHANNEL'
)
events['ENERGY'] = energy_cal.calibrate(
    events['ADC_CALIBRATED'], events['CHANNEL']
)

# ── event_writer ─────────────────────────────────────────────────────
grouper = GroupBy(key_field='CHANNEL', key_values=[0, 1, 2, 3])
per_channel = grouper.partition(events)
# per_channel = {0: {...}, 1: {...}, 2: {...}, 3: {...}}

time_range = Aggregate(reducers={
    'utc_min': ('UTC_ACCURATE', 'min'),
    'utc_max': ('UTC_ACCURATE', 'max'),
}).compute(events)

# ── event_saver ──────────────────────────────────────────────────────
for ch, ch_data in per_channel.items():
    BulkIO.write(
        data=ch_data,
        path=events_output_path,
        format='fits',
        schema={'UTC': 'D', 'ENERGY': 'D', 'ADC_VALUE': 'I',
                'ADC_CALIBRATED': 'D'},
        extension_name=f'EVENTS{ch}'
    )
```

### Stage 4: File Formatter

```python
# ── evt_reader ───────────────────────────────────────────────────────
per_channel = {}
for ch in channels:
    per_channel[ch] = BulkIO.read(
        path=reconstructed_fits_path, format='fits',
        extensions=[f'EVENTS{ch}']
    )

# ── metadata_builder ─────────────────────────────────────────────────
time_agg = Aggregate(reducers={
    'utc_min': ('UTC', 'min'),
    'utc_max': ('UTC', 'max'),
})
# Aggregate across all channels
all_utc = np.concatenate([per_channel[ch]['UTC'] for ch in channels])
summary = time_agg.compute({'UTC': all_utc})

# Helper: convert Unix timestamp to ISO-T string
# (wraps astropy.time.Time or equivalent)
def unix_to_isot(unix_time):
    return Time(unix_time, format='unix', scale='utc').isot

metadata = {
    'MISSION': 'GRID', 'CUBESAT': 'GRID-GROUND',
    'DATE_OBS': unix_to_isot(summary['utc_min']),
    'DATE_END': unix_to_isot(summary['utc_max']),
    'DATE_REF': '2018-01-01T00:00:00.000',
}

# ── ebounds_builder ──────────────────────────────────────────────────
energy_edges = BulkIO.read(path=edges_path, format='npy')

ebounds_table = LookupTable(table=energy_edges, method='edges')
ebounds_data = {
    'Channel': range(1, len(energy_edges)),
    'E_MIN': energy_edges[:-1],
    'E_MAX': energy_edges[1:],
}

# ── gti_builder ──────────────────────────────────────────────────────
T_REF_UNIX = 1514764800.0  # 2018-01-01T00:00:00 in Unix seconds

gti_transform = ElementWise(
    func=lambda utc: utc - T_REF_UNIX,
    input_fields=['utc_value'],
    output_field='relative_time'
)
gti_data = {
    'START': summary['utc_min'] - T_REF_UNIX,
    'STOP':  summary['utc_max'] - T_REF_UNIX,
}

# ── events_formatter ─────────────────────────────────────────────────
pi_classifier = Classifier(bins=energy_edges)
evt_type_classifier = Classifier(
    rules=[
        (lambda pi, n_bins: pi <= 0,          0),  # below range
        (lambda pi, n_bins: pi >= n_bins + 1,  2),  # above range
    ],
    default=1  # within range
)

for ch in channels:
    ch_data = per_channel[ch]
    # Time relative to reference epoch
    ch_data['TIME'] = ElementWise(
        func=lambda utc: utc - T_REF_UNIX,
        input_fields=['UTC'],
        output_field='TIME'
    ).apply(ch_data)

    # Energy binning
    ch_data['PI'] = pi_classifier.classify(ch_data['ENERGY'])

    # Event type classification
    ch_data['EVT_TYPE'] = evt_type_classifier.classify(ch_data['PI'])

    # Constant dead time
    ch_data['DEAD_TIME'] = ElementWise(
        func=lambda _: 4,
        input_fields=['TIME'],
        output_field='DEAD_TIME'
    ).apply(ch_data)

# ── evt_writer ───────────────────────────────────────────────────────
BulkIO.write(
    data={'EBOUNDS': ebounds_data, 'GTI': gti_data,
          **{f'EVENTS{ch}': per_channel[ch] for ch in channels}},
    path=evt_output_path,
    format='fits',
    header=metadata
)
```

---

## 5. API–Node Mapping Summary

The table below maps every pipeline node to the pattern APIs it uses.

| Node | Primary API | Secondary API | Pattern Category |
|------|-------------|---------------|-----------------|
| `file_reader` | `BulkIO.read` | — | I/O |
| `lvds_unpacker` | `ProtocolParser` | `StreamScan` | Binary Protocol Parsing |
| `app_unpacker` | `ProtocolParser` | `StreamScan` | Binary Protocol Parsing |
| `tte_classifier` | `ProtocolParser` | `StreamScan` | Binary Protocol Parsing |
| `spec_classifier` | `ProtocolParser` | `StreamScan` | Binary Protocol Parsing |
| `hk_handler` | `ProtocolParser` | `StreamScan` | Binary Protocol Parsing |
| `packet_saver` | `BulkIO.write` | — | I/O |
| `packet_reader` | `BulkIO.read` | — | I/O |
| `event_unpacker` | `PacketDecoder` | `ElementWise` | Stateless Transformation |
| `spec_unpacker` | `PacketDecoder` | — | Stateless Transformation |
| `hk_unpacker` | `PacketDecoder` | — | Stateless Transformation |
| `unpacked_data_saver` | `BulkIO.write` | — | I/O |
| `ec_coef_loader` | `BulkIO.read` | — | Configuration Loading |
| `event_data_reader` | `BulkIO.read` | — | I/O |
| `utc_refiner` | `Calibrator` | `ElementWise` | Element-wise Calibration |
| `adc_calibrator` | `Calibrator` | — | Element-wise Calibration |
| `energy_converter` | `Calibrator` | `LookupTable` | Element-wise Calibration |
| `event_writer` | `GroupBy` | `Aggregate` | Grouping + Aggregation |
| `event_saver` | `BulkIO.write` | — | I/O |
| `evt_reader` | `BulkIO.read` | — | I/O |
| `metadata_builder` | `Aggregate` | — | Aggregation |
| `ebounds_builder` | `LookupTable` | — | Lookup Table Construction |
| `gti_builder` | `ElementWise` | `Aggregate` | Aggregation |
| `events_formatter` | `Classifier` | `ElementWise` | Classification / Binning |
| `evt_writer` | `BulkIO.write` | — | I/O |

---

## 6. Decoupling: Representation vs. Optimization

The diagram below illustrates how the pattern APIs create a clean separation
between the user-facing scientific representation and the framework's internal
optimization strategies.

```
┌─────────────────────────────────────────────────────────┐
│              User-Facing Representation                  │
│                                                         │
│  ProtocolParser(pattern, checksum, crc, filters)        │
│  PacketDecoder(field_spec)                              │
│  Calibrator(func, coefficients, channel_field)          │
│  Classifier(bins, rules)                                │
│  Aggregate(reducers)                                    │
│  GroupBy(key_field)                                     │
│  ElementWise(func, input_fields, output_field)          │
│  BulkIO.read / BulkIO.write                            │
│  LookupTable(table, method)                            │
│                                                         │
│  → Declarative: WHAT to compute                         │
├─────────────────────────────────────────────────────────┤
│              Framework Boundary                          │
├─────────────────────────────────────────────────────────┤
│              Optimization Layer                          │
│                                                         │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐  │
│  │  NumPy    │  │  Numba   │  │  Custom C++ Kernels  │  │
│  │vectorized │  │  JIT     │  │  (SIMD / OpenMP)     │  │
│  └──────────┘  └──────────┘  └──────────────────────┘  │
│  ┌──────────┐  ┌──────────┐  ┌──────────────────────┐  │
│  │  CUDA /  │  │ Async /  │  │  Distributed         │  │
│  │  GPU     │  │ Pipeline │  │  (MPI / Dask)        │  │
│  └──────────┘  └──────────┘  └──────────────────────┘  │
│                                                         │
│  → Implementation: HOW to execute                       │
└─────────────────────────────────────────────────────────┘
```

**Benefits of this decoupling:**

| Benefit | Description |
|---------|-------------|
| **Portability** | The same pipeline definition runs on a laptop (NumPy), workstation (Numba/OpenMP), or cluster (Dask/MPI) by switching the backend. |
| **Optimizability** | The framework can fuse adjacent `ElementWise` operations, batch `ProtocolParser` CRC checks, or overlap `BulkIO` with computation — all invisible to the user. |
| **Testability** | Each pattern API has a well-defined contract. Unit tests validate the *pattern*, not the *backend*. |
| **Readability** | Pipeline code reads as a sequence of scientific operations, not as nested loops with byte manipulation. |
| **Extensibility** | Adding a new detector type means writing new `ProtocolParser` configs and `PacketDecoder` field specs — no framework changes needed. |

---

## 7. Future Directions

1. **Automatic fusion**: Adjacent `ElementWise` nodes (e.g., `utc_refiner` →
   `adc_calibrator` → `energy_converter`) can be fused into a single vectorized
   pass by the framework, reducing memory traffic.

2. **Streaming execution**: `ProtocolParser` and `PacketDecoder` can operate in
   streaming mode on chunked I/O, enabling pipelines to process data larger than
   available memory.

3. **Backend plugins**: The pattern APIs define a stable interface for pluggable
   backends — a GPU backend for `Calibrator`, a FPGA backend for
   `ProtocolParser`, or a cloud backend for `BulkIO`.

4. **Schema inference**: `PacketDecoder` field specs can auto-generate FITS
   column definitions, eliminating redundant schema declarations in `BulkIO.write`.
