"""
Tests for GRID Pipeline Python bindings.
"""

import pytest
import sys
import os

# Add the build directory to the path for testing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'grid_pipeline'))


class TestDataBatch:
    """Tests for DataBatch class."""
    
    def test_default_construction(self):
        import grid_pipeline as gp
        batch = gp.DataBatch()
        assert batch.id == 0
        assert batch.empty
        assert batch.size == 0
        assert len(batch) == 0
    
    def test_construction_with_data(self):
        import grid_pipeline as gp
        data = [1.0, 2.0, 3.0, 4.0, 5.0]
        batch = gp.DataBatch(42, data)
        
        assert batch.id == 42
        assert not batch.empty
        assert batch.size == 5
        assert len(batch) == 5
        assert list(batch.data) == data
    
    def test_set_data(self):
        import grid_pipeline as gp
        batch = gp.DataBatch()
        data = [10.0, 20.0]
        batch.set_data(data)
        
        assert batch.size == 2
        assert batch.data[0] == 10.0
        assert batch.data[1] == 20.0
    
    def test_repr(self):
        import grid_pipeline as gp
        batch = gp.DataBatch(5, [1.0, 2.0])
        assert "DataBatch" in repr(batch)
        assert "id=5" in repr(batch)
        assert "size=2" in repr(batch)


class TestEnums:
    """Tests for enum types."""
    
    def test_edge_mode(self):
        import grid_pipeline as gp
        assert gp.EdgeMode.SYNC is not None
        assert gp.EdgeMode.ASYNC is not None
        assert gp.EdgeMode.BATCH is not None
        assert gp.EdgeMode.STREAM is not None
        assert gp.EdgeMode.BROADCAST is not None
    
    def test_workflow_state(self):
        import grid_pipeline as gp
        assert gp.WorkflowState.CREATED is not None
        assert gp.WorkflowState.COMPILED is not None
        assert gp.WorkflowState.RUNNING is not None
        assert gp.WorkflowState.PAUSED is not None
        assert gp.WorkflowState.STOPPED is not None
        assert gp.WorkflowState.FAILED is not None
    
    def test_backend_type(self):
        import grid_pipeline as gp
        assert gp.BackendType.CPU is not None
        assert gp.BackendType.GPU is not None
        assert gp.BackendType.DISTRIBUTED is not None
    
    def test_metric_type(self):
        import grid_pipeline as gp
        assert gp.MetricType.COUNTER is not None
        assert gp.MetricType.GAUGE is not None
        assert gp.MetricType.HISTOGRAM is not None
        assert gp.MetricType.TIMER is not None
    
    def test_alert_severity(self):
        import grid_pipeline as gp
        assert gp.AlertSeverity.INFO is not None
        assert gp.AlertSeverity.WARNING is not None
        assert gp.AlertSeverity.ERROR is not None
        assert gp.AlertSeverity.CRITICAL is not None


class TestLoadNode:
    """Tests for LoadNode class."""
    
    def test_construction(self):
        import grid_pipeline as gp
        node = gp.LoadNode("test_source", "file", "/path/to/data")
        
        assert node.name == "test_source"
        assert node.source_type == "file"
        assert node.path_pattern == "/path/to/data"
    
    def test_read_generates_data(self):
        import grid_pipeline as gp
        node = gp.LoadNode("test_source", "file")
        node.open()
        
        batch = node.read()
        assert not batch.empty
        assert batch.size > 0
    
    def test_open_close(self):
        import grid_pipeline as gp
        node = gp.LoadNode("test_source", "file")
        
        # Should not raise
        node.open()
        node.close()


class TestProcessNode:
    """Tests for ProcessNode class."""
    
    def test_construction(self):
        import grid_pipeline as gp
        
        def process_func(batch):
            return batch
        
        node = gp.ProcessNode("test_process", process_func, 500)
        
        assert node.name == "test_process"
        assert node.batch_size == 500
    
    def test_process_applies_function(self):
        import grid_pipeline as gp
        
        # Double all values
        def double_func(batch):
            data = [v * 2.0 for v in batch.data]
            return gp.DataBatch(batch.id, data)
        
        node = gp.ProcessNode("doubler", double_func)
        
        input_data = [1.0, 2.0, 3.0]
        input_batch = gp.DataBatch(0, input_data)
        output = node.process(input_batch)
        
        assert output.data[0] == 2.0
        assert output.data[1] == 4.0
        assert output.data[2] == 6.0


