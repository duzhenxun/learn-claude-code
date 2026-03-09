# act202603_goddes_day_game 项目分析报告

## 项目概述

**项目名称**: act202603_goddes_day_game (女神节游戏活动)
**项目路径**: `/Users/dds/go/src/git.inke.cn/opd/activitys/inke.activity.service/act/2026/act202603/act202603_goddes_day_game`
**项目类型**: 映客直播平台的活动服务 - 女神节互动游戏活动

## 项目功能分析

### 1. 核心功能
这是一个为映客直播平台设计的女神节主题互动游戏活动系统，主要功能包括：

1. **互动抽奖系统**: 用户可以在直播间参与抽奖游戏
2. **礼物暴击机制**: 送礼触发暴击倍数，获得额外奖励
3. **排行榜系统**: 用户和主播的日榜排名
4. **奖励发放**: 多种类型的虚拟奖励发放（道具、礼物、优惠券等）
5. **广播通知**: 中奖和暴击事件的直播间广播
6. **礼包购买**: 用户可以购买抽奖礼包

### 2. 技术架构
基于Go语言的微服务架构，使用映客内部框架：
- **HTTP服务**: 使用`daenerys/http/server`框架
- **数据存储**: Redis ZSet用于排行榜和计数
- **消息队列**: Kafka用于异步处理
- **配置管理**: 活动配置中心

## 代码结构分析

### 文件说明

1. **server.go** (53行)
   - 基础HTTP路由处理
   - 首页配置接口
   - 广播消息处理

2. **service.go** (552行)
   - 核心业务逻辑
   - 奖励发放处理
   - 游戏逻辑实现
   - 礼物池管理

3. **server_draw.go** (1204行)
   - 抽奖相关接口
   - 礼包购买
   - 抽奖记录查询
   - 抽奖配置管理

4. **internal.go** (355行)
   - 管理后台接口
   - 测试工具
   - 数据查询接口

5. **model.go** (27行)
   - 常量定义
   - 数据结构定义

6. **route.go** (47行)
   - 路由注册
   - 接口路径定义

7. **kafka.go** (69行)
   - Kafka消息处理
   - 异步任务处理

## 核心业务流程

### 1. 抽奖流程
```
用户请求抽奖 → 验证参数 → 检查抽奖次数 → 执行抽奖逻辑 → 
计算奖励 → 发放奖励 → 记录日志 → 发送广播
```

### 2. 礼物暴击流程
```
用户送礼 → 检查礼物ID → 计算暴击倍数 → 触发游戏逻辑 →
发放额外奖励 → 更新排行榜 → 发送广播通知
```

### 3. 排行榜流程
```
收集用户/主播数据 → 更新Redis ZSet → 定时计算排名 →
发放榜单奖励 → 更新用户状态
```

## 数据结构

### 主要数据结构
1. **DrawConf**: 抽奖配置
2. **ReqUserDraw**: 抽奖请求
3. **ResDrawPrizeLog**: 抽奖记录响应
4. **GiftIdPoolConf**: 礼物池配置
5. **PrizeParams**: 奖励参数

### 关键常量
- `ModuleName = "act202603_goddes_day_game"`: 模块名称
- `KeyGiftTotal`: 礼物总数键
- `KeyBroadcast`: 广播键
- `KeyGiftNum`: 礼物数量键

## 接口分析

### 前端接口
1. `index`: 首页配置
2. `webBroadcast`: 获取广播消息
3. `drawUserConf`: 获取用户抽奖配置
4. `drawBuyBag`: 购买抽奖礼包
5. `drawPrize`: 执行抽奖
6. `drawPrizeLog`: 查询抽奖记录

### 管理后台接口
1. `interfaceConf`: 接口配置
2. `iTestWeb`: 测试工具
3. `iBaseScore`: 基础积分查询
4. `iShouRu`: 盈亏统计

## 技术特点

1. **并发安全**: 使用`sync`包处理并发
2. **异步处理**: Kafka消息队列解耦
3. **配置驱动**: 活动配置可动态调整
4. **监控日志**: 完整的日志记录系统
5. **错误处理**: 统一的错误码管理

## 依赖关系

- `git.inke.cn/inkelogic/daenerys/http/server`: HTTP服务框架
- `git.inke.cn/opd/activitys/inke.activity.service/act`: 活动服务基础库
- `git.inke.cn/opd/activitys/inke.activity.service/dao`: 数据访问层
- `git.inke.cn/opd/activitys/inke.activity.service/model`: 数据模型
- `github.com/json-iterator/go`: JSON处理库

## 部署环境

- **开发环境**: 支持测试工具和调试接口
- **生产环境**: 精简接口，优化性能
- **配置管理**: 通过活动管理后台动态配置