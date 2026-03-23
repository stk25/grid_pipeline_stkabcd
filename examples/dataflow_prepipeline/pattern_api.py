"""
Pattern APIs for Scientific Data Processing
=============================================

This module implements the data access and analysis pattern APIs designed in
``docs/pattern_api_design.md``.  The goal is to **decouple the scientific
computation representation from underlying optimizations**: users express
*what* computation to perform, and the framework decides *how* to execute
it (vectorization, parallelization, GPU offload, etc.).

Data Access Pattern APIs
------------------------
- StreamScan      – Sequential stream scan (regex-based frame detection)
- ElementWise     – Independent per-element operation
- Aggregate       – Full-scan reduction (min, max, sum, …)
- GroupBy         – Key-based partitioning
- LookupTable     – Table-driven mapping (digitize, edges, polynomial)
- BulkIO          – File read / write (FITS, binary, JSON, npy)

Analysis Pattern APIs
---------------------
- ProtocolParser  – Binary protocol parsing with integrity checking
- PacketDecoder   – Fixed-layout binary decoding
- Calibrator      – Element-wise calibration with per-channel coefficients
- Classifier      – Binning and category assignment
"""

import os
import re
import struct
import json
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import numpy as np


# ============================================================================
# Data Access Pattern APIs
# ============================================================================

class StreamScan:
    """Scan a byte stream to find and extract frames matching a pattern.

    The framework may choose regex, SIMD, or hardware-accelerated scanning
    depending on the backend.
    """

    def __init__(self, frame_pattern: bytes, frame_size: int):
        """
        Args:
            frame_pattern: Byte pattern (regex with wildcards) marking a frame.
            frame_size: Expected size of each matched frame in bytes.
        """
        self.frame_pattern = frame_pattern
        self.frame_size = frame_size
        self._compiled = re.compile(frame_pattern, re.S)

    def find_all(self, data: bytes) -> List[bytes]:
        """Return all non-overlapping frame matches in *data*."""
        return re.findall(self._compiled, data)

    def find_iter(self, data: bytes):
        """Yield ``re.Match`` objects for each frame found in *data*."""
        return self._compiled.finditer(data)


class ElementWise:
    """Apply a function to each element (or row) of input arrays.

    The framework may auto-vectorize with NumPy, JIT-compile with Numba,
    or dispatch to GPU kernels.
    """

    def __init__(
        self,
        func: Callable,
        input_fields: List[str],
        output_field: str,
    ):
        """
        Args:
            func: Callable ``(*arrays) -> array``.  Pure, no side effects.
            input_fields: Column names consumed from the data dict.
            output_field: Column name produced.
        """
        self.func = func
        self.input_fields = input_fields
        self.output_field = output_field

    def apply(self, data: dict) -> dict:
        """Apply *func* element-wise and store the result in *data*."""
        inputs = [np.asarray(data[f]) for f in self.input_fields]
        data[self.output_field] = self.func(*inputs)
        return data


class Aggregate:
    """Reduce an array or set of arrays to summary values.

    The framework may use tree reduction, parallel prefix sums, or
    distributed reduce depending on data size.
    """

    _BUILTINS: Dict[str, Callable] = {
        'min': np.min,
        'max': np.max,
        'sum': np.sum,
        'mean': np.mean,
        'count': lambda a: len(np.asarray(a)),
    }

    def __init__(self, reducers: Dict[str, Tuple[str, Union[str, Callable]]]):
        """
        Args:
            reducers: ``{output_name: (input_field, reduce_func)}``.
                      *reduce_func* can be a callable or a string shorthand
                      (``'min'``, ``'max'``, ``'sum'``, ``'count'``,
                      ``'mean'``).
        """
        self.reducers = reducers

    def compute(self, data: dict) -> dict:
        """Compute all reductions and return a summary dict."""
        result: Dict[str, Any] = {}
        for name, (field, func) in self.reducers.items():
            if isinstance(func, str):
                func = self._BUILTINS[func]
            result[name] = func(np.asarray(data[field]))
        return result


