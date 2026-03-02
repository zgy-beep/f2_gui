"""
下载控制器
~~~~~~~~~

管理下载任务的控制器，支持多平台下载。
采用 QThread + asyncio 模式处理异步下载任务。
"""

from typing import Any, Dict, List, Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from f2.gui.controllers.base_worker import BaseDownloadWorker
from f2.gui.controllers.douyin_worker import DouyinDownloadWorker
from f2.gui.controllers.tiktok_worker import TikTokDownloadWorker
from f2.gui.controllers.twitter_worker import TwitterDownloadWorker
from f2.gui.controllers.weibo_worker import WeiboDownloadWorker
from f2.log.logger import logger


class DownloadTask:
    """下载任务封装"""

    def __init__(self, task_id: str):
        self.task_id = task_id
        self.thread: Optional[QThread] = None
        self.worker: Optional[BaseDownloadWorker] = None


class DownloadController(QObject):
    """下载控制器 - 管理所有下载任务"""

    # 信号
    task_added = pyqtSignal(str)  # task_id
    task_removed = pyqtSignal(str)  # task_id
    task_progress = pyqtSignal(str, int, int)  # task_id, current, total
    task_status_changed = pyqtSignal(str, str)  # task_id, status
    task_message = pyqtSignal(str, str)  # task_id, message
    task_title_changed = pyqtSignal(str, str)  # task_id, new_title
    task_user_info_changed = pyqtSignal(str, str, str)  # task_id, nickname, user_id
    task_url_parsed = pyqtSignal(str, str)  # task_id, parsed_url
    task_finished = pyqtSignal(str)  # task_id
    task_completed = pyqtSignal(str, str)  # task_id, nickname
    task_error = pyqtSignal(str, str)  # task_id, error_message

    def __init__(self):
        super().__init__()
        self._tasks: Dict[str, DownloadTask] = {}

    def _create_worker(
        self,
        task_id: str,
        platform: str,
        mode: str,
        url: str,
        config: Dict[str, Any],
    ) -> BaseDownloadWorker:
        """根据平台创建对应的工作器"""
        if platform == "douyin":
            return DouyinDownloadWorker(task_id, platform, mode, url, config)
        elif platform == "tiktok":
            return TikTokDownloadWorker(task_id, platform, mode, url, config)
        elif platform == "weibo":
            return WeiboDownloadWorker(task_id, platform, mode, url, config)
        elif platform == "twitter":
            return TwitterDownloadWorker(task_id, platform, mode, url, config)
        else:
            raise ValueError(f"不支持的平台: {platform}")

    def start_download(
        self,
        task_id: str,
        platform: str,
        mode: str,
        url: str,
        config: Dict[str, Any],
    ) -> bool:
        """
        开始下载任务

        Args:
            task_id: 任务ID
            platform: 平台名称 (douyin, tiktok, weibo, twitter)
            mode: 下载模式 (one, post, like, etc.)
            url: 下载链接
            config: 配置参数

        Returns:
            bool: 是否成功启动
        """
        if task_id in self._tasks:
            logger.warning(f"任务 {task_id} 已存在")
            return False

        # 创建任务
        task = DownloadTask(task_id)

        # 创建线程和工作器
        task.thread = QThread()
        task.worker = self._create_worker(task_id, platform, mode, url, config)

        # 移动工作器到线程
        task.worker.moveToThread(task.thread)

        # 连接信号
        task.thread.started.connect(task.worker.download)
        task.worker.progress.connect(self._on_progress)
        task.worker.status_changed.connect(self._on_status_changed)
        task.worker.message.connect(self._on_message)
        task.worker.title_changed.connect(self._on_title_changed)
        task.worker.user_info_changed.connect(self._on_user_info_changed)
        task.worker.url_parsed.connect(self._on_url_parsed)
        task.worker.finished.connect(lambda tid: self._on_finished(tid))
        task.worker.error.connect(self._on_error)

        # 线程完成时清理
        task.worker.finished.connect(task.thread.quit)
        task.thread.finished.connect(lambda: self._cleanup_task(task_id))

        # 保存并启动
        self._tasks[task_id] = task
        task.thread.start()

        self.task_added.emit(task_id)
        logger.info(f"任务 {task_id} 已启动: {platform}/{mode} - {url}")
        return True

    def pause_download(self, task_id: str):
        """暂停下载"""
        if task_id in self._tasks and self._tasks[task_id].worker:
            self._tasks[task_id].worker.pause()
            logger.info(f"任务 {task_id} 已暂停")

    def resume_download(self, task_id: str):
        """继续下载"""
        if task_id in self._tasks and self._tasks[task_id].worker:
            self._tasks[task_id].worker.resume()
            logger.info(f"任务 {task_id} 已继续")

    def cancel_download(self, task_id: str):
        """取消下载"""
        if task_id in self._tasks:
            task = self._tasks[task_id]
            if task.worker:
                task.worker.stop()
            if task.thread and task.thread.isRunning():
                task.thread.quit()
                task.thread.wait(3000)
            self._cleanup_task(task_id)
            self.task_removed.emit(task_id)
            logger.info(f"任务 {task_id} 已取消")

    def _on_progress(self, task_id: str, current: int, total: int):
        """进度更新"""
        self.task_progress.emit(task_id, current, total)

    def _on_status_changed(self, task_id: str, status: str):
        """状态变化"""
        self.task_status_changed.emit(task_id, status)

    def _on_message(self, task_id: str, message: str):
        """消息通知"""
        self.task_message.emit(task_id, message)

    def _on_title_changed(self, task_id: str, new_title: str):
        """标题变化"""
        self.task_title_changed.emit(task_id, new_title)

    def _on_user_info_changed(self, task_id: str, nickname: str, user_id: str):
        """用户信息变化"""
        self.task_user_info_changed.emit(task_id, nickname, user_id)

    def _on_url_parsed(self, task_id: str, parsed_url: str):
        """URL解析完成"""
        self.task_url_parsed.emit(task_id, parsed_url)

    def _on_finished(self, task_id: str):
        """任务完成"""
        # 获取用户名用于日志
        nickname = ""
        if task_id in self._tasks and self._tasks[task_id].worker:
            nickname = self._tasks[task_id].worker.nickname

        if nickname:
            logger.info(f"✅ 下载完成: {nickname}")
        else:
            logger.info(f"✅ 任务 {task_id} 完成")

        self.task_finished.emit(task_id)
        self.task_completed.emit(task_id, nickname)

    def _on_error(self, task_id: str, error: str):
        """任务出错"""
        logger.error(f"任务 {task_id} 出错: {error}")
        self.task_error.emit(task_id, error)

    def _cleanup_task(self, task_id: str):
        """清理任务"""
        if task_id in self._tasks:
            task = self._tasks.pop(task_id)
            if task.worker:
                task.worker.deleteLater()
            if task.thread:
                task.thread.deleteLater()

    def get_active_tasks(self) -> List[str]:
        """获取活动任务列表"""
        return list(self._tasks.keys())

    def cleanup(self):
        """清理所有任务"""
        for task_id in list(self._tasks.keys()):
            self.cancel_download(task_id)
