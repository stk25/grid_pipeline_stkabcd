/**
 * @file checkpoint.hpp
 * @brief Checkpoint Manager for workflow state persistence and recovery
 */

#pragma once

#include "common.hpp"
#include "workflow.hpp"
#include <string>
#include <map>
#include <chrono>
#include <fstream>
#include <functional>
#include <memory>

namespace grid {
namespace pipeline {

/**
 * @brief Configuration for checkpoint behavior
 */
struct CheckpointConfig {
    std::string checkpointDir = "./checkpoints";  ///< Directory to store checkpoints
    size_t intervalMs = 60000;                     ///< Checkpoint interval in milliseconds (default: 1 minute)
    size_t maxCheckpoints = 5;                     ///< Maximum number of checkpoints to keep
    bool enabled = true;                           ///< Whether checkpointing is enabled
    bool compressData = false;                     ///< Whether to compress checkpoint data
    
    CheckpointConfig() = default;
    
    CheckpointConfig& setCheckpointDir(const std::string& dir) {
        checkpointDir = dir;
        return *this;
    }
    
    CheckpointConfig& setInterval(size_t ms) {
        intervalMs = ms;
        return *this;
    }
    
    CheckpointConfig& setMaxCheckpoints(size_t max) {
        maxCheckpoints = max;
        return *this;
    }
    
    CheckpointConfig& setEnabled(bool enable) {
        enabled = enable;
        return *this;
    }
};

/**
 * @brief Represents a saved checkpoint
 */
struct Checkpoint {
    std::string id;                                           ///< Unique checkpoint identifier
    std::chrono::system_clock::time_point timestamp;          ///< When checkpoint was created
    WorkflowState workflowState;                              ///< State of the workflow
    std::map<std::string, std::string> nodeStates;            ///< Per-node state data
    std::map<std::string, size_t> processedCounts;            ///< Items processed per node
    std::string metadata;                                     ///< Optional metadata
    
    Checkpoint() : workflowState(WorkflowState::CREATED) {}
    
    std::string getTimestampStr() const {
        auto time_t = std::chrono::system_clock::to_time_t(timestamp);
        return std::ctime(&time_t);
    }
};

/**
 * @brief Manages workflow checkpointing for fault tolerance and recovery
 * 
 * The CheckpointManager periodically saves workflow state to enable
 * recovery from failures. It supports:
 * - Periodic automatic checkpointing
 * - Manual checkpoint creation
 * - State restoration from checkpoints
 * - Checkpoint rotation (keeping N most recent)
 */
class CheckpointManager {
public:
    /**
     * @brief Construct a CheckpointManager with configuration
     */
    explicit CheckpointManager(const CheckpointConfig& config = CheckpointConfig())
        : config_(config), checkpointCount_(0), lastCheckpointTime_() {}
    
    /**
     * @brief Create a checkpoint of the current workflow state
     * @param workflow The workflow to checkpoint
     * @return The created checkpoint
     */
    Checkpoint createCheckpoint(const Workflow& workflow) {
        Checkpoint cp;
        cp.id = generateCheckpointId();
        cp.timestamp = std::chrono::system_clock::now();
        cp.workflowState = workflow.state();
        
        // Store node states
        for (const auto& [name, node] : workflow.nodes()) {
            cp.nodeStates[name] = "active";
            cp.processedCounts[name] = 0;  // Placeholder
        }
        
        checkpoints_.push_back(cp);
        lastCheckpointTime_ = cp.timestamp;
        checkpointCount_++;
        
        // Rotate old checkpoints
        rotateCheckpoints();
        
        // Call callback if registered
        if (onCheckpointCreated_) {
            onCheckpointCreated_(cp);
        }
        
        return cp;
    }
    
