# -*- coding:utf-8 -*-
# @Information  :
# @Author       : ZGY
# @Date         : 2026-02-05 14:32:18
# @FilePath     : /f2_gui/f2/gui/controllers/url_parser.py
# @LastEditTime : 2026-02-05 16:51:13

"""
URL 解析工作器
~~~~~~~~~

处理 URL 预解析任务。
"""

import asyncio

from PyQt6.QtCore import QObject, pyqtSignal, pyqtSlot

from f2.log.logger import logger


class UrlParseWorker(QObject):
    """URL预解析工作器 - 在独立线程中解析URL和获取用户ID（不调用API）"""

    # 信号: parsed_url, nickname, user_id, url_type, error
    finished = pyqtSignal(str, str, str, str, str)

    def __init__(self, platform: str, url: str, config: dict):
        super().__init__()
        self.platform = platform
        self.url = url
        self.config = config
        self.loop = None

    @pyqtSlot()
    def parse(self):
        """开始解析"""
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_until_complete(self._do_parse())
        except Exception as e:
            logger.error(f"URL解析失败: {e}")
            self.finished.emit(self.url, "", "", "", str(e))
        finally:
            if self.loop:
                self.loop.close()

    async def _detect_url_type(self, url: str) -> str:
        """检测 URL 类型（轻量级，不做网络请求）

        Returns:
            str: "video" | "user" | "mix" | "live" | "unknown"
        """
        import re

        url_lower = url.lower()

        # 抖音 URL 模式
        if self.platform == "douyin":
            # 直接输入 sec_user_id
            if url.startswith("MS4wLjAB"):
                return "user"
            # 视频/图文链接
            if "/video/" in url_lower or "/note/" in url_lower:
                return "video"
            # 用户主页链接
            if (
                "/user/" in url_lower
                or "sec_uid=" in url_lower
                or "/share/user/" in url_lower
            ):
                return "user"
            # 合集链接
            if "/collection/" in url_lower or "/mix/" in url_lower:
                return "mix"
            # 直播链接
            if "/live/" in url_lower or "webcast" in url_lower:
                return "live"
            # 短链接需要后续重定向检测，这里返回 unknown
            if "v.douyin.com" in url_lower:
                return "unknown"

        # TikTok URL 模式
        elif self.platform == "tiktok":
            if "/video/" in url_lower:
                return "video"
            if "/@" in url_lower and "/video/" not in url_lower:
                return "user"
            if "/live/" in url_lower:
                return "live"

        # 微博 URL 模式
        elif self.platform == "weibo":
            if re.search(r"/\d+/[A-Za-z0-9]+", url):
                return "video"
            if "/u/" in url_lower or "/profile/" in url_lower:
                return "user"

        # Twitter URL 模式
        elif self.platform == "twitter":
            if "/status/" in url_lower:
                return "video"
            if re.match(r"https?://(twitter|x)\.com/[^/]+/?$", url_lower):
                return "user"

        return "unknown"

    async def _do_parse(self):
        """执行解析 - 提取URL和用户ID，检测URL类型，尝试从本地数据库获取昵称

        支持两种输入格式：
        1. 标准URL（如 https://www.douyin.com/user/xxx）
        2. 直接输入 sec_user_id（如 MS4wLjABAAAA...）
        """
        parsed_url = self.url
        nickname = ""
        user_id = ""
        url_type = "unknown"

        try:
            if self.platform == "douyin":
                from f2.apps.douyin.db import AsyncUserDB
                from f2.apps.douyin.utils import SecUserIdFetcher, WebCastIdFetcher
                from f2.gui.utils.user_folder_map import update_nickname
                from f2.utils.utils import extract_valid_urls

                # 检查是否是直接输入的 sec_user_id
                input_text = self.url.strip()
                if input_text.startswith("MS4wLjAB") and not input_text.startswith(
                    "http"
                ):
                    # 直接使用 sec_user_id
                    user_id = input_text
                    url_type = "user"
                    # 构造标准URL供显示
                    parsed_url = f"https://www.douyin.com/user/{input_text}"
                    logger.info(f"检测到直接输入的 sec_user_id: {input_text[:20]}...")

                    # 尝试从本地数据库获取用户昵称
                    try:
                        async with AsyncUserDB("douyin_users.db") as db:
                            user_info = await db.get_user_info(user_id)
                            if user_info:
                                nickname = user_info.get("nickname", "")
                                # GUI 层记录稳定ID到昵称的映射
                                update_nickname("douyin", user_id, nickname)
                    except Exception:
                        pass
                else:
                    # 标准URL处理流程
                    valid_url = extract_valid_urls(self.url)
                    if valid_url:
                        parsed_url = valid_url

                    # 检测 URL 类型
                    url_type = await self._detect_url_type(parsed_url)

                    # 获取用户ID（仅用户主页类型）
                    if url_type in ["user", "unknown"]:
                        try:
                            sec_user_id = await SecUserIdFetcher.get_sec_user_id(
                                parsed_url
                            )
                            if sec_user_id:
                                user_id = sec_user_id
                                # 如果之前是 unknown，现在确定是用户主页
                                if url_type == "unknown":
                                    url_type = "user"

                                # 尝试从本地数据库获取用户昵称
                                try:
                                    async with AsyncUserDB("douyin_users.db") as db:
                                        user_info = await db.get_user_info(sec_user_id)
                                        if user_info:
                                            nickname = user_info.get("nickname", "")
                                            # GUI 层记录稳定ID到昵称的映射
                                            update_nickname(
                                                "douyin", sec_user_id, nickname
                                            )
                                except Exception:
                                    pass

                        except Exception as e:
                            logger.warning(f"获取用户ID失败: {e}")

                    # 直播短链识别：尝试解析 room_id / webcast_id
                    if url_type == "unknown" and "v.douyin.com" in parsed_url:
                        try:
                            await WebCastIdFetcher.get_room_id(parsed_url)
                            url_type = "live"
                        except Exception:
                            try:
                                await WebCastIdFetcher.get_webcast_id(parsed_url)
                                url_type = "live"
                            except Exception:
                                pass

            elif self.platform == "tiktok":
                from f2.utils.utils import extract_valid_urls

                valid_url = extract_valid_urls(self.url)
                if valid_url:
                    parsed_url = valid_url

                # 检测 URL 类型
                url_type = await self._detect_url_type(parsed_url)

            # 其他平台只提取URL并检测类型
            else:
                from f2.utils.utils import extract_valid_urls

                valid_url = extract_valid_urls(self.url)
                if valid_url:
                    parsed_url = valid_url

                url_type = await self._detect_url_type(parsed_url)

            # 返回解析结果
            self.finished.emit(parsed_url, nickname, user_id, url_type, "")

        except Exception as e:
            logger.error(f"解析出错: {e}")
            # 即使解析失败，也返回原始URL
            self.finished.emit(parsed_url, nickname, user_id, url_type, str(e))