class GroupBy:
    """Partition arrays by a key column.

    The framework may use hash partitioning, radix sort, or masked
    selection depending on cardinality.
    """

    def __init__(self, key_field: str, key_values: Optional[list] = None):
        """
        Args:
            key_field: Column name to group by.
            key_values: Explicit list of key values to expect.
        """
        self.key_field = key_field
        self.key_values = key_values

    def partition(self, data: dict) -> Dict[Any, dict]:
        """Return ``{key_value: subset_dict}`` for each distinct key."""
        keys = np.asarray(data[self.key_field])
        values = self.key_values if self.key_values is not None else sorted(np.unique(keys).tolist())
        result: Dict[Any, dict] = {}
        for k in values:
            mask = keys == k
            subset = {}
            for field, arr in data.items():
                subset[field] = np.asarray(arr)[mask]
            result[k] = subset
        return result


class LookupTable:
    """Map values through a pre-computed table or coefficient set.

    The framework may use interpolation tables, hash maps, or binary
    search depending on the table structure.
    """

    def __init__(self, table, method: str = 'digitize'):
        """
        Args:
            table: Array of bin edges, dict of coefficients, etc.
            method: ``'digitize'`` for binning, ``'edges'`` for edge-table
                    construction, ``'direct'`` for index lookup.
        """
        self.table = table
        self.method = method

    def lookup(self, values=None):
        """Map each value through the table."""
        if self.method == 'digitize':
            return np.digitize(np.asarray(values), self.table)
        if self.method == 'edges':
            edges = np.asarray(self.table)
            return {
                'Channel': np.arange(1, len(edges)),
                'E_MIN': edges[:-1],
                'E_MAX': edges[1:],
            }
        if self.method == 'direct':
            return np.asarray(self.table)[np.asarray(values)]
        raise ValueError(f"Unknown lookup method: {self.method}")


class BulkIO:
    """Read/write complete datasets between memory and storage.

    The framework may use memory-mapped I/O, async I/O, or distributed
    file systems depending on the backend.
    """

    @staticmethod
    def read(path: str, fmt: str = 'fits', extensions: Optional[list] = None) -> Any:
        """Read a file into a dict of arrays (or raw bytes).

        Args:
            path: File path.
            fmt: ``'fits'``, ``'binary'``, ``'json'``, ``'npy'``.
            extensions: For multi-extension formats, which extensions to read.
        """
        if fmt == 'binary':
            with open(path, 'rb') as fh:
                return fh.read()

        if fmt == 'npy':
            return np.load(path)

        if fmt == 'json':
            with open(path, 'r') as fh:
                return json.load(fh)

        if fmt == 'fits':
            from astropy.io import fits
            result: Dict[str, dict] = {}
            with fits.open(path) as hdul:
                target_exts = extensions or [
                    h.name for h in hdul if h.name != 'PRIMARY'
                ]
                for ext in target_exts:
                    hdu = hdul[ext]
                    cols = {}
                    if hdu.data is not None:
                        for col_name in hdu.data.columns.names:
                            cols[col_name] = np.array(hdu.data[col_name])
                    result[ext] = cols
            return result

        raise ValueError(f"Unsupported format: {fmt}")

    @staticmethod
    def write(
        data: dict,
        path: str,
        fmt: str = 'fits',
        schema: Optional[dict] = None,
        header=None,
    ) -> None:
        """Write a dict of arrays to a file.

        Args:
            data: ``{extension_name: {column_name: array}}``.
            path: Output file path.
            fmt: Target format (``'fits'``).
            schema: Column metadata ``{ext: {col: format_code}}``.
            header: Optional FITS header object.
        """
        if fmt != 'fits':
            raise ValueError(f"Unsupported write format: {fmt}")

        from astropy.io import fits

        all_hdus = [fits.PrimaryHDU()]
        for ext_name, columns in data.items():
            fits_columns = []
            for col_name, arr in columns.items():
                arr = np.asarray(arr)
                # Determine FITS format code
                col_fmt = None
                if schema and ext_name in schema and col_name in schema[ext_name]:
                    col_fmt = schema[ext_name][col_name]
                if col_fmt is None:
                    col_fmt = _numpy_to_fits_format(arr)
                fits_columns.append(
                    fits.Column(name=col_name, format=col_fmt, array=arr)
                )
            hdu = fits.BinTableHDU.from_columns(
                fits_columns, name=ext_name, header=header
            )
            all_hdus.append(hdu)

        os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
        fits.HDUList(all_hdus).writeto(path, overwrite=True)


