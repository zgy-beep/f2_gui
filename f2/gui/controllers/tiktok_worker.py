"""
TikTok 下载工作器
~~~~~~~~~

处理 TikTok 平台的下载任务。
"""

import sys
from typing import Any, Dict
from urllib.parse import quote

from f2.apps.tiktok.utils import ClientConfManager
from f2.gui.controllers.base_worker import BaseDownloadWorker
from f2.log.logger import logger


class TikTokDownloadWorker(BaseDownloadWorker):
    """TikTok 下载工作器"""

    def _apply_platform_config(self, kwargs: Dict[str, Any]):
        """应用 TikTok 平台配置"""
        kwargs["headers"]["User-Agent"] = ClientConfManager.user_agent()
        kwargs["headers"]["Referer"] = ClientConfManager.referer()
        if "proxies" not in kwargs:
            kwargs["proxies"] = ClientConfManager.proxies()

    async def _run_download(self):
        """执行 TikTok 下载任务"""
        self.message.emit(self.task_id, f"开始下载: {self.url}")

        # TikTok 特殊处理：在导入任何 TikTok 模块之前设置代理
        self._setup_tiktok_proxy_before_any_import()

        # 准备配置参数
        kwargs = self._prepare_config()

        # 刷新 TikTok tokens
        new_user_agent = await self._refresh_tiktok_tokens()
        if new_user_agent:
            kwargs["headers"]["User-Agent"] = new_user_agent
        else:
            # 应用 TikTok 平台配置
            self._apply_platform_config(kwargs)

        try:
            await self._download_tiktok(kwargs)
        except Exception as e:
            self.message.emit(self.task_id, f"下载失败: {str(e)}")
            raise

    def _setup_tiktok_proxy_before_any_import(self):
        """在导入任何 TikTok 模块之前设置代理"""
        gui_conf = self.config.copy() if self.config else {}
        gui_proxy = gui_conf.get("proxy", {})

        if gui_proxy.get("enabled") and gui_proxy.get("address"):
            proxy_address = gui_proxy["address"]
            proxies = {
                "http://": proxy_address,
                "https://": proxy_address,
            }
            logger.info(f"TikTok 预设置代理: {proxy_address}")
            self._setup_tiktok_proxy_before_import(proxies)
        else:
            logger.debug("TikTok: 未配置代理，将使用配置文件中的代理设置")

    def _setup_tiktok_proxy_before_import(self, proxies: dict):
        """在导入 TikTok 模块前设置代理配置"""
        try:
            # 检查 TikTok 模块是否已经被导入
            if "f2.apps.tiktok.utils" in sys.modules:
                self._update_tiktok_proxy_after_import(proxies)
                return

            # 模块尚未导入，需要 patch ConfigManager
            from f2.utils.conf_manager import ConfigManager

            # 保存原始方法
            if not hasattr(ConfigManager, "_original_load_config"):
                ConfigManager._original_load_config = ConfigManager.load_config

            # 创建 patched 方法
            def patched_load_config(self):
                config = ConfigManager._original_load_config(self)
                # 注入 TikTok 代理
                if config and "f2" in config and "tiktok" in config["f2"]:
                    config["f2"]["tiktok"]["proxies"] = proxies
                    logger.debug(f"ConfigManager: 已注入 TikTok 代理 {proxies}")
                return config

            # 应用 patch
            ConfigManager.load_config = patched_load_config
            logger.info(f"已 patch ConfigManager 以注入 TikTok 代理: {proxies}")

        except Exception as e:
            logger.warning(f"设置 TikTok 代理失败: {e}")
            import traceback

            traceback.print_exc()

    def _update_tiktok_proxy_after_import(self, proxies: dict):
        """在 TikTok 模块已导入后更新代理配置"""
        try:
            from f2.apps.tiktok.utils import ClientConfManager as TiktokClientConf
            from f2.apps.tiktok.utils import DeviceIdManager as TiktokDeviceIdManager
            from f2.apps.tiktok.utils import TokenManager as TiktokTokenManager

            # 更新配置
            TiktokClientConf.tiktok_conf["proxies"] = proxies
            TiktokTokenManager.proxies = proxies
            TiktokDeviceIdManager.proxies = proxies

            # 尝试重新生成 msToken
            try:
                new_mstoken = TiktokTokenManager.gen_real_msToken()
                TiktokDeviceIdManager._MSTOKEN = new_mstoken
                TiktokDeviceIdManager._DEVICE_ID_HEADERS["Cookie"] = (
                    f"msToken={new_mstoken}"
                )
                logger.info(f"已重新生成 TikTok msToken")
            except Exception as token_err:
                logger.warning(
                    f"重新生成 msToken 失败（将在后续请求中重试）: {token_err}"
                )

            logger.info(f"已更新已加载的 TikTok 模块代理配置: {proxies}")

        except Exception as e:
            logger.warning(f"更新 TikTok 模块代理配置失败: {e}")

    async def _refresh_tiktok_tokens(self):
        """刷新 TikTok 的 device_id、msToken 和浏览器指纹信息"""
        try:
            from f2.apps.tiktok import model as tiktok_model
            from f2.apps.tiktok.utils import DeviceIdManager, TokenManager

            self.message.emit(self.task_id, "正在刷新 TikTok 认证信息...")

            # 更新浏览器版本信息
            new_chrome_version = "142.0.0.0"
            new_user_agent = f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{new_chrome_version} Safari/537.36"
            new_browser_version = f"5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/{new_chrome_version} Safari/537.36"

            # 更新 ClientConfManager 中的浏览器配置
            if "browser" in ClientConfManager.tiktok_conf.get("BaseRequestModel", {}):
                ClientConfManager.tiktok_conf["BaseRequestModel"]["browser"][
                    "version"
                ] = new_browser_version
            if "headers" in ClientConfManager.tiktok_conf:
                ClientConfManager.tiktok_conf["headers"]["User-Agent"] = new_user_agent

            # 更新模型中的 browser_version 默认值
            models_to_update = [
                tiktok_model.BaseRequestModel,
                tiktok_model.UserProfile,
                tiktok_model.UserPost,
                tiktok_model.UserLike,
                tiktok_model.UserCollect,
                tiktok_model.UserPlayList,
                tiktok_model.UserMix,
                tiktok_model.PostDetail,
                tiktok_model.PostComment,
                tiktok_model.PostSearch,
                tiktok_model.UserLive,
                tiktok_model.CheckLiveAlive,
            ]

            # URL 编码的浏览器版本
            encoded_browser_version = quote(new_browser_version, safe="")

            for model_class in models_to_update:
                try:
                    if "browser_version" in model_class.model_fields:
                        model_class.model_fields["browser_version"].default = (
                            encoded_browser_version
                        )
                except Exception as e:
                    logger.debug(
                        f"更新 {model_class.__name__}.browser_version 失败: {e}"
                    )

            logger.info(f"已更新浏览器版本为 Chrome {new_chrome_version}")

            # 生成新的 device_id
            device_info = await DeviceIdManager.gen_device_id(full_cookie=False)
            new_device_id = device_info.get("deviceId")

            if new_device_id:
                ClientConfManager.tiktok_conf["BaseRequestModel"]["device"][
                    "id"
                ] = new_device_id

                old_default = tiktok_model.BaseRequestModel.model_fields[
                    "device_id"
                ].default

                for model_class in models_to_update:
                    try:
                        if "device_id" in model_class.model_fields:
                            model_class.model_fields["device_id"].default = (
                                new_device_id
                            )
                    except Exception as e:
                        logger.debug(f"更新 {model_class.__name__}.device_id 失败: {e}")

                logger.info(
                    f"已刷新 TikTok device_id: {old_default} -> {new_device_id}"
                )
                self.message.emit(
                    self.task_id, f"已刷新 device_id: {new_device_id[:10]}..."
                )

            # 生成新的 msToken
            try:
                new_msToken = TokenManager.gen_real_msToken()
                if new_msToken and len(new_msToken) == 148:
                    for model_class in models_to_update:
                        try:
                            if "msToken" in model_class.model_fields:
                                model_class.model_fields["msToken"].default = (
                                    new_msToken
                                )
                        except Exception as e:
                            logger.debug(
                                f"更新 {model_class.__name__}.msToken 失败: {e}"
                            )

                    logger.info(f"已刷新 TikTok msToken: {new_msToken[:20]}...")
                    self.message.emit(
                        self.task_id, f"已刷新 msToken: {new_msToken[:15]}..."
                    )
            except Exception as e:
                logger.warning(f"刷新 msToken 失败: {e}，将使用默认值")

            # 重建所有模型
            for model_class in models_to_update:
                try:
                    model_class.model_rebuild(force=True)
                except Exception as e:
                    logger.debug(f"重建 {model_class.__name__} 失败: {e}")

            return new_user_agent

        except Exception as e:
            logger.warning(f"刷新 TikTok 认证信息失败: {e}")
            import traceback

            traceback.print_exc()
            return None

    async def _download_tiktok(self, kwargs: Dict[str, Any]):
        """下载 TikTok 内容"""
        from f2.apps.tiktok.handler import TiktokHandler

        self.message.emit(self.task_id, "正在解析 TikTok 链接...")

        handler = TiktokHandler(kwargs)

        if self.mode == "one":
            self.message.emit(self.task_id, "正在下载单个视频...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_one_video()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "post":
            self.message.emit(self.task_id, "正在获取用户主页作品...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_post()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "like":
            self.message.emit(self.task_id, "正在获取喜欢的作品...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_like()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "collect":
            self.message.emit(self.task_id, "正在获取收藏的作品...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_collect()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "mix":
            self.message.emit(self.task_id, "正在获取合集作品...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_mix()
            self.progress.emit(self.task_id, 100, 100)
        elif self.mode == "live":
            self.message.emit(self.task_id, "正在获取直播...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_live()
            self.progress.emit(self.task_id, 100, 100)
        else:
            raise ValueError(f"TikTok 不支持的模式: {self.mode}")
