# Task & Worktree Management System

A powerful system for managing development tasks with isolated git worktrees.

## Table of Contents
- [中文文档](#中文文档)
- [English Documentation](#english-documentation)
- [日本語ドキュメント](#日本語ドキュメント)

---

## 中文文档

### 概述
这是一个基于Git Worktree的任务管理系统，允许并行开发多个功能，每个任务都有独立的工作空间。

### 核心概念

#### 任务 (Tasks)
- 代表开发工作项（如功能、修复、重构）
- 状态：待处理(pending)、进行中(in_progress)、已完成(completed)
- 可以绑定到工作树(worktree)

#### 工作树 (Worktrees)
- 独立的Git工作目录
- 每个工作树有自己的分支
- 生命周期状态：活跃(active)、保留(kept)、已移除(removed)

### 基本工作流程

1. **创建任务**
   ```bash
   task_create "功能名称" "详细描述"
   ```

2. **创建工作树**
   ```bash
   worktree_create "工作树名称" --task_id 1
   ```

3. **在工作树中工作**
   ```bash
   worktree_run "工作树名称" "git status"
   worktree_run "工作树名称" "npm install"
   ```

4. **管理生命周期**
   ```bash
   worktree_keep "工作树名称"      # 保留重要工作
   worktree_remove "工作树名称"    # 移除完成的工作
   ```

### 常用命令

#### 任务管理
- `task_list` - 列出所有任务
- `task_create` - 创建新任务
- `task_update` - 更新任务状态
- `task_bind_worktree` - 绑定任务到工作树

#### 工作树管理
- `worktree_create` - 创建工作树
- `worktree_list` - 列出所有工作树
- `worktree_status` - 检查工作树状态
- `worktree_run` - 在工作树中执行命令
- `worktree_keep` - 标记工作树为保留
- `worktree_remove` - 移除工作树

#### 监控
- `worktree_events` - 查看生命周期事件

### 最佳实践

1. **任务粒度**：每个任务应该足够小，可以在一个工作树中完成
2. **命名规范**：使用有意义的名称（如 `auth-refactor`, `ui-login`）
3. **及时清理**：完成的任务及时移除工作树
4. **重要保留**：有价值的工作标记为 `kept`
5. **事件跟踪**：定期检查事件日志了解系统状态

### 示例场景

```bash
# 1. 创建认证重构任务
task_create "认证重构" "重构用户认证系统，支持JWT"

# 2. 创建工作树
worktree_create "auth-refactor" --task_id 1

# 3. 在工作树中开发
worktree_run "auth-refactor" "npm install bcrypt jsonwebtoken"
worktree_run "auth-refactor" "git add ."
worktree_run "auth-refactor" "git commit -m '实现JWT认证'"

# 4. 完成任务
worktree_remove "auth-refactor" --complete_task=true
```

---

## English Documentation

### Overview
A Git Worktree-based task management system that enables parallel development of multiple features, each with its own isolated workspace.

### Core Concepts

#### Tasks
- Represent development work items (features, fixes, refactors)
- Status: pending, in_progress, completed
- Can be bound to worktrees

#### Worktrees
- Isolated Git working directories
- Each worktree has its own branch
- Lifecycle states: active, kept, removed

### Basic Workflow

1. **Create Task**
   ```bash
   task_create "Feature Name" "Detailed description"
   ```

2. **Create Worktree**
   ```bash
   worktree_create "worktree-name" --task_id 1
   ```

3. **Work in Worktree**
   ```bash
   worktree_run "worktree-name" "git status"
   worktree_run "worktree-name" "npm install"
   ```

4. **Manage Lifecycle**
   ```bash
   worktree_keep "worktree-name"      # Keep valuable work
   worktree_remove "worktree-name"    # Remove completed work
   ```

### Common Commands

#### Task Management
- `task_list` - List all tasks
- `task_create` - Create new task
- `task_update` - Update task status
- `task_bind_worktree` - Bind task to worktree

#### Worktree Management
- `worktree_create` - Create worktree
- `worktree_list` - List all worktrees
- `worktree_status` - Check worktree status
- `worktree_run` - Execute command in worktree
- `worktree_keep` - Mark worktree as kept
- `worktree_remove` - Remove worktree

#### Monitoring
- `worktree_events` - View lifecycle events

### Best Practices

1. **Task Granularity**: Each task should be small enough to complete in one worktree
2. **Naming Convention**: Use meaningful names (e.g., `auth-refactor`, `ui-login`)
3. **Timely Cleanup**: Remove worktrees when tasks are completed
4. **Important Retention**: Mark valuable work as `kept`
5. **Event Tracking**: Regularly check event logs for system status

### Example Scenario

```bash
# 1. Create authentication refactor task
task_create "Auth Refactor" "Refactor user authentication system to support JWT"

# 2. Create worktree
worktree_create "auth-refactor" --task_id 1

# 3. Develop in worktree
worktree_run "auth-refactor" "npm install bcrypt jsonwebtoken"
worktree_run "auth-refactor" "git add ."
worktree_run "auth-refactor" "git commit -m 'Implement JWT authentication'"

# 4. Complete task
worktree_remove "auth-refactor" --complete_task=true
```

---

## 日本語ドキュメント

### 概要
Git Worktreeを基にしたタスク管理システムで、複数の機能を並行して開発でき、各タスクに独立したワークスペースを提供します。

### 基本概念

#### タスク (Tasks)
- 開発作業項目（機能、修正、リファクタリング）を表す
- 状態：保留中(pending)、進行中(in_progress)、完了(completed)
- ワークツリーにバインド可能

#### ワークツリー (Worktrees)
- 独立したGit作業ディレクトリ
- 各ワークツリーは独自のブランチを持つ
- ライフサイクル状態：アクティブ(active)、保持(kept)、削除済み(removed)

### 基本ワークフロー

1. **タスク作成**
   ```bash
   task_create "機能名" "詳細説明"
   ```

2. **ワークツリー作成**
   ```bash
   worktree_create "ワークツリー名" --task_id 1
   ```

3. **ワークツリー内で作業**
   ```bash
   worktree_run "ワークツリー名" "git status"
   worktree_run "ワークツリー名" "npm install"
   ```

4. **ライフサイクル管理**
   ```bash
   worktree_keep "ワークツリー名"      # 重要な作業を保持
   worktree_remove "ワークツリー名"    # 完了した作業を削除
   ```

### 主要コマンド

#### タスク管理
- `task_list` - 全タスクを一覧表示
- `task_create` - 新規タスク作成
- `task_update` - タスク状態更新
- `task_bind_worktree` - タスクをワークツリーにバインド

#### ワークツリー管理
- `worktree_create` - ワークツリー作成
- `worktree_list` - 全ワークツリー一覧表示
- `worktree_status` - ワークツリー状態確認
- `worktree_run` - ワークツリー内でコマンド実行
- `worktree_keep` - ワークツリーを保持状態に設定
- `worktree_remove` - ワークツリー削除

#### 監視
- `worktree_events` - ライフサイクルイベント表示

### ベストプラクティス

1. **タスク粒度**: 各タスクは1つのワークツリーで完了できるサイズに
2. **命名規則**: 意味のある名前を使用（例：`auth-refactor`, `ui-login`）
3. **適時クリーンアップ**: 完了したタスクのワークツリーは速やかに削除
4. **重要作業の保持**: 価値のある作業は`kept`としてマーク
5. **イベント追跡**: 定期的にイベントログを確認してシステム状態を把握

### 使用例

```bash
# 1. 認証リファクタリングタスク作成
task_create "認証リファクタリング" "JWTをサポートするユーザー認証システムのリファクタリング"

# 2. ワークツリー作成
worktree_create "auth-refactor" --task_id 1

# 3. ワークツリー内で開発
worktree_run "auth-refactor" "npm install bcrypt jsonwebtoken"
worktree_run "auth-refactor" "git add ."
worktree_run "auth-refactor" "git commit -m 'JWT認証を実装'"

# 4. タスク完了
worktree_remove "auth-refactor" --complete_task=true
```

---

## Directory Structure

```
.worktrees/
├── index.json          # Worktree registry
├── events.jsonl        # Lifecycle event log
├── auth-refactor/      # Example worktree (removed)
└── ui-login/          # Example worktree (kept)

docs/
└── README.md          # This documentation
```

## License
MIT License - See LICENSE file for details.