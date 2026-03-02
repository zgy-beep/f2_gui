"""
微博下载工作器
~~~~~~~~~

处理微博平台的下载任务。
"""

from typing import Any, Dict

from f2.apps.weibo.utils import ClientConfManager
from f2.gui.controllers.base_worker import BaseDownloadWorker


class WeiboDownloadWorker(BaseDownloadWorker):
    """微博下载工作器"""

    def _apply_platform_config(self, kwargs: Dict[str, Any]):
        """应用微博平台配置"""
        kwargs["headers"]["User-Agent"] = ClientConfManager.user_agent()
        kwargs["headers"]["Referer"] = ClientConfManager.referer()
        if "proxies" not in kwargs:
            kwargs["proxies"] = ClientConfManager.proxies()

    async def _run_download(self):
        """执行微博下载任务"""
        self.message.emit(self.task_id, f"开始下载: {self.url}")

        # 准备配置参数
        kwargs = self._prepare_config()

        # 应用微博平台配置
        self._apply_platform_config(kwargs)

        try:
            await self._download_weibo(kwargs)
        except Exception as e:
            self.message.emit(self.task_id, f"下载失败: {str(e)}")
            raise

    async def _download_weibo(self, kwargs: Dict[str, Any]):
        """下载微博内容"""
        from f2.apps.weibo.handler import WeiboHandler

        self.message.emit(self.task_id, "正在解析微博链接...")

        handler = WeiboHandler(kwargs)

        if self.mode == "one":
            self.message.emit(self.task_id, "正在下载单条微博...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_one_video()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "post":
            self.message.emit(self.task_id, "正在获取用户微博...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_weibo()
            self.progress.emit(self.task_id, 100, 100)
        else:
            raise ValueError(f"微博不支持的模式: {self.mode}")
