# 下载控制器模块结构

## 概述

下载控制器模块已重构为多个独立文件，提高代码的可维护性和可扩展性。所有平台工作器统一使用 F2 核心的 `ClientConfManager` 管理配置。

## 最新更新 (2026-02-05)

### ✨ 配置管理重构
- **统一配置源**: 所有平台工作器现在直接使用 F2 核心的 `ClientConfManager`
- **移除重复代码**: 每个 worker 不再重复导入和设置 headers/proxies
- **新增方法**: 每个平台 worker 添加 `_apply_platform_config()` 方法
- **配置流程**: `_prepare_config()` (基类) → `_apply_platform_config()` (子类) → F2 Handler

### 配置层级
```
GUI 配置 (gui_config.json)
    ↓
BaseDownloadWorker._prepare_config()  # 合并 GUI + F2 配置
    ↓
PlatformWorker._apply_platform_config()  # 应用平台特定配置
    ↓
ClientConfManager (F2 核心)  # 读取 app.yaml
    ↓
F2 Handler (执行下载)
```

## 文件结构

```
f2/gui/controllers/
├── __init__.py                    # 模块导出
├── download_controller.py         # 主控制器（任务管理）
├── base_worker.py                 # 基础工作器（抽象类）
├── douyin_worker.py              # 抖音下载工作器
├── tiktok_worker.py              # TikTok 下载工作器
├── weibo_worker.py               # 微博下载工作器
├── twitter_worker.py             # Twitter 下载工作器
├── url_parser.py                 # URL 解析工作器
└── download_controller_old.py    # 旧版本备份
```

## 模块职责

### `download_controller.py` - 主控制器
- **职责**: 管理所有下载任务的生命周期
- **功能**:
  - 创建和启动下载任务
  - 暂停/继续/取消任务
  - 信号转发和任务清理
  - 任务列表管理

### `base_worker.py` - 基础工作器
- **职责**: 提供所有平台工作器的公共基类
- **功能**:
  - 定义通用信号（进度、状态、消息等）
  - 配置合并逻辑（GUI 配置 + F2 平台配置）
  - 通用方法（暂停、继续、停止）
  - 空页重试逻辑

### `douyin_worker.py` - 抖音工作器
- **职责**: 处理抖音平台的下载任务
- **配置方法**: `_apply_platform_config()` - 调用 `ClientConfManager` 获取 User-Agent、Referer、Proxies
- **功能**:
  - URL 类型检测（视频/用户/合集/直播）
  - 用户主页作品下载（带详细进度）
  - 支持 sec_user_id 直接输入
  - 时间区间过滤（遵循 F2 核心 interval 逻辑）

### `tiktok_worker.py` - TikTok 工作器
- **职责**: 处理 TikTok 平台的下载任务
- **配置方法**: `_apply_platform_config()` - 调用 `ClientConfManager` 获取配置
- **功能**:
  - 代理配置（模块加载前注入）
  - Token 刷新（device_id、msToken、浏览器指纹）
  - 多种下载模式（单视频、用户作品、喜欢、收藏、合集、直播）

### `weibo_worker.py` - 微博工作器
- **职责**: 处理微博平台的下载任务
- **配置方法**: `_apply_platform_config()` - 调用 `ClientConfManager` 获取配置
- **功能**:
  - 单条微博下载
  - 用户微博列表下载

### `twitter_worker.py` - Twitter 工作器
- **职责**: 处理 Twitter/X 平台的下载任务
- **配置方法**: `_apply_platform_config()` - 调用 `ClientConfManager` 获取配置
- **功能**:
  - 单条推文下载
  - 用户推文列表、喜欢、收藏下载

### `url_parser.py` - URL 解析器
- **职责**: 预解析 URL（不调用 API）
- **功能**:
  - 提取有效 URL
  - 检测 URL 类型（轻量级）
  - 获取用户 ID（仅抖音）
  - 从本地数据库获取昵称

## 类继承关系

