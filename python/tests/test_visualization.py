"""
Tests for workflow visualization functionality.
"""

import pytest
import sys
import os
import tempfile
import shutil

# Add the build directory to the path for testing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'grid_pipeline'))

import grid_pipeline as gp


# Check if graphviz is available
try:
    import graphviz
    GRAPHVIZ_AVAILABLE = True
except ImportError:
    GRAPHVIZ_AVAILABLE = False


@pytest.fixture
def simple_workflow():
    """Create a simple workflow for testing."""
    workflow = gp.Workflow("test-workflow")
    
    source = gp.LoadNode("source", "file", "input.dat")
    processor = gp.ProcessNode("processor", lambda batch: batch)
    sink = gp.ExportNode("sink", "file", "output.dat")
    
    workflow.add_node(source)
    workflow.add_node(processor)
    workflow.add_node(sink)
    
    workflow.connect("source", "processor", gp.EdgeMode.SYNC)
    workflow.connect("processor", "sink", gp.EdgeMode.ASYNC)
    
    return workflow


@pytest.fixture
def complex_workflow():
    """Create a complex workflow with multiple node types and edge modes."""
    workflow = gp.Workflow("complex-workflow")
    
    # Create nodes
    source = gp.LoadNode("data_source", "file", "input.dat")
    processor1 = gp.ProcessNode("processor1", lambda batch: batch)
    processor2 = gp.ProcessNode("processor2", lambda batch: batch)
    filter_node = gp.FilterNode("filter", lambda batch: True)
    sink1 = gp.ExportNode("sink1", "file", "output1.dat")
    sink2 = gp.ExportNode("sink2", "file", "output2.dat")
    
    # Add nodes
    workflow.add_node(source)
    workflow.add_node(processor1)
    workflow.add_node(processor2)
    workflow.add_node(filter_node)
    workflow.add_node(sink1)
    workflow.add_node(sink2)
    
    # Connect with different edge modes
    workflow.connect("data_source", "processor1", gp.EdgeMode.SYNC)
    workflow.connect("processor1", "processor2", gp.EdgeMode.ASYNC)
    workflow.connect("processor2", "filter", gp.EdgeMode.STREAM)
    workflow.connect("filter", "sink1", gp.EdgeMode.BATCH)
    workflow.connect("filter", "sink2", gp.EdgeMode.BROADCAST)
    
    return workflow