def _numpy_to_fits_format(arr: np.ndarray) -> str:
    """Infer a FITS column format code from a numpy array dtype."""
    dt = arr.dtype
    if dt == np.float64:
        return 'D'
    if dt == np.float32:
        return 'E'
    if dt in (np.int32, np.int_):
        return 'J'
    if dt == np.int64:
        return 'K'
    if dt in (np.int16, np.uint16):
        return 'I'
    if dt == np.uint8:
        return 'B'
    return 'D'  # fallback


# ============================================================================
# Analysis Pattern APIs
# ============================================================================

class ProtocolParser:
    """Parse binary protocol frames with integrity checking.

    Composes ``StreamScan`` + validation into a single declarative unit.
    The framework may batch-validate checksums using SIMD or GPU.
    """

    def __init__(
        self,
        frame_pattern: bytes,
        frame_size: Optional[int] = None,
        header_spec: Optional[dict] = None,
        checksum: Optional[dict] = None,
        crc: Optional[dict] = None,
        filters: Optional[list] = None,
        payload_range: Optional[Union[tuple, Callable]] = None,
    ):
        """
        Args:
            frame_pattern: Byte pattern (regex) for frame detection.
            frame_size: Expected frame length.  ``None`` for variable-length.
            header_spec: Field extraction spec.
                Example::

                    {'utc': {'offset': 4, 'size': 4, 'endian': 'big'}}

            checksum: Checksum config.
                Example::

                    {'func': callable, 'data_range': (4, 2042),
                     'stored_offset': 2042, 'stored_size': 2}

            crc: CRC config (same structure as *checksum*).
            filters: Post-validation predicates ``[func(headers) -> bool]``.
            payload_range: ``(start, end)`` or ``callable(frame, headers)``
                           returning the payload bytes.
        """
        self.frame_pattern = frame_pattern
        self.frame_size = frame_size
        self.header_spec = header_spec or {}
        self.checksum = checksum
        self.crc = crc
        self.filters = filters or []
        self.payload_range = payload_range
        self._scanner = StreamScan(frame_pattern, frame_size or 0)

    # -- public API ----------------------------------------------------------

    def parse(self, raw_data: bytes) -> List[dict]:
        """Scan, validate, filter, and return valid frames.

        Returns:
            List of dicts, each containing ``'headers'`` (extracted fields),
            ``'frame'`` (raw bytes), and optionally ``'payload'`` bytes.
        """
        frames = self._scanner.find_all(raw_data)
        results: List[dict] = []
        for frame in frames:
            headers = self._extract_headers(frame)
            if not self._validate_integrity(frame, headers):
                continue
            if not all(f(headers) for f in self.filters):
                continue
            entry: Dict[str, Any] = {'headers': headers, 'frame': frame}
            if self.payload_range is not None:
                entry['payload'] = self._extract_payload(frame, headers)
            results.append(entry)
        return results

    def parse_batch(self, raw_data: bytes) -> List[dict]:
        """Optimised batch parse with vectorized CRC validation.

        Preferred when *crc* is set and many frames are expected.  Falls back
        to :meth:`parse` when CRC is not configured.
        """
        if self.crc is None:
            return self.parse(raw_data)

        frames = self._scanner.find_all(raw_data)
        if not frames:
            return []

        n = len(frames)
        crc_cfg = self.crc
        crc_func = crc_cfg['func']
        dr_start, dr_end = crc_cfg['data_range']
        st_off = crc_cfg['stored_offset']
        st_size = crc_cfg.get('stored_size', 2)

        # Batch CRC computation
        frame_data = np.array(
            [np.frombuffer(f[dr_start:dr_end], dtype=np.uint8) for f in frames]
        )
        computed_crc = crc_func(frame_data)

        stored_crc = np.array(
            [struct.unpack('>H', f[st_off:st_off + st_size])[0] for f in frames],
            dtype=np.uint16,
        )
        crc_valid = stored_crc == computed_crc

        # Extract header fields for all frames (for filtering)
        all_headers = [self._extract_headers(f) for f in frames]

        # Apply filters
        results: List[dict] = []
        for i in range(n):
            if not crc_valid[i]:
                continue
            if not all(f(all_headers[i]) for f in self.filters):
                continue
            entry: Dict[str, Any] = {'headers': all_headers[i], 'frame': frames[i]}
            if self.payload_range is not None:
                entry['payload'] = self._extract_payload(frames[i], all_headers[i])
            results.append(entry)
        return results

    def parse_variable(self, raw_data: bytes, length_spec: dict) -> List[dict]:
        """Parse variable-length frames using header-based length detection.

        Args:
            length_spec: ``{'header_field': str, 'total_len': callable}``
                where *total_len* maps the header field value to total frame
                length.
        """
        results: List[dict] = []
        for match in self._scanner.find_iter(raw_data):
            start_pos = match.start()
            headers = self._extract_headers_at(raw_data, start_pos)

            field_name = length_spec['header_field']
            total_len = length_spec['total_len'](headers[field_name])
            if start_pos + total_len > len(raw_data):
                continue

            frame = raw_data[start_pos:start_pos + total_len]
            headers = self._extract_headers(frame)

            if not self._validate_integrity(frame, headers):
                continue
            if not all(f(headers) for f in self.filters):
                continue

            entry: Dict[str, Any] = {'headers': headers, 'frame': frame}
            if self.payload_range is not None:
                entry['payload'] = self._extract_payload(frame, headers)
            results.append(entry)
        return results

    # -- internals -----------------------------------------------------------

    def _extract_headers(self, frame: bytes) -> dict:
        headers: Dict[str, Any] = {}
        for name, spec in self.header_spec.items():
            offset = spec['offset']
            size = spec.get('size', 1)
            endian = spec.get('endian', 'big')
            value = _read_int(frame, offset, size, endian)
            transform = spec.get('transform')
            if transform is not None:
                value = transform(value)
            headers[name] = value
        return headers

    def _extract_headers_at(self, data: bytes, start: int) -> dict:
        headers: Dict[str, Any] = {}
        for name, spec in self.header_spec.items():
            offset = start + spec['offset']
            size = spec.get('size', 1)
            endian = spec.get('endian', 'big')
            value = _read_int(data, offset, size, endian)
            transform = spec.get('transform')
            if transform is not None:
                value = transform(value)
            headers[name] = value
        return headers

    def _validate_integrity(self, frame: bytes, headers: dict) -> bool:
        if self.checksum is not None:
            cfg = self.checksum
            dr_start, dr_end = cfg['data_range']
            # Support negative offsets (relative to frame end)
            if dr_end < 0:
                dr_end = len(frame) + dr_end
            st_off = cfg['stored_offset']
            if st_off < 0:
                st_off = len(frame) + st_off
            st_size = cfg.get('stored_size', 2)

            stored = struct.unpack('>H', frame[st_off:st_off + st_size])[0]
            computed = cfg['func'](frame[dr_start:dr_end])
            if stored != computed:
                return False

        if self.crc is not None:
            cfg = self.crc
            dr_start, dr_end = cfg['data_range']
            st_off = cfg['stored_offset']
            st_size = cfg.get('stored_size', 2)

            stored = struct.unpack('>H', frame[st_off:st_off + st_size])[0]
            arr = np.frombuffer(frame[dr_start:dr_end], dtype=np.uint8).reshape(1, -1)
            computed = cfg['func'](arr)[0]
            if stored != computed:
                return False

        return True

    def _extract_payload(self, frame: bytes, headers: dict) -> bytes:
        if callable(self.payload_range):
            return self.payload_range(frame, headers)
        start, end = self.payload_range
        if callable(end):
            end = end(headers)
        return frame[start:end]


