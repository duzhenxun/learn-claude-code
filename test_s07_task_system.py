#!/usr/bin/env python3
"""
Test for s07_task_system.py
Tests the TaskManager class and task system functionality.
"""

import json
import os
import tempfile
import shutil
from pathlib import Path
import sys

# Add agents directory to path to import s07_task_system
sys.path.insert(0, str(Path(__file__).parent))

from agents.s07_task_system import TaskManager


def test_task_manager_basic_operations():
    """Test basic CRUD operations of TaskManager."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tasks_dir = Path(tmpdir) / ".tasks"
        manager = TaskManager(tasks_dir)
        
        # Test create
        task_json = manager.create("Test task", "Test description")
        task = json.loads(task_json)
        
        assert task["id"] == 1
        assert task["subject"] == "Test task"
        assert task["description"] == "Test description"
        assert task["status"] == "pending"
        assert task["blockedBy"] == []
        assert task["blocks"] == []
        
        # Test get
        retrieved_json = manager.get(1)
        retrieved = json.loads(retrieved_json)
        assert retrieved["id"] == 1
        assert retrieved["subject"] == "Test task"
        
        # Test update status
        updated_json = manager.update(1, status="in_progress")
        updated = json.loads(updated_json)
        assert updated["status"] == "in_progress"
        
        # Test update to completed
        updated_json = manager.update(1, status="completed")
        updated = json.loads(updated_json)
        assert updated["status"] == "completed"
        
        # Test list_all
        list_output = manager.list_all()
        assert "[x] #1: Test task" in list_output
        
        print("✓ Basic CRUD operations test passed")


def test_task_manager_dependencies():
    """Test dependency management between tasks."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tasks_dir = Path(tmpdir) / ".tasks"
        manager = TaskManager(tasks_dir)
        
        # Create three tasks
        task1_json = manager.create("Task 1", "First task")
        task1 = json.loads(task1_json)
        
        task2_json = manager.create("Task 2", "Second task")
        task2 = json.loads(task2_json)
        
        task3_json = manager.create("Task 3", "Third task")
        task3 = json.loads(task3_json)
        
        # Make task2 depend on task1
        updated_json = manager.update(task2["id"], add_blocked_by=[task1["id"]])
        updated = json.loads(updated_json)
        assert task1["id"] in updated["blockedBy"]
        
        # Make task1 block task2 (bidirectional relationship)
        updated_json = manager.update(task1["id"], add_blocks=[task2["id"]])
        updated = json.loads(updated_json)
        assert task2["id"] in updated["blocks"]
        
        # Check that task2's blockedBy includes task1
        task2_updated = json.loads(manager.get(task2["id"]))
        assert task1["id"] in task2_updated["blockedBy"]
        
        # Complete task1 and check that task2 is unblocked
        manager.update(task1["id"], status="completed")
        
        # After completing task1, task2 should no longer be blocked by it
        task2_final = json.loads(manager.get(task2["id"]))
        assert task1["id"] not in task2_final["blockedBy"]
        
        print("✓ Dependency management test passed")


def test_task_manager_list_formatting():
    """Test the list_all formatting with different statuses."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tasks_dir = Path(tmpdir) / ".tasks"
        manager = TaskManager(tasks_dir)
        
        # Create tasks with different statuses
        task1_json = manager.create("Pending task", "")
        task1 = json.loads(task1_json)
        
        task2_json = manager.create("In progress task", "")
        task2 = json.loads(task2_json)
        manager.update(task2["id"], status="in_progress")
        
        task3_json = manager.create("Completed task", "")
        task3 = json.loads(task3_json)
        manager.update(task3["id"], status="completed")
        
        # Create a blocked task
        task4_json = manager.create("Blocked task", "")
        task4 = json.loads(task4_json)
        manager.update(task4["id"], add_blocked_by=[task1["id"]])
        
        list_output = manager.list_all()
        
        # Check formatting
        assert "[ ] #1: Pending task" in list_output
        assert "[>] #2: In progress task" in list_output
        assert "[x] #3: Completed task" in list_output
        assert "(blocked by: [1])" in list_output
        
        print("✓ List formatting test passed")


def test_task_manager_empty_directory():
    """Test TaskManager with empty directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tasks_dir = Path(tmpdir) / ".tasks"
        manager = TaskManager(tasks_dir)
        
        # Test list_all with no tasks
        list_output = manager.list_all()
        assert list_output == "No tasks."
        
        # Test _max_id with no tasks
        # This is tested implicitly through create
        task_json = manager.create("First task", "")
        task = json.loads(task_json)
        assert task["id"] == 1
        
        print("✓ Empty directory test passed")


def test_task_manager_invalid_status():
    """Test TaskManager with invalid status."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tasks_dir = Path(tmpdir) / ".tasks"
        manager = TaskManager(tasks_dir)
        
        task_json = manager.create("Test task", "")
        task = json.loads(task_json)
        
        try:
            manager.update(task["id"], status="invalid_status")
            assert False, "Should have raised ValueError for invalid status"
        except ValueError as e:
            assert "Invalid status" in str(e)
            print("✓ Invalid status handling test passed")


def test_task_manager_file_persistence():
    """Test that tasks are actually persisted to files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tasks_dir = Path(tmpdir) / ".tasks"
        
        # Create manager and task
        manager = TaskManager(tasks_dir)
        task_json = manager.create("Persistent task", "Should be in file")
        task = json.loads(task_json)
        
        # Check file exists
        task_file = tasks_dir / f"task_{task['id']}.json"
        assert task_file.exists()
        
        # Read file directly
        file_content = json.loads(task_file.read_text())
        assert file_content["id"] == task["id"]
        assert file_content["subject"] == "Persistent task"
        assert file_content["description"] == "Should be in file"
        
        # Create new manager instance (simulating restart)
        manager2 = TaskManager(tasks_dir)
        retrieved_json = manager2.get(task["id"])
        retrieved = json.loads(retrieved_json)
        assert retrieved["subject"] == "Persistent task"
        
        print("✓ File persistence test passed")


def run_all_tests():
    """Run all tests."""
    print("Running tests for s07_task_system.py")
    print("=" * 50)
    
    tests = [
        test_task_manager_basic_operations,
        test_task_manager_dependencies,
        test_task_manager_list_formatting,
        test_task_manager_empty_directory,
        test_task_manager_invalid_status,
        test_task_manager_file_persistence,
    ]
    
    passed = 0
    failed = 0
    
    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"✗ {test.__name__} failed: {e}")
            import traceback
            traceback.print_exc()
    
    print("=" * 50)
    print(f"Results: {passed} passed, {failed} failed")
    
    if failed == 0:
        print("All tests passed! ✓")
        return 0
    else:
        print("Some tests failed.")
        return 1


if __name__ == "__main__":
    sys.exit(run_all_tests())