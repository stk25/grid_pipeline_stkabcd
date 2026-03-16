"GRID-11B 探测器"

from detectors_b import GRIDBDetectorNew

class GRID11BDetectorNew(GRIDBDetectorNew):
    "GRID-11B 探测器"
    def __init__(self):
        super().__init__(
            detector_name = 'GRID-11B',
            short_name = '11B',
            source_pattern = 'JL1PT02A03_*',
            gagg_channels = [0, 1, 2],
            output_path = './output'
        )
        
        
