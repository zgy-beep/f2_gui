"""
基础工作器
~~~~~~~~~

提供下载工作器的基础类和通用功能。
"""

import asyncio
import traceback
from typing import Any, Dict, Optional

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

import f2
from f2.log.logger import logger
from f2.utils.conf_manager import ConfigManager
from f2.utils.utils import merge_config


def get_platform_config(platform: str) -> Dict[str, Any]:
    """
    获取平台配置，合并 app.yaml 中的配置

    Args:
        platform: 平台名称 (douyin, tiktok, weibo, twitter)

    Returns:
        Dict: 合并后的配置
    """
    try:
        # 读取 F2 主配置文件
        main_manager = ConfigManager(f2.APP_CONFIG_FILE_PATH)
        main_conf = main_manager.get_config(platform)
        return main_conf if main_conf else {}
    except Exception as e:
        logger.warning(f"无法读取 {platform} 配置: {e}")
        return {}


class BaseDownloadWorker(QObject):
    """下载工作器基类 - 提供通用下载功能"""

    # 信号
    started = pyqtSignal()
    progress = pyqtSignal(str, int, int)  # task_id, current, total
    status_changed = pyqtSignal(str, str)  # task_id, status
    message = pyqtSignal(str, str)  # task_id, message
    title_changed = pyqtSignal(str, str)  # task_id, new_title
    user_info_changed = pyqtSignal(str, str, str)  # task_id, nickname, user_id
    url_parsed = pyqtSignal(str, str)  # task_id, parsed_url
    finished = pyqtSignal(str)  # task_id
    error = pyqtSignal(str, str)  # task_id, error_message

    def __init__(
        self,
        task_id: str,
        platform: str,
        mode: str,
        url: str,
        config: Dict[str, Any],
    ):
        super().__init__()
        self.task_id = task_id
        self.platform = platform
        self.mode = mode
        self.url = url
        self.config = config
        self.is_running = False
        self._is_paused = False
        self.loop = None
        self.nickname = ""  # 用户昵称
        self.user_id = ""  # 用户ID
        self.video_count = 0  # 总视频数
        self.downloaded_count = 0  # 已下载数
        # 去重记录，避免同一任务重复输出相同的提示
        self._seen_urls = set()
        self._seen_user_ids = set()

    def _should_retry_empty_page(
        self,
        has_more: Optional[bool],
        next_cursor: Optional[int],
        last_next_cursor: Optional[int],
        retry_empty_pages: int,
        max_empty_retries: int,
    ) -> Optional[int]:
        """判断是否应该重试空页面"""
        if retry_empty_pages >= max_empty_retries:
            return None

        if has_more is True and next_cursor:
            return next_cursor
        if has_more is False and last_next_cursor:
            return last_next_cursor
        return None

    @pyqtSlot()
    def download(self):
        """开始下载 - Qt槽函数"""
        try:
            self.started.emit()
            self.is_running = True
            self.status_changed.emit(self.task_id, "downloading")

            # 创建新的事件循环
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)

            # 运行下载任务
            self.loop.run_until_complete(self._run_download())

            if self.is_running:  # 正常完成
                self.status_changed.emit(self.task_id, "completed")
            self.finished.emit(self.task_id)

        except Exception as e:
            error_msg = f"下载出错: {str(e)}"
            logger.error(f"{error_msg}\n{traceback.format_exc()}")
            self.error.emit(self.task_id, str(e))
            self.status_changed.emit(self.task_id, "failed")
            self.finished.emit(self.task_id)
        finally:
            self.is_running = False
            if self.loop:
                self.loop.close()

    async def _run_download(self):
        """执行实际的下载任务 - 子类需要实现"""
        raise NotImplementedError("子类必须实现 _run_download 方法")

    def _prepare_config(self) -> Dict[str, Any]:
        """准备下载配置 - 合并 F2 平台配置和 GUI 配置"""
        # 首先获取 F2 平台的默认配置（包含 cookie 等）
        platform_conf = get_platform_config(self.platform)

        # 合并 GUI 配置
        gui_conf = self.config.copy() if self.config else {}

        # 从 GUI 配置中提取特定设置
        gui_download = (
            gui_conf.get("download", {})
            if isinstance(gui_conf.get("download"), dict)
            else gui_conf
        )
        gui_cookies = gui_conf.get("cookies", {})
        gui_proxy = gui_conf.get("proxy", {})
        gui_time_filter = gui_conf.get("time_filter", {})

        # 平台配置优先，GUI 配置覆盖
        kwargs = merge_config(platform_conf, gui_download)

        # 设置必要的参数
        kwargs["mode"] = self.mode
        kwargs["url"] = self.url

        # 设置默认值
        kwargs["interval"] = "all"
        if "timeout" not in kwargs:
            kwargs["timeout"] = 30

        # 处理 GUI Cookie 覆盖（如果有设置）
        if self.platform in gui_cookies and gui_cookies[self.platform]:
            kwargs["cookie"] = gui_cookies[self.platform]
            logger.info(f"使用 GUI 配置的 {self.platform} Cookie")

        # 处理代理设置
        if gui_proxy.get("enabled") and gui_proxy.get("address"):
            proxy_address = gui_proxy["address"]
            kwargs["proxies"] = {
                "http://": proxy_address,
                "https://": proxy_address,
            }
            logger.info(f"使用 GUI 配置的代理: {proxy_address}")

        # 处理时间筛选（遵循核心 interval 逻辑）
        if gui_time_filter.get("enabled"):
            start_date = gui_time_filter.get("start_date", "")
            start_time = gui_time_filter.get("start_time", "00:00:00")
            end_date = gui_time_filter.get("end_date", "")
            end_time = gui_time_filter.get("end_time", "23:59:59")

            if start_date and end_date:
                interval = f"{start_date}|{end_date}"
                kwargs["interval"] = interval
                logger.info(f"启用时间筛选: {interval} ({start_time} ~ {end_time})")

        # 处理其他 GUI 配置
        if "naming_template" in gui_download:
            kwargs["naming"] = gui_download["naming_template"]
        if "path" in gui_download:
            kwargs["path"] = gui_download["path"]
        if "max_connections" in gui_download:
            kwargs["max_connections"] = gui_download["max_connections"]
        if "page_counts" in gui_download:
            kwargs["page_counts"] = gui_download["page_counts"]
        if "max_counts" in gui_download:
            kwargs["max_counts"] = gui_download["max_counts"]
        if "max_tasks" in gui_download:
            kwargs["max_tasks"] = gui_download["max_tasks"]
        if "max_retries" in gui_download:
            kwargs["max_retries"] = gui_download["max_retries"]
        if "timeout" in gui_download:
            kwargs["timeout"] = gui_download["timeout"]
        if "page_interval" in gui_download and isinstance(
            gui_download["page_interval"], (int, float)
        ):
            kwargs["timeout"] = gui_download["page_interval"]
            logger.info(f"翻页等待时间设置为: {gui_download['page_interval']} 秒")
        if "folderize" in gui_download:
            kwargs["folderize"] = gui_download["folderize"]
        if "lyric" in gui_download:
            kwargs["lyric"] = "yes" if gui_download["lyric"] else "no"

        # 设置 headers
        kwargs.setdefault("headers", {})

        return kwargs

    def pause(self):
        """暂停下载"""
        self._is_paused = True
        self.status_changed.emit(self.task_id, "paused")

    def resume(self):
        """继续下载"""
        self._is_paused = False
        self.status_changed.emit(self.task_id, "downloading")

    def stop(self):
        """停止下载"""
        self.is_running = False
        self._is_paused = False