class TestVisualizationModule:
    """Tests for the visualization module functions."""
    
    def test_module_imports(self):
        """Test that visualization module can be imported."""
        from grid_pipeline import visualization
        assert visualization is not None
    
    def test_visualization_error_exception(self):
        """Test that VisualizationError is properly defined."""
        from grid_pipeline import VisualizationError
        assert issubclass(VisualizationError, Exception)
    
    def test_workflow_to_dot_basic(self, simple_workflow):
        """Test converting a workflow to DOT format."""
        dot_source = gp.workflow_to_dot(simple_workflow)
        
        # Check that DOT format contains expected elements
        assert "digraph Workflow" in dot_source
        assert "test-workflow" in dot_source
        assert "source" in dot_source
        assert "processor" in dot_source
        assert "sink" in dot_source
        assert "->" in dot_source  # Has edges
    
    def test_workflow_to_dot_complex(self, complex_workflow):
        """Test converting a complex workflow to DOT format."""
        dot_source = gp.workflow_to_dot(complex_workflow)
        
        # Check all nodes are present
        assert "data_source" in dot_source
        assert "processor1" in dot_source
        assert "processor2" in dot_source
        assert "filter" in dot_source
        assert "sink1" in dot_source
        assert "sink2" in dot_source
        
        # Check edge modes are labeled
        assert "SYNC" in dot_source
        assert "ASYNC" in dot_source
        assert "STREAM" in dot_source
        assert "BATCH" in dot_source
        assert "BROADCAST" in dot_source
    
    def test_workflow_to_dot_node_types(self, complex_workflow):
        """Test that different node types are properly represented."""
        dot_source = gp.workflow_to_dot(complex_workflow)
        
        # Check node type labels
        assert "LoadNode" in dot_source
        assert "ProcessNode" in dot_source
        assert "FilterNode" in dot_source
        assert "ExportNode" in dot_source
    
    def test_workflow_to_dot_custom_attributes(self, simple_workflow):
        """Test workflow_to_dot with custom graph attributes."""
        custom_attrs = {
            "rankdir": "TB",  # Top to bottom
            "dpi": "150",
            "bgcolor": "lightgray"
        }
        
        dot_source = gp.workflow_to_dot(simple_workflow, graph_attrs=custom_attrs)
        
        assert 'rankdir="TB"' in dot_source
        assert 'dpi="150"' in dot_source
        assert 'bgcolor="lightgray"' in dot_source
    
    def test_save_dot(self, simple_workflow):
        """Test saving workflow as DOT file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test.dot")
            
            result_path = gp.save_dot(simple_workflow, output_path)
            
            assert result_path == output_path
            assert os.path.exists(output_path)
            
            # Check file content
            with open(output_path, 'r') as f:
                content = f.read()
                assert "digraph Workflow" in content
                assert "test-workflow" in content


class TestWorkflowVisualizationMethods:
    """Tests for visualization methods added to Workflow class."""
    
    def test_workflow_has_visualize_method(self, simple_workflow):
        """Test that Workflow instances have visualize method."""
        assert hasattr(simple_workflow, 'visualize')
        assert callable(simple_workflow.visualize)
    
    def test_workflow_has_save_dot_method(self, simple_workflow):
        """Test that Workflow instances have save_dot method."""
        assert hasattr(simple_workflow, 'save_dot')
        assert callable(simple_workflow.save_dot)
    
    def test_workflow_has_to_dot_method(self, simple_workflow):
        """Test that Workflow instances have to_dot method."""
        assert hasattr(simple_workflow, 'to_dot')
        assert callable(simple_workflow.to_dot)
    
    def test_workflow_to_dot_method(self, simple_workflow):
        """Test Workflow.to_dot() method."""
        dot_source = simple_workflow.to_dot()
        
        assert isinstance(dot_source, str)
        assert "digraph Workflow" in dot_source
        assert "test-workflow" in dot_source
    
    def test_workflow_save_dot_method(self, simple_workflow):
        """Test Workflow.save_dot() method."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "workflow.dot")
            
            result_path = simple_workflow.save_dot(output_path)
            
            assert result_path == output_path
            assert os.path.exists(output_path)
            
            with open(output_path, 'r') as f:
                content = f.read()
                assert "digraph Workflow" in content


@pytest.mark.skipif(not GRAPHVIZ_AVAILABLE, 
                    reason="graphviz not installed")
