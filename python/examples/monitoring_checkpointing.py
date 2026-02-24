#!/usr/bin/env python3
"""
Monitoring and Checkpointing Example
====================================

This example demonstrates how to use the Monitor and CheckpointManager
classes for workflow observability and fault tolerance.
"""

import grid_pipeline as gp


def main():
    print("=== GRID Pipeline Monitoring & Checkpointing Example ===\n")
    
    # =========================================================================
    # Part 1: Monitoring
    # =========================================================================
    print("--- Part 1: Monitoring ---\n")
    
    # Create and configure monitor
    monitor = gp.Monitor()
    
    # Set up callbacks for monitoring events
    def on_start():
        print("  [Monitor] Started")
    
    def on_stop():
        print("  [Monitor] Stopped")
    
    def on_metric(metric: gp.Metric):
        print(f"  [Metric] {metric.name} = {metric.value}")
    
    def on_alert(alert: gp.Alert):
        severity = alert.severity.name
        print(f"  [Alert] [{severity}] {alert.name}: {alert.message}")
    
    monitor.on_start(on_start)
    monitor.on_stop(on_stop)
    monitor.on_metric_recorded(on_metric)
    monitor.on_alert(on_alert)
    
    # Set alert thresholds
    latency_threshold = gp.AlertThreshold("latency_ms", 100.0, 500.0, 1000.0)
    monitor.set_threshold(latency_threshold)
    
    # Start monitoring
    monitor.start()
    
    # Simulate some workflow activity
    print("\nSimulating workflow activity...")
    for i in range(5):
        monitor.record_item_processed()
        monitor.record_latency(10.0 * (i + 1))
    
    # Record an error
    monitor.record_error("connection_timeout")
    
    # Trigger a manual alert
    monitor.trigger_alert(
        "custom_alert",
        "Custom test alert message",
        gp.AlertSeverity.INFO
    )
    
    # Get statistics
    stats = monitor.get_stats()
    print(f"\nWorkflow Statistics:")
    print(f"  Total processed: {stats.total_items_processed}")
    print(f"  Total errors: {stats.total_errors}")
    print(f"  Avg latency: {stats.avg_latency_ms:.2f} ms")
    print(f"  Max latency: {stats.max_latency_ms:.2f} ms")
    print(f"  Min latency: {stats.min_latency_ms:.2f} ms")
    
    # Get all metrics
    print(f"\nAll Metrics:")
    for name, metric in monitor.get_all_metrics().items():
        print(f"  {name}: {metric.value}")
    
    # Get alerts
    alerts = monitor.get_alerts()
    print(f"\nAlerts ({len(alerts)}):")
    for alert in alerts:
        print(f"  [{alert.severity.name}] {alert.name}: {alert.message}")
    
    # Acknowledge first alert
    if alerts:
        monitor.acknowledge_alert(0)
        active = monitor.get_active_alerts()
        print(f"\nActive (unacknowledged) alerts: {len(active)}")
    
    monitor.stop()
    
    # =========================================================================
    # Part 2: Checkpointing
    # =========================================================================
    print("\n--- Part 2: Checkpointing ---\n")
    
    # Configure checkpointing
    checkpoint_config = gp.CheckpointConfig()
    checkpoint_config.checkpoint_dir = "/tmp/grid_checkpoints"
    checkpoint_config.interval_ms = 30000  # 30 seconds
    checkpoint_config.max_checkpoints = 3
    checkpoint_config.enabled = True
    
    print(f"Checkpoint Configuration:")
    print(f"  Directory: {checkpoint_config.checkpoint_dir}")
    print(f"  Interval: {checkpoint_config.interval_ms} ms")
    print(f"  Max checkpoints: {checkpoint_config.max_checkpoints}")
    
    # Create checkpoint manager
    manager = gp.CheckpointManager(checkpoint_config)
    
    # Set up checkpoint callbacks
    def on_checkpoint_created(cp: gp.Checkpoint):
        print(f"  [Checkpoint] Created: {cp.id}")
    
    def on_checkpoint_restored(cp: gp.Checkpoint):
        print(f"  [Checkpoint] Restored: {cp.id}")
    
    manager.on_checkpoint_created(on_checkpoint_created)
    manager.on_checkpoint_restored(on_checkpoint_restored)
    
    # Create a simple workflow for checkpointing
    workflow = gp.Workflow("checkpoint-example")
    workflow.add_node(gp.LoadNode("source", "memory"))
    workflow.add_node(gp.ExportNode("sink", "memory"))
    workflow.connect("source", "sink")
    
    # Create checkpoints
    print("\nCreating checkpoints...")
    for i in range(3):
        cp = manager.create_checkpoint(workflow)
        print(f"  Created checkpoint {i+1}: {cp.id}")
    
    # List all checkpoints
    all_checkpoints = manager.get_checkpoints()
    print(f"\nStored checkpoints: {len(all_checkpoints)}")
    for cp in all_checkpoints:
        print(f"  - {cp.id}")
    
    # Get latest checkpoint
    latest = manager.get_latest_checkpoint()
    print(f"\nLatest checkpoint: {latest.id}")
    print(f"  Workflow state: {latest.workflow_state.name}")
    print(f"  Node states: {len(latest.node_states)}")
    
    # Check if we should checkpoint (based on interval)
    should_cp = manager.should_checkpoint()
    print(f"\nShould create new checkpoint: {should_cp}")
    
    # Total checkpoint count
    print(f"Total checkpoints created: {manager.get_checkpoint_count()}")
    
    # =========================================================================
    # Part 3: Integration - Monitored Workflow with Checkpointing
    # =========================================================================
    print("\n--- Part 3: Integrated Example ---\n")
    
    # Create a workflow with monitoring and checkpointing
    workflow = gp.Workflow("monitored-workflow")
    
    # Enable metrics in workflow config
    config = gp.WorkflowConfig()
    config.metrics_enabled = True
    config.checkpoint_enabled = True
    config.checkpoint_dir = "/tmp/grid_checkpoints"
    workflow.configure(config)
    
    # Add nodes
    workflow.add_node(gp.LoadNode("input", "memory"))
    workflow.add_node(gp.ProcessNode("process", lambda b: b))
    workflow.add_node(gp.ExportNode("output", "memory"))
    
    workflow.connect("input", "process")
    workflow.connect("process", "output")
    
    # Validate and compile
    if workflow.validate():
        workflow.compile()
        print("Workflow validated and compiled successfully")
    
    # Create a fresh monitor
    monitor = gp.Monitor()
    monitor.start()
    
    # Simulate processing with monitoring
    print("\nSimulating monitored workflow execution...")
    for i in range(10):
        monitor.record_item_processed()
        monitor.record_latency(5.0 + i)
    
    # Create a checkpoint
    cp = manager.create_checkpoint(workflow)
    print(f"Created checkpoint during execution: {cp.id}")
    
    # Final stats
    final_stats = monitor.get_stats()
    print(f"\nFinal Statistics:")
    print(f"  Items processed: {final_stats.total_items_processed}")
    print(f"  Avg latency: {final_stats.avg_latency_ms:.2f} ms")
    print(f"  Throughput: {final_stats.throughput_per_sec:.2f} items/sec")
    
    monitor.stop()
    
    print("\n=== Example Complete ===")
    return 0


if __name__ == "__main__":
    exit(main())