_STRUCT_FORMAT_MAP = {
    (1, 'big'): '>B', (2, 'big'): '>H', (4, 'big'): '>I', (8, 'big'): '>Q',
    (1, 'little'): '<B', (2, 'little'): '<H', (4, 'little'): '<I', (8, 'little'): '<Q',
}


def _read_int(data: bytes, offset: int, size: int, endian: str = 'big') -> int:
    """Read an integer from *data* at *offset* with given *size* and *endian*."""
    raw = data[offset:offset + size]
    fmt = _STRUCT_FORMAT_MAP.get((size, endian))
    if fmt is None:
        raise ValueError(f"Unsupported size/endian: {size}/{endian}")
    return struct.unpack(fmt, raw)[0]


class PacketDecoder:
    """Decode fixed-layout binary packets into structured arrays.

    Uses a declarative field specification.  The framework may use vectorized
    NumPy, ``struct``-based unpacking, or compiled decoders.
    """

    def __init__(self, field_spec: List[dict]):
        """
        Args:
            field_spec: List of field definitions.  Each dict may contain:

                - ``name`` (str) – output field name
                - ``offset`` (int) – byte offset within the packet (or event)
                - ``dtype`` (str) – ``'uint8'``, ``'uint16_be'``,
                  ``'uint32_be'``, ``'uint64_be'``, ``'int16_be'``
                - ``unit`` (str, optional) – physical unit
                - ``scope`` (str, optional) – ``'header'`` (default) or
                  ``'event'`` for repeated sub-structures
                - ``repeat`` (int, optional) – consecutive elements to read
                - ``reshape`` (tuple, optional) – reshape repeated elements
                - ``transform`` (callable, optional) – post-decode transform
                - ``event_offset`` (int) – start byte of event block
                - ``event_stride`` (int) – bytes between events
                                - ``event_count`` (int|str) – number of events per packet;
                                    can reference a decoded header field name
                - ``fits_format`` (str, optional) – FITS column format code
                - ``fits_unit`` (str, optional) – FITS column unit
        """
        self.field_spec = field_spec

    def decode(self, packets: list) -> dict:
        """Decode all *packets* and return a dict of arrays."""
        n_pkts = len(packets)
        if n_pkts == 0:
            return self._empty_result()

        # Stack all packets into a 2-D uint8 array
        all_data = np.array(
            [np.frombuffer(pkt, dtype=np.uint8) for pkt in packets]
        )  # shape: (n_pkts, pkt_size)

        # Resolve packet-level event counts if event-scope fields exist.
        event_counts = None
        first_event_spec = next(
            (spec for spec in self.field_spec if spec.get('scope') == 'event'),
            None,
        )
        if first_event_spec is not None:
            event_count_spec = first_event_spec['event_count']
            if isinstance(event_count_spec, str):
                count_field = next(
                    (s for s in self.field_spec if s['name'] == event_count_spec and s.get('scope', 'header') != 'event'),
                    None,
                )
                if count_field is None:
                    raise ValueError(f"event_count references unknown header field: {event_count_spec}")
                count_values = _read_scalar_be(
                    all_data,
                    count_field['offset'],
                    count_field.get('dtype', 'uint8'),
                )
                if count_field.get('transform') is not None:
                    count_values = count_field['transform'](count_values)
                event_counts = np.asarray(count_values, dtype=np.int64)
            else:
                event_counts = np.full(n_pkts, int(event_count_spec), dtype=np.int64)
            event_counts = np.maximum(event_counts, 0)

        result: Dict[str, np.ndarray] = {}

        for spec in self.field_spec:
            name = spec['name']
            offset = spec['offset']
            dtype = spec.get('dtype', 'uint8')
            repeat = spec.get('repeat', 1)
            scope = spec.get('scope', 'header')
            transform = spec.get('transform')

            if scope == 'event':
                if event_counts is None:
                    raise ValueError(f"event field {name} requires event_count")
                values = _decode_event_field(all_data, spec, event_counts)
                if transform is not None:
                    values = transform(values)
                result[name] = values

            elif repeat > 1:
                # Read consecutive elements (e.g., spectra)
                byte_size = _dtype_byte_size(dtype)
                offsets = offset + byte_size * np.arange(repeat)
                values = _read_array_be(all_data, offsets, dtype)
                # shape: (n_pkts, repeat)
                reshape = spec.get('reshape')
                if reshape is not None:
                    values = values.reshape(n_pkts, *reshape)
                if transform is not None:
                    values = transform(values)
                result[name] = values

            else:
                # Read single header field
                values = _read_scalar_be(all_data, offset, dtype)
                # shape: (n_pkts,)
                if transform is not None:
                    values = transform(values)
                if event_counts is not None:
                    # Broadcast packet headers to per-event rows.
                    values = np.repeat(values, event_counts)
                result[name] = values

        return result

    def _empty_result(self) -> dict:
        result: Dict[str, Any] = {}
        for spec in self.field_spec:
            result[spec['name']] = np.array([], dtype=_dtype_to_numpy(spec.get('dtype', 'uint8')))
        return result