class TestFilterNode:
    """Tests for FilterNode class."""
    
    def test_construction(self):
        import grid_pipeline as gp
        
        def filter_func(batch):
            return True
        
        node = gp.FilterNode("test_filter", filter_func)
        assert node.name == "test_filter"
    
    def test_filter_accepts(self):
        import grid_pipeline as gp
        
        # Accept batches with positive average
        def positive_filter(batch):
            if batch.empty:
                return False
            return sum(batch.data) / batch.size > 0
        
        node = gp.FilterNode("positive_filter", positive_filter)
        
        positive_data = [1.0, 2.0, 3.0]
        input_batch = gp.DataBatch(0, positive_data)
        output = node.process(input_batch)
        
        assert not output.empty
        assert list(output.data) == positive_data
    
    def test_filter_rejects(self):
        import grid_pipeline as gp
        
        # Accept only large batches
        def large_filter(batch):
            return batch.size > 100
        
        node = gp.FilterNode("large_filter", large_filter)
        
        small_data = [1.0, 2.0]
        input_batch = gp.DataBatch(0, small_data)
        output = node.process(input_batch)
        
        assert output.empty


class TestExportNode:
    """Tests for ExportNode class."""
    
    def test_construction(self):
        import grid_pipeline as gp
        node = gp.ExportNode("test_sink", "file", "/output/result.dat")
        
        assert node.name == "test_sink"
        assert node.sink_type == "file"
        assert node.output_path == "/output/result.dat"
    
    def test_write_and_flush(self):
        import grid_pipeline as gp
        node = gp.ExportNode("test_sink", "memory")
        
        data = [1.0, 2.0, 3.0]
        batch = gp.DataBatch(0, data)
        
        # Should not raise
        node.write(batch)
        node.flush()
    
    def test_process_returns_data(self):
        import grid_pipeline as gp
        node = gp.ExportNode("test_sink", "memory")
        
        data = [1.0, 2.0, 3.0]
        input_batch = gp.DataBatch(0, data)
        output = node.process(input_batch)
        
        assert list(output.data) == data


class TestEdge:
    """Tests for Edge and EdgeConfig classes."""
    
    def test_edge_config_defaults(self):
        import grid_pipeline as gp
        config = gp.EdgeConfig()
        
        assert config.batch_size == 1000
        assert config.buffer_max_size == 10000
        assert config.timeout_ms == 30000
        assert config.retry_count == 3
        assert 0 < config.backpressure_threshold <= 1.0
    
    def test_edge_config_modification(self):
        import grid_pipeline as gp
        config = gp.EdgeConfig()
        config.batch_size = 500
        config.buffer_max_size = 5000
        
        assert config.batch_size == 500
        assert config.buffer_max_size == 5000
    
    def test_edge_creation(self):
        import grid_pipeline as gp
        source = gp.LoadNode("source", "file")
        target = gp.ExportNode("target", "memory")
        
        edge = gp.Edge("edge1", source, target, gp.EdgeMode.SYNC)
        
        assert edge.id == "edge1"
        assert edge.source_node.name == "source"
        assert edge.target_node.name == "target"
        assert edge.mode == gp.EdgeMode.SYNC


class TestWorkflow:
    """Tests for Workflow class."""
    
    def test_workflow_creation(self):
        import grid_pipeline as gp
        workflow = gp.Workflow("test-workflow")
        
        assert workflow.name == "test-workflow"
        assert workflow.state == gp.WorkflowState.CREATED
    
    def test_add_and_get_node(self):
        import grid_pipeline as gp
        workflow = gp.Workflow("test")
        
        source = gp.LoadNode("source", "file")
        workflow.add_node(source)
        
        retrieved = workflow.get_node("source")
        assert retrieved is not None
        assert retrieved.name == "source"
    
    def test_connect_nodes(self):
        import grid_pipeline as gp
        workflow = gp.Workflow("test")
        
        source = gp.LoadNode("source", "file")
        sink = gp.ExportNode("sink", "memory")
        
        workflow.add_node(source)
        workflow.add_node(sink)
        
        edge = workflow.connect("source", "sink", gp.EdgeMode.SYNC)
        
        assert edge is not None
        assert len(workflow.edges) == 1
    
    def test_workflow_validation(self):
        import grid_pipeline as gp
        workflow = gp.Workflow("test")
        
        source = gp.LoadNode("source", "file")
        sink = gp.ExportNode("sink", "memory")
        
        workflow.add_node(source)
        workflow.add_node(sink)
        workflow.connect("source", "sink")
        
        result = workflow.validate()
        assert result.valid
    
    def test_workflow_compile(self):
        import grid_pipeline as gp
        workflow = gp.Workflow("test")
        
        source = gp.LoadNode("source", "file")
        sink = gp.ExportNode("sink", "memory")
        
        workflow.add_node(source)
        workflow.add_node(sink)
        workflow.connect("source", "sink")
        
        plan = workflow.compile()
        assert plan.num_stages > 0


