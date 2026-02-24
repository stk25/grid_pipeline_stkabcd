/**
 * @file workflow.cpp
 * @brief Implementation of Workflow class
 */

#include "grid_pipeline/workflow.hpp"
#include "grid_pipeline/monitor.hpp"
#include <algorithm>
#include <queue>
#include <set>
#include <iostream>
#include <chrono>

namespace grid {
namespace pipeline {

// ============================================================================
// ExecutionPlan
// ============================================================================

void ExecutionPlan::addStage(const std::vector<std::shared_ptr<Node>>& nodes) {
    stages_.push_back(nodes);
}

// ============================================================================
// Workflow
// ============================================================================

Workflow::Workflow(const std::string& name, const WorkflowConfig& config)
    : name_(name), config_(config), state_(WorkflowState::CREATED),
      timing_monitor_(std::make_shared<TimingMonitor>()) {}

Workflow::~Workflow() {
    if (state_ == WorkflowState::RUNNING) {
        stop();
    }
}

void Workflow::addNode(std::shared_ptr<Node> node) {
    if (!node) {
        throw WorkflowException("Cannot add null node");
    }
    if (nodes_.find(node->name()) != nodes_.end()) {
        throw WorkflowException("Node with name '" + node->name() + "' already exists");
    }
    nodes_[node->name()] = node;
    
    // Register timing callbacks if timing is enabled
    if (timing_monitor_ && timing_monitor_->isEnabled()) {
        auto monitor = timing_monitor_;  // Capture shared_ptr for lambda
        node->setOnStartCallback([monitor](const std::string& name) {
            monitor->recordNodeStart(name);
        });
        node->setOnStopCallback([monitor](const std::string& name) {
            monitor->recordNodeStop(name);
        });
    }
}

std::shared_ptr<Node> Workflow::getNode(const std::string& name) const {
    auto it = nodes_.find(name);
    if (it == nodes_.end()) {
        return nullptr;
    }
    return it->second;
}

std::shared_ptr<Edge> Workflow::connect(const std::string& source_name,
                                         const std::string& target_name,
                                         EdgeMode mode,
                                         const EdgeConfig& config) {
    auto source = getNode(source_name);
    auto target = getNode(target_name);
    
    if (!source) {
        throw WorkflowException("Source node '" + source_name + "' not found");
    }
    if (!target) {
        throw WorkflowException("Target node '" + target_name + "' not found");
    }
    
    std::string edge_id = source_name + "_to_" + target_name;
    auto edge = std::make_shared<Edge>(edge_id, source, target, mode, config);
    edges_.push_back(edge);
    
    // Register edge with nodes (done here after shared_ptr is created)
    source->addOutputEdge(edge);
    target->addInputEdge(edge);
    
    return edge;
}

ValidationResult Workflow::validate() {
    ValidationResult result;
    result.valid = true;
    
    // Check for empty workflow
    if (nodes_.empty()) {
        result.valid = false;
        result.message = "Workflow has no nodes";
        return result;
    }
    
    // Check for cycles
    if (hasCycle()) {
        result.valid = false;
        result.message = "Workflow contains a cycle";
        return result;
    }
    
    // Check for disconnected nodes (warning)
    for (const auto& pair : nodes_) {
        const auto& node = pair.second;
        if (node->inputEdges().empty() && node->outputEdges().empty()) {
            result.warnings.push_back("Node '" + node->name() + "' is disconnected");
        }
    }
    
    // Validate chunk config if provided
    if (!config_.chunk_config.validate()) {
        result.valid = false;
        result.message = "Invalid chunk configuration";
        return result;
    }
    
    result.message = "Validation successful";
    return result;
}

ExecutionPlan Workflow::compile(int optimization_level) {
    // Validate first
    auto validation = validate();
    if (!validation.valid) {
        throw WorkflowException("Cannot compile invalid workflow: " + validation.message);
    }
    
    // Get topologically sorted nodes
    auto sorted_nodes = topologicalSort();
    
    // Create execution plan with stages
    ExecutionPlan plan;
    
    if (config_.execution_mode == "sequential") {
        // Each node is its own stage
        for (const auto& node : sorted_nodes) {
            plan.addStage({node});
        }
    } else {
        // Parallel execution - group independent nodes
        // Simplified: just use topological order for now
        for (const auto& node : sorted_nodes) {
            plan.addStage({node});
        }
    }
    
    // Apply optimizations based on level
    if (optimization_level >= 1) {
        // Level 1: Basic optimizations
        // Placeholder for operator fusion, etc.
    }
    if (optimization_level >= 2) {
        // Level 2: Advanced optimizations
        // Placeholder for parallelism inference, etc.
    }
    
    execution_plan_ = plan;
    state_ = WorkflowState::COMPILED;
    
    std::cout << "[Workflow:" << name_ << "] Compiled with " 
              << plan.numStages() << " stages" << std::endl;
    
    return plan;
}

WorkflowResult Workflow::run() {
    WorkflowResult result;
    result.success = false;
    result.total_processed = 0;
    
    if (state_ != WorkflowState::COMPILED) {
        compile(config_.optimization_level);
    }
    
    auto start_time = std::chrono::high_resolution_clock::now();
    state_ = WorkflowState::RUNNING;
    
    try {
        // Initialize all nodes
        for (const auto& pair : nodes_) {
            pair.second->onStart();
        }
        
        // Execute stages in order
        DataBatch current_data;
        for (const auto& stage : execution_plan_.stages()) {
            for (const auto& node : stage) {
                current_data = node->process(current_data);
                result.total_processed += current_data.size();
            }
        }
        
        // Cleanup all nodes
        for (const auto& pair : nodes_) {
            pair.second->onStop();
        }
        
        result.success = true;
        result.message = "Workflow completed successfully";
        
    } catch (const std::exception& e) {
        state_ = WorkflowState::FAILED;
        result.message = std::string("Workflow failed: ") + e.what();
    }
    
    auto end_time = std::chrono::high_resolution_clock::now();
    result.duration_seconds = std::chrono::duration<double>(end_time - start_time).count();
    
    // Print timing report if enabled
    if (timing_monitor_ && timing_monitor_->isEnabled()) {
        timing_monitor_->printReport();
    }
    
    state_ = WorkflowState::STOPPED;
    return result;
}

void Workflow::enableTiming(bool enable) {
    if (!timing_monitor_) {
        timing_monitor_ = std::make_shared<TimingMonitor>();
    }
    timing_monitor_->setEnabled(enable);
    
    // Update callbacks for existing nodes
    auto monitor = timing_monitor_;
    for (const auto& pair : nodes_) {
        if (enable) {
            pair.second->setOnStartCallback([monitor](const std::string& name) {
                monitor->recordNodeStart(name);
            });
            pair.second->setOnStopCallback([monitor](const std::string& name) {
                monitor->recordNodeStop(name);
            });
        } else {
            pair.second->setOnStartCallback(nullptr);
            pair.second->setOnStopCallback(nullptr);
        }
    }
}

void Workflow::stop() {
    if (state_ == WorkflowState::RUNNING) {
        state_ = WorkflowState::STOPPED;
        // Placeholder: signal workers to stop
    }
}

void Workflow::pause() {
    if (state_ == WorkflowState::RUNNING) {
        state_ = WorkflowState::PAUSED;
        // Placeholder: pause workers
    }
}

void Workflow::resume() {
    if (state_ == WorkflowState::PAUSED) {
        state_ = WorkflowState::RUNNING;
        // Placeholder: resume workers
    }
}

bool Workflow::hasCycle() const {
    // DFS-based cycle detection
    std::set<std::string> visited;
    std::set<std::string> rec_stack;
    
    std::function<bool(const std::string&)> dfs = [&](const std::string& node_name) -> bool {
        visited.insert(node_name);
        rec_stack.insert(node_name);
        
        auto node = nodes_.at(node_name);
        for (const auto& edge : node->outputEdges()) {
            auto target = edge->targetNode();
            if (!target) continue;
            
            if (rec_stack.find(target->name()) != rec_stack.end()) {
                return true;  // Cycle found
            }
            if (visited.find(target->name()) == visited.end()) {
                if (dfs(target->name())) {
                    return true;
                }
            }
        }
        
        rec_stack.erase(node_name);
        return false;
    };
    
    for (const auto& pair : nodes_) {
        if (visited.find(pair.first) == visited.end()) {
            if (dfs(pair.first)) {
                return true;
            }
        }
    }
    
    return false;
}

std::vector<std::shared_ptr<Node>> Workflow::topologicalSort() const {
    std::vector<std::shared_ptr<Node>> result;
    std::map<std::string, int> in_degree;
    
    // Calculate in-degrees
    for (const auto& pair : nodes_) {
        in_degree[pair.first] = 0;
    }
    for (const auto& edge : edges_) {
        if (edge->targetNode()) {
            in_degree[edge->targetNode()->name()]++;
        }
    }
    
    // BFS-based topological sort
    std::queue<std::string> q;
    for (const auto& pair : in_degree) {
        if (pair.second == 0) {
            q.push(pair.first);
        }
    }
    
    while (!q.empty()) {
        std::string node_name = q.front();
        q.pop();
        
        result.push_back(nodes_.at(node_name));
        
        auto node = nodes_.at(node_name);
        for (const auto& edge : node->outputEdges()) {
            auto target = edge->targetNode();
            if (!target) continue;
            
            in_degree[target->name()]--;
            if (in_degree[target->name()] == 0) {
                q.push(target->name());
            }
        }
    }
    
    return result;
}

} // namespace pipeline
} // namespace grid