def _dtype_byte_size(dtype: str) -> int:
    """Return byte width for a dtype string."""
    if dtype in ('uint8', 'int8'):
        return 1
    if dtype in ('uint16_be', 'int16_be'):
        return 2
    if dtype in ('uint32_be', 'int32_be'):
        return 4
    if dtype in ('uint64_be', 'int64_be'):
        return 8
    raise ValueError(f"Unknown dtype: {dtype}")


def _dtype_to_numpy(dtype: str) -> np.dtype:
    """Convert a dtype string to a numpy dtype."""
    mapping = {
        'uint8': np.uint8, 'int8': np.int8,
        'uint16_be': np.uint16, 'int16_be': np.int16,
        'uint32_be': np.uint32, 'int32_be': np.int32,
        'uint64_be': np.uint64, 'int64_be': np.int64,
    }
    return mapping.get(dtype, np.float64)


def _read_scalar_be(all_data: np.ndarray, offset: int, dtype: str) -> np.ndarray:
    """Read a big-endian scalar from all packets at *offset*."""
    if dtype == 'uint8':
        return all_data[:, offset].astype(np.uint8)

    if dtype == 'uint16_be':
        return (all_data[:, offset].astype(np.uint16) << 8 |
                all_data[:, offset + 1].astype(np.uint16))

    if dtype == 'int16_be':
        raw = (all_data[:, offset].astype(np.uint16) << 8 |
               all_data[:, offset + 1].astype(np.uint16))
        result = raw.astype(np.int32)
        mask = result >= (1 << 15)
        result[mask] -= (1 << 16)
        return result

    if dtype == 'uint32_be':
        return (all_data[:, offset].astype(np.uint32) << 24 |
                all_data[:, offset + 1].astype(np.uint32) << 16 |
                all_data[:, offset + 2].astype(np.uint32) << 8 |
                all_data[:, offset + 3].astype(np.uint32))

    if dtype == 'uint64_be':
        result = np.zeros(all_data.shape[0], dtype=np.uint64)
        for b in range(8):
            result |= all_data[:, offset + b].astype(np.uint64) << (56 - 8 * b)
        return result

    raise ValueError(f"Unsupported scalar dtype: {dtype}")


