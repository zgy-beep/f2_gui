# -*- coding:utf-8 -*-
# @Information  :
# @Author       : ZGY
# @Date         : 2026-02-05 14:29:41
# @FilePath     : /f2_gui/f2/gui/controllers/douyin_worker.py
# @LastEditTime : 2026-02-05 15:42:10

"""
抖音下载工作器
~~~~~~~~~

处理抖音平台的下载任务。
"""

from typing import Any, Dict, Optional

from f2.apps.douyin.utils import ClientConfManager
from f2.gui.controllers.base_worker import BaseDownloadWorker
from f2.gui.utils.user_folder_map import update_nickname
from f2.log.logger import logger
from f2.utils.utils import extract_valid_urls


class DouyinDownloadWorker(BaseDownloadWorker):
    """抖音下载工作器"""

    def _apply_platform_config(self, kwargs: Dict[str, Any]):
        """应用抖音平台配置"""
        kwargs["headers"]["User-Agent"] = ClientConfManager.user_agent()
        kwargs["headers"]["Referer"] = ClientConfManager.referer()
        if "proxies" not in kwargs:
            kwargs["proxies"] = ClientConfManager.proxies()

    async def _run_download(self):
        """执行抖音下载任务"""
        self.message.emit(self.task_id, f"开始下载: {self.url}")

        kwargs = self._prepare_config()
        self._apply_platform_config(kwargs)

        try:
            await self._download_douyin(kwargs)
        except Exception as e:
            self.message.emit(self.task_id, f"下载失败: {str(e)}")
            raise

    async def _detect_douyin_url_type(self, url: str) -> str:
        """检测抖音 URL 类型

        Returns:
            str: "video" | "user" | "mix" | "live" | "unknown"
        """
        import httpx

        try:
            # 获取代理配置
            proxy_config = ClientConfManager.proxies()
            proxy = None
            if proxy_config:
                proxy = (
                    proxy_config.get("http://")
                    or proxy_config.get("https://")
                    or proxy_config.get("all://")
                )
            headers = {"User-Agent": ClientConfManager.user_agent()}

            async with httpx.AsyncClient(proxy=proxy, headers=headers) as client:
                response = await client.get(url, follow_redirects=True, timeout=15)
                final_url = str(response.url)

                # 检测 URL 类型
                if "/video/" in final_url or "/note/" in final_url:
                    return "video"
                elif (
                    "/share/user/" in final_url
                    or "sec_uid=" in final_url
                    or "/user/" in final_url
                ):
                    return "user"
                elif "/collection/" in final_url:
                    return "mix"
                elif "/live/" in final_url or "webcast" in final_url:
                    return "live"
                else:
                    # 重定向后仍无法识别，尝试 WebCastIdFetcher 判断是否直播链接
                    try:
                        from f2.apps.douyin.utils import WebCastIdFetcher

                        webcast_id = await WebCastIdFetcher.get_webcast_id(url)
                        if webcast_id:
                            return "live"
                    except Exception:
                        pass
                    return "unknown"
        except Exception as e:
            logger.warning(f"URL 类型检测失败: {e}")
            # 检测失败时也尝试 WebCastIdFetcher
            try:
                from f2.apps.douyin.utils import WebCastIdFetcher

                webcast_id = await WebCastIdFetcher.get_webcast_id(url)
                if webcast_id:
                    return "live"
            except Exception:
                pass
            return "unknown"

    async def _download_douyin(self, kwargs: Dict[str, Any]):
        """下载抖音内容"""
        from f2.apps.douyin.handler import DouyinHandler

        self.message.emit(self.task_id, "正在解析抖音链接...")

        # 从分享文本中提取有效URL
        raw_url = kwargs.get("url", "")
        valid_url = extract_valid_urls(raw_url)
        if valid_url:
            kwargs["url"] = valid_url
            if valid_url not in self._seen_urls:
                self._seen_urls.add(valid_url)
                self.message.emit(self.task_id, f"提取到链接: {valid_url}")
        else:
            self.message.emit(self.task_id, f"使用原始链接: {raw_url}")
            valid_url = raw_url

        # 智能检测 URL 类型
        url_type = await self._detect_douyin_url_type(valid_url)
        self.message.emit(self.task_id, f"检测到链接类型: {url_type}")

        # 根据 URL 类型设置下载模式
        mode = url_type

        if mode == "post" or mode == "user":
            # 用户主页作品下载
            await self._download_douyin_user_posts(kwargs)

        elif mode == "music":
            handler = DouyinHandler(kwargs)
            self.message.emit(self.task_id, "正在获取音乐收藏...")
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_music_collection()
            self.progress.emit(self.task_id, 100, 100)

        elif mode == "live":
            import f2.apps.douyin.handler as douyin_handler_module
            from f2.apps.douyin.db import AsyncUserDB
            from f2.apps.douyin.dl import DouyinDownloader
            from f2.apps.douyin.utils import WebCastIdFetcher

            handler = DouyinHandler(kwargs)
            downloader = DouyinDownloader(kwargs)

            self.message.emit(self.task_id, "正在获取直播...")
            self.progress.emit(self.task_id, -1, 100)

            try:
                # 获取直播ID（可能是webcast_id或room_id）
                url = kwargs.get("url")
                webcast_id = await WebCastIdFetcher.get_webcast_id(url)

                self.message.emit(self.task_id, f"获取到直播ID: {webcast_id}")

                # 保存原始logger
                from f2.log.logger import logger as original_logger_ref

                original_logger = original_logger_ref

                # 创建容错的logger包装器
                class FaultTolerantLogger:
                    def __init__(self, base_logger):
                        self.base_logger = base_logger

                    def info(self, msg, *args, **kwargs):
                        try:
                            return self.base_logger.info(msg, *args, **kwargs)
                        except Exception as e:
                            # 捕获logger内的异常，不再抛出
                            pass

                    def warning(self, msg, *args, **kwargs):
                        try:
                            return self.base_logger.warning(msg, *args, **kwargs)
                        except Exception:
                            pass

                    def debug(self, msg, *args, **kwargs):
                        try:
                            return self.base_logger.debug(msg, *args, **kwargs)
                        except Exception:
                            pass

                    def error(self, msg, *args, **kwargs):
                        try:
                            return self.base_logger.error(msg, *args, **kwargs)
                        except Exception:
                            pass

                    def __getattr__(self, name):
                        return getattr(self.base_logger, name)

                # 临时替换logger，让F2核心使用容错的logger
                safe_logger = FaultTolerantLogger(original_logger)
                douyin_handler_module.logger = safe_logger

                try:
                    live = None
                    is_room_id = len(webcast_id) == 19 and webcast_id.isdigit()

                    if is_room_id:
                        self.message.emit(
                            self.task_id, "识别为房间ID，使用room_id接口..."
                        )
                        try:
                            from f2.apps.douyin.filter import UserLive2Filter

                            original_live_title_raw = UserLive2Filter.live_title_raw
                            original_resolution_name = UserLive2Filter.resolution_name

                            def _safe_live_title_raw(self):
                                value = self._get_attr_value("$.data.room.title")
                                return "" if value is None else value

                            def _safe_resolution_name(self):
                                value = self._get_attr_value(
                                    "$.data.room.stream_url.resolution_name"
                                )
                                return value or {}

                            UserLive2Filter.live_title_raw = property(
                                _safe_live_title_raw
                            )
                            UserLive2Filter.resolution_name = property(
                                _safe_resolution_name
                            )

                            try:
                                live = await handler.fetch_user_live_videos_by_room_id(
                                    webcast_id
                                )
                            finally:
                                UserLive2Filter.live_title_raw = original_live_title_raw
                                UserLive2Filter.resolution_name = (
                                    original_resolution_name
                                )

                            parsed_webcast_id = getattr(live, "web_rid", None)
                            if parsed_webcast_id:
                                webcast_id = parsed_webcast_id
                                self.message.emit(
                                    self.task_id, f"解析得到webcast_id: {webcast_id}"
                                )

                            self.message.emit(
                                self.task_id,
                                f"成功获取直播信息 - 用户: {getattr(live, 'nickname_raw', '未知') or '未知'}",
                            )
                        except Exception as crawler_error:
                            logger.error(f"room_id接口获取异常: {crawler_error}")
                    else:
                        try:
                            live = await handler.fetch_user_live_videos(webcast_id)
                        except Exception as fetch_error:
                            logger.debug(f"标准方法异常: {fetch_error}")
                finally:
                    # 恢复原始logger
                    douyin_handler_module.logger = original_logger

                if not live:
                    self.message.emit(self.task_id, "无法获取直播信息")
                    self.progress.emit(self.task_id, 100, 100)
                    return

                try:
                    live_status = getattr(live, "live_status", None)
                    if (
                        live_status is None
                        and getattr(live, "status", None) is not None
                    ):
                        live_status = getattr(live, "status")
                    if live_status != 2:
                        self.message.emit(self.task_id, "直播未开播或已结束")
                        self.progress.emit(self.task_id, 100, 100)
                        return
                except Exception as e:
                    logger.warning(f"检查直播状态异常: {e}")

                # 检查下载路径可写性
                try:
                    import os
                    from pathlib import Path

                    download_path = kwargs.get("path")
                    if download_path:
                        base_dir = Path(download_path)
                        base_dir.mkdir(parents=True, exist_ok=True)
                        if not os.access(str(base_dir), os.W_OK):
                            self.message.emit(
                                self.task_id,
                                f"下载路径无写入权限: {base_dir}",
                            )
                            self.progress.emit(self.task_id, 100, 100)
                            return
                except Exception as e:
                    self.message.emit(
                        self.task_id, f"下载路径不可用: {kwargs.get('path')}"
                    )
                    logger.warning(f"下载路径检查失败: {e}")
                    self.progress.emit(self.task_id, 100, 100)
                    return

                # 获取用户路径
                try:
                    sec_user_id = getattr(live, "sec_uid", None) or getattr(
                        live, "sec_user_id", None
                    )
                    if not sec_user_id:
                        sec_user_id = webcast_id

                    async with AsyncUserDB("douyin_users.db") as db:
                        user_path = await handler.get_or_add_user_data(
                            kwargs, sec_user_id, db
                        )
                except Exception as e:
                    logger.warning(f"获取用户路径异常: {e}")
                    user_path = None

                self.message.emit(self.task_id, "开始下载直播流...")
                await downloader.create_stream_tasks(kwargs, live._to_dict(), user_path)
                self.message.emit(self.task_id, "直播下载完成")

            except Exception as e:
                self.message.emit(self.task_id, f"直播采集失败: {str(e)}")
                logger.error(f"直播采集异常: {e}", exc_info=False)
            finally:
                self.progress.emit(self.task_id, 100, 100)

        else:
            raise ValueError(f"抖音不支持的模式: {mode}")

    async def _download_douyin_user_posts(self, kwargs: Dict[str, Any]):
        """下载抖音用户主页作品 - 带详细进度

        支持两种输入格式：
        1. 标准URL（如 https://www.douyin.com/user/xxx）
        2. 直接输入 sec_user_id（如 MS4wLjABAAAA...）
        """
        from f2.apps.douyin.db import AsyncUserDB
        from f2.apps.douyin.dl import DouyinDownloader
        from f2.apps.douyin.handler import DouyinHandler
        from f2.apps.douyin.utils import SecUserIdFetcher

        raw_url = kwargs.get("url", "").strip()
        sec_user_id = None

        # 检查是否是直接输入的 sec_user_id
        if raw_url.startswith("MS4wLjAB") and not raw_url.startswith("http"):
            sec_user_id = raw_url
            # 构造标准URL
            constructed_url = f"https://www.douyin.com/user/{sec_user_id}"
            kwargs["url"] = constructed_url
            self.url_parsed.emit(self.task_id, constructed_url)
            self.message.emit(
                self.task_id, f"直接使用 sec_user_id: {sec_user_id[:20]}..."
            )
        else:
            # 从分享文本中提取有效URL
            valid_url = extract_valid_urls(raw_url)
            if valid_url:
                kwargs["url"] = valid_url
                self.url_parsed.emit(self.task_id, valid_url)
                if valid_url not in self._seen_urls:
                    self._seen_urls.add(valid_url)
                    self.message.emit(self.task_id, f"提取到链接: {valid_url}")

            # 获取用户ID
            sec_user_id = await SecUserIdFetcher.get_sec_user_id(kwargs.get("url"))

        if not sec_user_id:
            raise ValueError("无法获取用户ID")

        self.user_id = sec_user_id
        if sec_user_id not in self._seen_user_ids:
            self._seen_user_ids.add(sec_user_id)
            self.message.emit(self.task_id, f"获取到用户ID: {sec_user_id}")

        # 创建处理器和下载器
        handler = DouyinHandler(kwargs)
        downloader = DouyinDownloader(kwargs)

        # 获取用户信息
        async with AsyncUserDB("douyin_users.db") as db:
            user_path = await handler.get_or_add_user_data(kwargs, sec_user_id, db)
            user_info = await db.get_user_info(sec_user_id)

            if user_info:
                self.nickname = user_info.get("nickname", "未知用户")
            else:
                # 尝试从 API 获取用户信息
                try:
                    profile = await handler.fetch_user_profile(sec_user_id)
                    self.nickname = profile.nickname if profile else sec_user_id[:8]
                except:
                    self.nickname = sec_user_id[:8]

        # 发送用户信息更新
        self.user_info_changed.emit(self.task_id, self.nickname, self.user_id)
        self.title_changed.emit(self.task_id, f"[抖音] {self.nickname}")
        self.message.emit(self.task_id, f"用户: {self.nickname}，正在获取作品列表...")

        # 显示配置信息
        interval = kwargs.get("interval", "all")
        if interval and interval != "all":
            self.message.emit(self.task_id, f"[{self.nickname}] 日期区间: {interval}")

        # 直接调用F2核心API，让核心处理所有逻辑
        try:
            self.progress.emit(self.task_id, -1, 100)
            await handler.handle_user_post()
            self.progress.emit(self.task_id, 100, 100)
            self.message.emit(self.task_id, f"[{self.nickname}] 下载完成！")
        except Exception as e:
            self.message.emit(self.task_id, f"[{self.nickname}] 下载出错: {str(e)}")
            raise