class TestExecutor:
    """Tests for Executor classes."""
    
    def test_pipeline_executor_creation(self):
        import grid_pipeline as gp
        executor = gp.PipelineExecutor(chunk_size=5000, max_in_flight=2)
        
        assert executor.chunk_size == 5000
        assert executor.max_in_flight == 2
        assert executor.name == "PipelineExecutor"
    
    def test_pipeline_executor_create_chunks(self):
        import grid_pipeline as gp
        executor = gp.PipelineExecutor(chunk_size=3, max_in_flight=2)
        
        data = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
        chunks = executor.create_chunks(data)
        
        assert len(chunks) == 3  # ceil(7/3) = 3 chunks
        assert chunks[0].size == 3
        assert chunks[1].size == 3
        assert chunks[2].size == 1
    
    def test_producer_consumer_executor_creation(self):
        import grid_pipeline as gp
        executor = gp.ProducerConsumerExecutor(buffer_size=500, num_consumers=2)
        
        assert executor.buffer_size == 500
        assert executor.num_consumers == 2
        assert executor.name == "ProducerConsumerExecutor"
    
    def test_step_by_step_executor_creation(self):
        import grid_pipeline as gp
        executor = gp.StepByStepExecutor()
        
        assert executor.name == "StepByStepExecutor"


class TestCheckpoint:
    """Tests for Checkpoint classes."""
    
    def test_checkpoint_config_defaults(self):
        import grid_pipeline as gp
        config = gp.CheckpointConfig()
        
        assert config.checkpoint_dir == "./checkpoints"
        assert config.interval_ms == 60000
        assert config.max_checkpoints == 5
        assert config.enabled is True
    
    def test_checkpoint_config_fluent(self):
        import grid_pipeline as gp
        config = gp.CheckpointConfig()
        config.set_checkpoint_dir("/tmp/cp").set_interval(30000).set_enabled(True)
        
        assert config.checkpoint_dir == "/tmp/cp"
        assert config.interval_ms == 30000
    
    def test_checkpoint_manager_creation(self):
        import grid_pipeline as gp
        config = gp.CheckpointConfig()
        manager = gp.CheckpointManager(config)
        
        assert manager.get_checkpoint_count() == 0
        assert len(manager.get_checkpoints()) == 0


class TestMonitor:
    """Tests for Monitor class."""
    
    def test_monitor_creation(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        assert not monitor.is_running()
        assert monitor.get_total_processed() == 0
        assert monitor.get_total_errors() == 0
    
    def test_monitor_start_stop(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.start()
        assert monitor.is_running()
        
        monitor.stop()
        assert not monitor.is_running()
    
    def test_monitor_record_metric(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.record_metric("test_metric", 42.0, gp.MetricType.GAUGE)
        assert monitor.get_metric("test_metric") == 42.0
    
    def test_monitor_increment_counter(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.increment_counter("test_counter")
        monitor.increment_counter("test_counter", 5)
        assert monitor.get_metric("test_counter") == 6.0
    
    def test_monitor_record_item_processed(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.record_item_processed()
        monitor.record_item_processed()
        assert monitor.get_total_processed() == 2
    
    def test_monitor_record_error(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.record_error("test_error")
        assert monitor.get_total_errors() == 1
    
    def test_monitor_alerts(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.trigger_alert("test", "Test alert", gp.AlertSeverity.WARNING)
        alerts = monitor.get_alerts()
        
        assert len(alerts) == 1
        assert alerts[0].name == "test"
        assert alerts[0].severity == gp.AlertSeverity.WARNING
    
    def test_monitor_stats(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.start()
        monitor.record_item_processed()
        monitor.record_latency(10.5)
        
        stats = monitor.get_stats()
        assert stats.total_items_processed == 1
        assert stats.avg_latency_ms == 10.5
    
    def test_monitor_reset(self):
        import grid_pipeline as gp
        monitor = gp.Monitor()
        
        monitor.record_item_processed()
        monitor.record_error("test_error")
        monitor.reset()
        
        assert monitor.get_total_processed() == 0
        assert monitor.get_total_errors() == 0


class TestWorkflowResult:
    """Tests for WorkflowResult and ValidationResult."""
    
    def test_validation_result_bool(self):
        import grid_pipeline as gp
        result = gp.ValidationResult()
        result.valid = True
        
        assert bool(result) is True
        
        result.valid = False
        assert bool(result) is False
    
    def test_workflow_result_bool(self):
        import grid_pipeline as gp
        result = gp.WorkflowResult()
        result.success = True
        
        assert bool(result) is True
        
        result.success = False
        assert bool(result) is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