def _read_array_be(all_data: np.ndarray, offsets: np.ndarray, dtype: str) -> np.ndarray:
    """Read big-endian values from all packets at multiple *offsets*.

    Returns:
        Array of shape ``(n_pkts, len(offsets))``.
    """
    if dtype == 'uint8':
        return all_data[:, offsets].astype(np.uint8)

    if dtype in ('uint16_be', 'int16_be'):
        raw = (all_data[:, offsets].astype(np.uint16) << 8 |
               all_data[:, offsets + 1].astype(np.uint16))
        if dtype == 'int16_be':
            result = raw.astype(np.int32)
            mask = result >= (1 << 15)
            result[mask] -= (1 << 16)
            return result
        return raw

    if dtype == 'uint32_be':
        return (all_data[:, offsets].astype(np.uint32) << 24 |
                all_data[:, offsets + 1].astype(np.uint32) << 16 |
                all_data[:, offsets + 2].astype(np.uint32) << 8 |
                all_data[:, offsets + 3].astype(np.uint32))

    if dtype == 'uint64_be':
        result = np.zeros((all_data.shape[0], len(offsets)), dtype=np.uint64)
        for b in range(8):
            result |= all_data[:, offsets + b].astype(np.uint64) << (56 - 8 * b)
        return result

    raise ValueError(f"Unsupported array dtype: {dtype}")


def _decode_event_field(
    all_data: np.ndarray,
    spec: dict,
    event_counts: np.ndarray,
) -> np.ndarray:
    """Decode one event-scope field supporting variable events per packet."""
    ev_offset = int(spec['event_offset'])
    ev_stride = int(spec['event_stride'])
    offset = int(spec['offset'])
    dtype = spec.get('dtype', 'uint8')

    chunks: List[np.ndarray] = []
    for pkt_idx, ev_count in enumerate(event_counts.astype(np.int64)):
        if ev_count <= 0:
            continue
        offsets = ev_offset + ev_stride * np.arange(int(ev_count), dtype=np.int64) + offset
        packet_data = all_data[pkt_idx:pkt_idx + 1, :]
        values = _read_array_be(packet_data, offsets, dtype).ravel()
        chunks.append(values)

    if not chunks:
        return np.array([], dtype=_dtype_to_numpy(dtype))
    return np.concatenate(chunks)