```
QObject
├── DownloadController (主控制器)
├── UrlParseWorker (URL 解析器)
└── BaseDownloadWorker (基础工作器)
    ├── DouyinDownloadWorker (抖音)
    ├── TikTokDownloadWorker (TikTok)
    ├── WeiboDownloadWorker (微博)
    └── TwitterDownloadWorker (Twitter)
```

## 信号系统

### 主控制器信号（DownloadController）
```python
task_added = pyqtSignal(str)                    # task_id
task_removed = pyqtSignal(str)                  # task_id
task_progress = pyqtSignal(str, int, int)       # task_id, current, total
task_status_changed = pyqtSignal(str, str)      # task_id, status
task_message = pyqtSignal(str, str)             # task_id, message
task_title_changed = pyqtSignal(str, str)       # task_id, new_title
task_user_info_changed = pyqtSignal(str, str, str)  # task_id, nickname, user_id
task_url_parsed = pyqtSignal(str, str)          # task_id, parsed_url
task_finished = pyqtSignal(str)                 # task_id
task_completed = pyqtSignal(str, str)           # task_id, nickname
task_error = pyqtSignal(str, str)               # task_id, error_message
```

### 工作器信号（BaseDownloadWorker 及子类）
```python
started = pyqtSignal()
progress = pyqtSignal(str, int, int)            # task_id, current, total
status_changed = pyqtSignal(str, str)           # task_id, status
message = pyqtSignal(str, str)                  # task_id, message
title_changed = pyqtSignal(str, str)            # task_id, new_title
user_info_changed = pyqtSignal(str, str, str)   # task_id, nickname, user_id
url_parsed = pyqtSignal(str, str)               # task_id, parsed_url
finished = pyqtSignal(str)                      # task_id
error = pyqtSignal(str, str)                    # task_id, error_message
```

## 使用示例

```python
from f2.gui.controllers import DownloadController

# 创建控制器
controller = DownloadController()

# 连接信号
controller.task_progress.connect(on_progress)
controller.task_message.connect(on_message)
controller.task_completed.connect(on_completed)

# 启动下载
controller.start_download(
    task_id="task_001",
    platform="douyin",
    mode="post",
    url="https://www.douyin.com/user/xxx",
    config={
        "download": {"path": "downloads", "max_counts": 100},
        "cookies": {"douyin": "cookie_string"},
        "proxy": {"enabled": True, "address": "http://127.0.0.1:7890"},
        "time_filter": {
            "enabled": True,
            "start_date": "2025-01-01",
            "end_date": "2026-02-05"
        }
    }
)
```

## 扩展新平台

要添加新平台支持，只需：

1. 创建新的工作器文件（如 `newplatform_worker.py`）
2. 继承 `BaseDownloadWorker`
3. 实现 `_run_download()` 方法
4. 实现 `_apply_platform_config()` 方法（使用该平台的 ClientConfManager）
5. 在 `download_controller.py` 的 `_create_worker()` 中添加分支
6. 在 `__init__.py` 中导出

示例：

```python
# newplatform_worker.py
from typing import Any, Dict

from f2.apps.newplatform.utils import ClientConfManager
from f2.gui.controllers.base_worker import BaseDownloadWorker


class NewPlatformDownloadWorker(BaseDownloadWorker):
    """新平台下载工作器"""

    def _apply_platform_config(self, kwargs: Dict[str, Any]):
        """应用新平台配置"""
        kwargs["headers"]["User-Agent"] = ClientConfManager.user_agent()
        kwargs["headers"]["Referer"] = ClientConfManager.referer()
        if "proxies" not in kwargs:
            kwargs["proxies"] = ClientConfManager.proxies()

    async def _run_download(self):
        """执行下载任务"""
        self.message.emit(self.task_id, f"开始下载: {self.url}")
        
        # 准备配置
        kwargs = self._prepare_config()
        
        # 应用平台配置
        self._apply_platform_config(kwargs)
        
        try:
            await self._download_newplatform(kwargs)
        except Exception as e:
            self.message.emit(self.task_id, f"下载失败: {str(e)}")
            raise

    async def _download_newplatform(self, kwargs: Dict[str, Any]):
        """下载新平台内容"""
        from f2.apps.newplatform.handler import NewPlatformHandler
        
        handler = NewPlatformHandler(kwargs)
        
        if self.mode == "one":
            await handler.handle_one()
        elif self.mode == "post":
            await handler.handle_user_post()
```