class TestVisualizationWithGraphviz:
    """Tests that require graphviz to be installed."""
    
    def test_visualize_workflow_pdf(self, simple_workflow):
        """Test generating PDF visualization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "workflow.pdf")
            
            result_path = gp.visualize_workflow(simple_workflow, output_path)
            
            assert os.path.exists(result_path)
            assert result_path.endswith('.pdf')
    
    def test_visualize_workflow_png(self, simple_workflow):
        """Test generating PNG visualization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "workflow.png")
            
            result_path = gp.visualize_workflow(simple_workflow, output_path)
            
            assert os.path.exists(result_path)
            assert result_path.endswith('.png')
    
    def test_visualize_workflow_svg(self, simple_workflow):
        """Test generating SVG visualization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "workflow.svg")
            
            result_path = gp.visualize_workflow(simple_workflow, output_path)
            
            assert os.path.exists(result_path)
            assert result_path.endswith('.svg')
    
    def test_visualize_workflow_format_override(self, simple_workflow):
        """Test format override parameter."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Specify PNG format even though path says .pdf
            output_path = os.path.join(tmpdir, "workflow")
            
            result_path = gp.visualize_workflow(
                simple_workflow, output_path, format="png"
            )
            
            assert os.path.exists(result_path)
            assert result_path.endswith('.png')
    
    def test_workflow_visualize_method(self, simple_workflow):
        """Test Workflow.visualize() method."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test.pdf")
            
            result_path = simple_workflow.visualize(output_path)
            
            assert os.path.exists(result_path)
            assert result_path.endswith('.pdf')
    
    def test_visualize_complex_workflow(self, complex_workflow):
        """Test visualizing a complex workflow with multiple formats."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Test PDF
            pdf_path = complex_workflow.visualize(
                os.path.join(tmpdir, "complex.pdf")
            )
            assert os.path.exists(pdf_path)
            
            # Test PNG
            png_path = complex_workflow.visualize(
                os.path.join(tmpdir, "complex.png")
            )
            assert os.path.exists(png_path)
    
    def test_visualize_with_custom_attributes(self, simple_workflow):
        """Test visualization with custom graph attributes."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "custom.pdf")
            custom_attrs = {"rankdir": "TB", "dpi": "150"}
            
            result_path = gp.visualize_workflow(
                simple_workflow, output_path, graph_attrs=custom_attrs
            )
            
            assert os.path.exists(result_path)


class TestVisualizationWithoutGraphviz:
    """Tests for when graphviz is not available."""
    
    def test_visualization_error_when_graphviz_missing(self, simple_workflow):
        """Test that appropriate error is raised when graphviz is not installed."""
        if GRAPHVIZ_AVAILABLE:
            pytest.skip("graphviz is installed")
        
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test.pdf")
            
            with pytest.raises(gp.VisualizationError) as exc_info:
                gp.visualize_workflow(simple_workflow, output_path)
            
            assert "graphviz" in str(exc_info.value).lower()
    
    def test_to_dot_works_without_graphviz(self, simple_workflow):
        """Test that to_dot works even without graphviz installed."""
        # This should work regardless of graphviz availability
        dot_source = simple_workflow.to_dot()
        
        assert isinstance(dot_source, str)
        assert "digraph Workflow" in dot_source
    
    def test_save_dot_works_without_graphviz(self, simple_workflow):
        """Test that save_dot works even without graphviz installed."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "test.dot")
            
            # This should work regardless of graphviz availability
            result_path = simple_workflow.save_dot(output_path)
            
            assert os.path.exists(result_path)


class TestEdgeCases:
    """Tests for edge cases and error handling."""
    
    def test_empty_workflow_visualization(self):
        """Test visualizing an empty workflow."""
        workflow = gp.Workflow("empty-workflow")
        
        dot_source = workflow.to_dot()
        
        assert "digraph Workflow" in dot_source
        assert "empty-workflow" in dot_source
    
    def test_workflow_with_only_nodes(self):
        """Test visualizing a workflow with nodes but no edges."""
        workflow = gp.Workflow("nodes-only")
        
        source = gp.LoadNode("source", "file", "input.dat")
        sink = gp.ExportNode("sink", "file", "output.dat")
        
        workflow.add_node(source)
        workflow.add_node(sink)
        
        dot_source = workflow.to_dot()
        
        assert "source" in dot_source
        assert "sink" in dot_source
        assert "digraph Workflow" in dot_source
    
    def test_all_edge_modes_in_visualization(self):
        """Test that all edge modes are properly visualized."""
        workflow = gp.Workflow("all-edge-modes")
        
        # Create chain of nodes with different edge modes
        nodes = []
        for i in range(6):
            if i == 0:
                node = gp.LoadNode(f"node{i}", "file", "input.dat")
            elif i == 5:
                node = gp.ExportNode(f"node{i}", "file", "output.dat")
            else:
                node = gp.ProcessNode(f"node{i}", lambda b: b)
            nodes.append(node)
            workflow.add_node(node)
        
        # Connect with all edge modes
        edge_modes = [
            gp.EdgeMode.SYNC,
            gp.EdgeMode.ASYNC,
            gp.EdgeMode.BATCH,
            gp.EdgeMode.STREAM,
            gp.EdgeMode.BROADCAST,
        ]
        
        for i, mode in enumerate(edge_modes):
            workflow.connect(f"node{i}", f"node{i+1}", mode)
        
        dot_source = workflow.to_dot()
        
        # Verify all edge modes are present
        assert "SYNC" in dot_source
        assert "ASYNC" in dot_source
        assert "BATCH" in dot_source
        assert "STREAM" in dot_source
        assert "BROADCAST" in dot_source
