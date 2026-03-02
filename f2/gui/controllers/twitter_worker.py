"""
Twitter 下载工作器
~~~~~~~~~

处理 Twitter/X 平台的下载任务。
"""

from typing import Any, Dict

from f2.apps.twitter.utils import ClientConfManager
from f2.gui.controllers.base_worker import BaseDownloadWorker


class TwitterDownloadWorker(BaseDownloadWorker):
    """Twitter 下载工作器"""

    def _apply_platform_config(self, kwargs: Dict[str, Any]):
        """应用 Twitter 平台配置"""
        kwargs["headers"]["User-Agent"] = ClientConfManager.user_agent()
        kwargs["headers"]["Referer"] = ClientConfManager.referer()
        if "proxies" not in kwargs:
            kwargs["proxies"] = ClientConfManager.proxies()

    async def _run_download(self):
        """执行 Twitter 下载任务"""
        self.message.emit(self.task_id, f"开始下载: {self.url}")

        # 准备配置参数
        kwargs = self._prepare_config()

        # 应用 Twitter 平台配置
        self._apply_platform_config(kwargs)

        try:
            await self._download_twitter(kwargs)
        except Exception as e:
            self.message.emit(self.task_id, f"下载失败: {str(e)}")
            raise

    async def _download_twitter(self, kwargs: Dict[str, Any]):
        """下载 Twitter/X 内容"""
        from f2.apps.twitter.handler import TwitterHandler

        self.message.emit(self.task_id, "正在解析 Twitter 链接...")

        handler = TwitterHandler(kwargs)

        if self.mode == "one":
            self.message.emit(self.task_id, "正在下载单条推文...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_one_tweet()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "post":
            self.message.emit(self.task_id, "正在获取用户推文...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_tweet()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "like":
            self.message.emit(self.task_id, "正在获取喜欢的推文...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_like()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "bookmark":
            self.message.emit(self.task_id, "正在获取收藏的推文...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_bookmark()
            self.progress.emit(self.task_id, 100, 100)
        else:
            raise ValueError(f"Twitter 不支持的模式: {self.mode}")