class Calibrator:
    """Apply calibration functions per element with channel-specific coefficients.

    Composes ``ElementWise`` + ``LookupTable`` into a calibration-specific API.
    """

    def __init__(
        self,
        func: Union[str, Callable],
        coefficients: Optional[dict] = None,
        channel_field: Optional[str] = 'CHANNEL',
    ):
        """
        Args:
            func: Calibration function name or callable.
                Supported names: ``'identity_with_mask'``,
                ``'piecewise_polynomial'``, ``'linear'``.
            coefficients: Per-channel coefficients.
            channel_field: Name of the channel field.
        """
        self.func = func
        self.coefficients = coefficients or {}
        self.channel_field = channel_field

    def calibrate(self, values, channels=None) -> np.ndarray:
        """Apply calibration element-wise.

        Args:
            values: Array of raw values.
            channels: Array of channel identifiers (same length as *values*).

        Returns:
            Array of calibrated values.
        """
        values = np.asarray(values, dtype=np.float64)

        if self.func == 'identity_with_mask':
            return self._identity_with_mask(values, channels)

        if self.func == 'piecewise_polynomial':
            return self._piecewise_polynomial(values, channels)

        if self.func == 'linear':
            return self._linear(values)

        if callable(self.func):
            if channels is not None:
                return self.func(values, channels, self.coefficients)
            return self.func(values, self.coefficients)

        raise ValueError(f"Unknown calibration function: {self.func}")

    def _identity_with_mask(self, values, channels) -> np.ndarray:
        result = values.copy()
        channels = np.asarray(channels)
        for ch, action in self.coefficients.items():
            mask = channels == ch
            if action == 'nan':
                result[mask] = np.nan
            # 'passthrough' — no change needed
        return result

    def _piecewise_polynomial(self, values, channels) -> np.ndarray:
        result = np.full(len(values), np.nan)
        channels = np.asarray(channels)
        for ch, spec in self.coefficients.items():
            mask = channels == ch
            if not np.any(mask):
                continue
            v = values[mask]
            v_sq = v ** 2

            low_spec = spec['low']
            a_l, b_l, c_l = low_spec['poly']
            energy_low = a_l * v_sq + b_l * v + c_l
            threshold = low_spec.get('threshold', np.inf)

            high_spec = spec.get('high')
            if high_spec is not None:
                a_h, b_h, c_h = high_spec['poly']
                energy_high = a_h * v_sq + b_h * v + c_h
                result[mask] = np.where(energy_low <= threshold, energy_low, energy_high)
            else:
                result[mask] = energy_low
        return result

    def _linear(self, values) -> np.ndarray:
        scale = self.coefficients.get('scale', 1.0)
        offset = self.coefficients.get('offset', 0.0)
        return values * scale + offset


class Classifier:
    """Bin or categorize elements based on value ranges or rules.

    The framework may use ``np.digitize``, binary search, or hash-based
    dispatch.
    """

    def __init__(
        self,
        bins: Optional[np.ndarray] = None,
        rules: Optional[List[tuple]] = None,
        default: int = 0,
        n_bins: Optional[int] = None,
    ):
        """
        Args:
            bins: Array of bin edges for digitization.
            rules: ``[(condition_func, label), …]`` for rule-based
                   classification.
            default: Default category for unmatched values.
            n_bins: Number of bins (derived from *bins* if not given).
        """
        self.bins = bins
        self.rules = rules or []
        self.default = default
        self.n_bins = n_bins or (len(bins) - 1 if bins is not None else 0)

    def classify(self, values) -> np.ndarray:
        """Assign each value to a bin index or category label."""
        values = np.asarray(values)
        if self.bins is not None:
            result = np.digitize(values, self.bins)
            return result

        # Rule-based classification
        result = np.full(len(values), self.default)
        for cond, label in self.rules:
            mask = cond(values)
            result[mask] = label
        return result

    def clamp_and_classify_events(self, pi_values) -> Tuple[np.ndarray, np.ndarray]:
        """Classify and clamp PI values for event formatting.

        Returns:
            ``(clamped_pi, event_type)`` arrays.
        """
        pi = np.asarray(pi_values).copy()
        n_bins = self.n_bins
        below = pi <= 0
        above = pi >= n_bins + 1
        evt_type = np.ones(len(pi), dtype=np.float64)
        evt_type[below] = 0
        evt_type[above] = 2
        pi[below] = 1
        pi[above] = n_bins
        return pi, evt_type