    /**
     * @brief Save checkpoint to persistent storage
     * @param checkpoint The checkpoint to save
     * @param filepath Path to save the checkpoint
     * @return true if successful
     */
    bool saveCheckpoint(const Checkpoint& checkpoint, const std::string& filepath) {
        // Placeholder: In production, would serialize to JSON/binary
        std::ofstream file(filepath);
        if (!file.is_open()) {
            return false;
        }
        
        file << "checkpoint_id: " << checkpoint.id << "\n";
        file << "workflow_state: " << static_cast<int>(checkpoint.workflowState) << "\n";
        file << "node_count: " << checkpoint.nodeStates.size() << "\n";
        
        for (const auto& [name, state] : checkpoint.nodeStates) {
            file << "node: " << name << " state: " << state << "\n";
        }
        
        file.close();
        return true;
    }
    
    /**
     * @brief Load checkpoint from persistent storage
     * @param filepath Path to load the checkpoint from
     * @return The loaded checkpoint (empty if failed)
     */
    Checkpoint loadCheckpoint(const std::string& filepath) {
        Checkpoint cp;
        std::ifstream file(filepath);
        if (!file.is_open()) {
            return cp;
        }
        
        std::string line;
        while (std::getline(file, line)) {
            if (line.find("checkpoint_id:") == 0) {
                cp.id = line.substr(15);
            }
        }
        
        cp.timestamp = std::chrono::system_clock::now();
        file.close();
        return cp;
    }
    
    /**
     * @brief Restore workflow state from a checkpoint
     * @param workflow The workflow to restore
     * @param checkpoint The checkpoint to restore from
     * @return true if successful
     */
    bool restoreFromCheckpoint(Workflow& workflow, const Checkpoint& checkpoint) {
        // Placeholder: Would restore actual node states in production
        if (checkpoint.id.empty()) {
            return false;
        }
        
        if (onCheckpointRestored_) {
            onCheckpointRestored_(checkpoint);
        }
        
        return true;
    }
    
    /**
     * @brief Get the latest checkpoint
     * @return The most recent checkpoint, or empty if none exists
     */
    Checkpoint getLatestCheckpoint() const {
        if (checkpoints_.empty()) {
            return Checkpoint();
        }
        return checkpoints_.back();
    }
    
    /**
     * @brief Get all stored checkpoints
     */
    const std::vector<Checkpoint>& getCheckpoints() const {
        return checkpoints_;
    }
    
    /**
     * @brief Check if enough time has passed for a new checkpoint
     */
    bool shouldCheckpoint() const {
        if (!config_.enabled) {
            return false;
        }
        
        auto now = std::chrono::system_clock::now();
        auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
            now - lastCheckpointTime_).count();
        
        return elapsed >= static_cast<long long>(config_.intervalMs);
    }
    
    /**
     * @brief Get the total number of checkpoints created
     */
    size_t getCheckpointCount() const {
        return checkpointCount_;
    }
    
    /**
     * @brief Get the configuration
     */
    const CheckpointConfig& getConfig() const {
        return config_;
    }
    
    /**
     * @brief Set callback for checkpoint creation
     */
    void onCheckpointCreated(std::function<void(const Checkpoint&)> callback) {
        onCheckpointCreated_ = callback;
    }
    
    /**
     * @brief Set callback for checkpoint restoration
     */
    void onCheckpointRestored(std::function<void(const Checkpoint&)> callback) {
        onCheckpointRestored_ = callback;
    }
    
    /**
     * @brief Clear all checkpoints
     */
    void clearCheckpoints() {
        checkpoints_.clear();
    }

private:
    CheckpointConfig config_;
    std::vector<Checkpoint> checkpoints_;
    size_t checkpointCount_;
    std::chrono::system_clock::time_point lastCheckpointTime_;
    std::function<void(const Checkpoint&)> onCheckpointCreated_;
    std::function<void(const Checkpoint&)> onCheckpointRestored_;
    
    std::string generateCheckpointId() {
        auto now = std::chrono::system_clock::now();
        auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
            now.time_since_epoch()).count();
        return "cp_" + std::to_string(ms) + "_" + std::to_string(checkpointCount_);
    }
    
    void rotateCheckpoints() {
        while (checkpoints_.size() > config_.maxCheckpoints) {
            checkpoints_.erase(checkpoints_.begin());
        }
    }
};

} // namespace pipeline
} // namespace grid
