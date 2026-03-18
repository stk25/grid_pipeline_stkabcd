"工作流"

from utils import PipelineConfig
from detectors_b import GRIDBDetectorNew

import grid_pipeline as gp

class Workflow():
    "天格计划 pipeline 的 workflow"
    def __init__(self, config: PipelineConfig, detector: GRIDBDetectorNew, name: str):
        self.config = config
        self.detector = detector
        # 初始化 workflow
        self.workflow = gp.Workflow(name)
        wf_config = gp.WorkflowConfig()
        wf_config.execution_mode = "sequential"
        wf_config.metrics_enabled = True
        self.workflow.configure(wf_config)

    def build(self, nodes: list):
        "构建 workflow"
        for node in nodes:
            self.workflow.add_node(node)
        for src, dst in zip(nodes[:-1], nodes[1:]):
            self.workflow.connect(src.name, dst.name, gp.EdgeMode.STREAM)