### 关键点
- ✅ **必须实现** `_apply_platform_config()` - 统一配置管理
- ✅ **使用 ClientConfManager** - 不要手动设置 headers
- ✅ **遵循核心配置** - User-Agent、Referer、Proxies 从 F2 配置读取
3. 实现 `_run_download()` 方法
4. 在 `download_controller.py` 的 `_create_worker()` 中添加分支
5. 在 `__init__.py` 中导出

示例：

```python
# new_platform_worker.py
from f2.gui.controllers.base_worker import BaseDownloadWorker

class NewPlatformDownloadWorker(BaseDownloadWorker):
    async def _run_download(self):
        kwargs = self._prepare_config()
        
        # 设置平台特定配置
        from f2.apps.newplatform.utils import ClientConfManager
        kwargs["headers"]["User-Agent"] = ClientConfManager.user_agent()
        
        # 调用平台处理器
        from f2.apps.newplatform.handler import NewPlatformHandler
        handler = NewPlatformHandler(kwargs)
        
        if self.mode == "one":
            await handler.handle_one()
        elif self.mode == "post":
            await handler.handle_user_post()
```

## 迁移说明

### 从旧版本迁移
旧的 `download_controller.py` 已备份为 `download_controller_old.py`。

新版本**完全兼容**旧的调用方式：
```python
# 旧代码无需修改
from f2.gui.controllers import DownloadController
controller = DownloadController()
controller.start_download(...)
```

### 主要变化
1. **文件拆分**: 单文件 → 多文件模块化
2. **类继承**: 引入 `BaseDownloadWorker` 基类
3. **职责分离**: 主控制器只管任务，工作器负责下载
4. **可扩展性**: 新增平台只需添加新的工作器类

## 优势

1. **模块化**: 每个平台独立文件，职责清晰
2. **可维护性**: 代码量减少，易于定位问题
3. **可扩展性**: 新增平台无需修改现有代码
4. **可测试性**: 每个模块可独立测试
5. **代码复用**: 公共逻辑提取到基类
6. **向后兼容**: 对外接口保持不变

## 注意事项

1. **导入路径**: 从 `f2.gui.controllers` 导入，自动选择正确的类
2. **信号连接**: 主控制器的信号会自动转发工作器信号
3. **配置合并**: GUI 配置和 F2 平台配置会自动合并
4. **错误处理**: 每个工作器都有完整的异常处理
5. **资源清理**: 任务完成后会自动清理线程和工作器

## 性能优化

- **异步架构**: 使用 asyncio + QThread
- **信号去重**: 避免重复输出相同信息（`_seen_urls`, `_seen_user_ids`）
- **空页重试**: 处理 API 偶发空页问题（最多重试 1 次）
- **进度反馈**: 实时更新下载进度和状态

## 故障排查

### 问题：导入失败
```python
# 检查是否所有文件都存在
import os
print(os.listdir('f2/gui/controllers'))
```

### 问题：某平台下载失败
```python
# 直接测试对应的工作器
from f2.gui.controllers.douyin_worker import DouyinDownloadWorker
worker = DouyinDownloadWorker("test", "douyin", "post", "url", {})
# 查看日志排查问题
```

### 问题：信号未触发
```python
# 确保信号已连接
controller.task_message.connect(lambda tid, msg: print(f"{tid}: {msg}"))
```

---

**最后更新**: 2026-02-05  
**维护者**: F2 GUI Team
