"""
主窗口
~~~~~

应用程序的主窗口,包含导航栏和内容区域。
支持自动保存配置。
"""

import uuid

from PyQt6.QtCore import Qt, QThread
from PyQt6.QtGui import QCloseEvent, QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from f2.gui.components.download_task_card import DownloadTaskCard
from f2.gui.components.tooltip import install_tooltip, show_click_tooltip
from f2.gui.config import (
    APP_NAME,
    APP_VERSION,
    ASSETS_DIR,
    DEFAULT_WINDOW_HEIGHT,
    DEFAULT_WINDOW_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    MODE_NAMES,
    PLATFORM_CONFIG,
)
from f2.gui.controllers import DownloadController, UrlParseWorker
from f2.gui.themes import ThemeManager, get_theme_manager
from f2.gui.utils.config_manager import ConfigManager
from f2.gui.utils.history_manager import history_manager
from f2.gui.utils.user_folder_map import get_display_nickname
from f2.gui.views.about_page import AboutPage
from f2.gui.views.history_page import HistoryPage
from f2.gui.views.home_page import HomePage
from f2.gui.views.settings_page import SettingsPage
from f2.log.logger import logger


class MainWindow(QMainWindow):
    """主窗口"""

    def __init__(self):
        super().__init__()
        self.nav_buttons = []
        self.theme_btn = None
        self.page_title_label = None
        self._first_show = True  # 标记是否首次显示

        # 配置管理器
        self.config_manager = ConfigManager()

        # 下载控制器
        self.download_controller = DownloadController()

        # 任务跟踪
        self._task_cards = {}  # task_id -> DownloadTaskCard
        self._queue_started = False  # 标记队列是否已开始下载
        self._queue_total = 0  # 队列开始时的任务总数
        self._max_concurrent_downloads = 3  # 最大并发下载数（从设置中读取）

        # 解析工作器追踪
        self._parse_workers = {}  # 用于跟踪解析工作器和线程
        self._max_parse_workers = 10  # 最大并发解析数

        # 批量添加任务优化
        self._pending_urls = []  # 待处理的URL队列
        self._batch_timer = None  # 批量处理定时器
        self._batch_delay = 100  # 批量处理延迟(ms)
        self._ui_update_timer = None  # UI更新定时器
        self._pending_ui_updates = []  # 待处理的UI更新

        self._setup_window()
        self._create_ui()
        self._connect_signals()
        self._load_config()
        self._init_timers()

    def _setup_window(self):
        """设置窗口属性"""
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)
        self.setMinimumSize(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)

        # 设置窗口图标
        icon_path = ASSETS_DIR / "public" / "f2-logo.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

    def _init_timers(self):
        """初始化定时器"""
        from PyQt6.QtCore import QTimer

        # 批量处理定时器
        self._batch_timer = QTimer()
        self._batch_timer.setSingleShot(True)
        self._batch_timer.timeout.connect(self._process_batch_urls)

        # UI更新定时器（防止频繁更新UI导致卡顿）
        self._ui_update_timer = QTimer()
        self._ui_update_timer.setInterval(50)  # 每50ms更新一次UI
        self._ui_update_timer.timeout.connect(self._process_ui_updates)

    def _create_ui(self):
        """创建UI"""
        # 中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # 主布局
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # 创建侧边栏
        self.sidebar = self._create_sidebar()
        main_layout.addWidget(self.sidebar)

        # 创建内容区域
        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # 顶部栏
        self.top_bar = self._create_top_bar()
        content_layout.addWidget(self.top_bar)

        # 页面堆栈
        self.page_stack = QStackedWidget()

        # 添加页面
        self.home_page = HomePage()
        self.history_page = HistoryPage()
        self.settings_page = SettingsPage()
        self.about_page = AboutPage()

        self.page_stack.addWidget(self.home_page)
        self.page_stack.addWidget(self.history_page)
        self.page_stack.addWidget(self.settings_page)
        self.page_stack.addWidget(self.about_page)

        content_layout.addWidget(self.page_stack)

        main_layout.addWidget(content_widget, 1)

    def _create_sidebar(self) -> QWidget:
        """创建侧边栏 - 卡片式精致设计"""
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(180)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 14, 12, 14)
        layout.setSpacing(6)

        # ===== 应用Logo和标题卡片 =====
        app_header = QFrame()
        app_header.setObjectName("sidebarHeaderCard")
        app_header_layout = QHBoxLayout(app_header)
        app_header_layout.setContentsMargins(12, 10, 12, 10)
        app_header_layout.setSpacing(10)

        # Logo 图标 - 使用真实图片
        logo_label = QLabel()
        logo_path = ASSETS_DIR / "public" / "f2-logo-with-shadow-mini.png"
        if logo_path.exists():
            pixmap = QPixmap(str(logo_path))
            scaled_pixmap = pixmap.scaled(
                32,
                32,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            logo_label.setPixmap(scaled_pixmap)
        else:
            logo_label.setText("📦")
            logo_font = logo_label.font()
            logo_font.setPointSize(16)
            logo_label.setFont(logo_font)
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_label.setFixedSize(36, 36)
        app_header_layout.addWidget(logo_label)

        # 标题区
        title_area = QVBoxLayout()
        title_area.setSpacing(2)

        app_title = QLabel("F2")
        app_title.setObjectName("sidebarTitle")
        app_title_font = app_title.font()
        app_title_font.setPointSize(15)
        app_title_font.setWeight(QFont.Weight.Bold)
        app_title.setFont(app_title_font)
        title_area.addWidget(app_title)

        app_subtitle = QLabel("媒体下载工具")
        app_subtitle.setObjectName("sidebarSubtitle")
        subtitle_font = app_subtitle.font()
        subtitle_font.setPointSize(9)
        app_subtitle.setFont(subtitle_font)
        title_area.addWidget(app_subtitle)

        app_header_layout.addLayout(title_area)
        app_header_layout.addStretch()

        layout.addWidget(app_header)

        layout.addSpacing(8)

        # ===== 导航区域 =====
        nav_section = QFrame()
        nav_section.setObjectName("navSection")
        nav_layout = QVBoxLayout(nav_section)
        nav_layout.setContentsMargins(8, 8, 8, 8)
        nav_layout.setSpacing(4)

        # 导航标签 - 简洁风格
        nav_label = QLabel("导航菜单")
        nav_label.setObjectName("sidebarSectionLabel")
        nav_label_font = nav_label.font()
        nav_label_font.setPointSize(9)
        nav_label_font.setWeight(QFont.Weight.Medium)
        nav_label.setFont(nav_label_font)
        nav_layout.addWidget(nav_label)

        nav_layout.addSpacing(4)

        # 导航按钮
        nav_items = [
            ("🏠", "首页", 0),
            ("📜", "历史", 1),
            ("⚙️", "设置", 2),
            ("ℹ️", "关于", 3),
        ]

        for icon, text, index in nav_items:
            btn = self._create_nav_button(icon, text, index)
            self.nav_buttons.append(btn)
            nav_layout.addWidget(btn)

        layout.addWidget(nav_section)
        layout.addStretch()

        # ===== 底部区域 =====
        bottom_widget = QFrame()
        bottom_widget.setObjectName("sidebarBottomCard")
        bottom_layout = QVBoxLayout(bottom_widget)
        bottom_layout.setContentsMargins(8, 10, 8, 10)
        bottom_layout.setSpacing(8)

        # 主题切换按钮
        self.theme_btn = QPushButton("☀️ 浅色模式")
        self.theme_btn.setObjectName("themeToggleButton")
        self.theme_btn.setFixedHeight(34)
        self.theme_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        install_tooltip(self.theme_btn, "切换深色/浅色主题")
        self.theme_btn.clicked.connect(self._toggle_theme)
        bottom_layout.addWidget(self.theme_btn)

        # 版本信息 - 卡片式标签
        version_container = QFrame()
        version_container.setObjectName("versionBadge")
        version_layout = QHBoxLayout(version_container)
        version_layout.setContentsMargins(8, 4, 8, 4)
        version_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        version_icon = QLabel("🏷️")
        version_icon.setObjectName("versionIcon")
        version_layout.addWidget(version_icon)

        version_label = QLabel(f"v{APP_VERSION}")
        version_label.setObjectName("versionText")
        version_font = version_label.font()
        version_font.setPointSize(9)
        version_font.setWeight(QFont.Weight.Medium)
        version_label.setFont(version_font)
        version_layout.addWidget(version_label)

        bottom_layout.addWidget(version_container)

        layout.addWidget(bottom_widget)

        # 高亮第一个按钮
        self._highlight_nav_button(0)

        return sidebar

    def _create_nav_button(self, icon: str, text: str, page_index: int) -> QPushButton:
        """创建导航按钮 - 卡片式风格"""
        button = QPushButton(f"{icon}  {text}")
        button.setObjectName("navButton")
        button.setFixedHeight(36)
        button.setCheckable(True)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda: self._switch_page(page_index))
        return button

    def _create_top_bar(self) -> QWidget:
        """创建顶部栏 - 极简精致"""
        top_bar = QFrame()
        top_bar.setObjectName("topBar")
        top_bar.setFixedHeight(48)

        layout = QHBoxLayout(top_bar)
        layout.setContentsMargins(20, 0, 20, 0)

        # 页面标题
        self.page_title_label = QLabel("首页")
        self.page_title_label.setObjectName("pageTitle")
        title_font = self.page_title_label.font()
        title_font.setPointSize(16)
        title_font.setWeight(QFont.Weight.DemiBold)
        self.page_title_label.setFont(title_font)

        layout.addWidget(self.page_title_label)
        layout.addStretch()

        return top_bar

    def _switch_page(self, index: int):
        """切换页面"""
        self.page_stack.setCurrentIndex(index)

        # 更新标题
        titles = ["首页", "历史记录", "设置", "关于"]
        if 0 <= index < len(titles):
            self.page_title_label.setText(titles[index])

        # 更新导航按钮高亮
        self._highlight_nav_button(index)

    def _highlight_nav_button(self, index: int):
        """高亮导航按钮"""
        for i, btn in enumerate(self.nav_buttons):
            btn.setChecked(i == index)

    def _toggle_theme(self):
        """切换主题"""
        from PyQt6.QtWidgets import QApplication

        tm = get_theme_manager()
        new_theme = tm.toggle_theme()
        app = QApplication.instance()
        if app:
            tm.apply_to_app(app)

        # 更新主题按钮文本
        if tm.is_dark_mode:
            self.theme_btn.setText("☀️ 浅色模式")
            show_click_tooltip(self, "已切换到深色模式", "🌙")
        else:
            self.theme_btn.setText("🌙 深色模式")
            show_click_tooltip(self, "已切换到浅色模式", "☀️")

    def _connect_signals(self):
        """连接信号"""
        # 监听主题变化
        get_theme_manager().theme_changed.connect(self._on_theme_changed)

        # 监听设置变化并自动保存
        self.settings_page.settings_changed.connect(self._on_settings_changed)

        # 连接添加队列信号（新）
        self.home_page.add_to_queue.connect(self._on_add_to_queue)
        self.home_page.start_all_downloads.connect(self._on_start_all_downloads)

        # 连接下载信号（兼容旧接口）
        self.home_page.start_download.connect(self._on_start_download)
        self.home_page.batch_download.connect(self._on_batch_download)

        # 连接下载控制器信号
        self.download_controller.task_progress.connect(self._on_task_progress)
        self.download_controller.task_status_changed.connect(
            self._on_task_status_changed
        )
        self.download_controller.task_message.connect(self._on_task_message)
        self.download_controller.task_finished.connect(self._on_task_finished)
        self.download_controller.task_error.connect(self._on_task_error)
        self.download_controller.task_title_changed.connect(self._on_task_title_changed)
        self.download_controller.task_user_info_changed.connect(
            self._on_task_user_info_changed
        )

        self.download_controller.task_url_parsed.connect(self._on_task_url_parsed)
        self.download_controller.task_completed.connect(self._on_task_completed)

        # 连接历史记录页面信号
        self.history_page.add_to_download_queue.connect(self._on_add_from_history)

    def _on_add_to_queue(self, platform: str, mode: str, urls: list):
        """添加到下载队列（不立即下载）- 批量处理优化"""
        if not urls:
            return

        # 将任务添加到待处理队列
        for url in urls:
            self._pending_urls.append((platform, mode, url))

        # 限制队列大小，防止内存溢出
        max_queue_size = 500
        if len(self._pending_urls) > max_queue_size:
            show_click_tooltip(
                self, f"队列已满（最多{max_queue_size}个任务），请等待处理完成", "⚠️"
            )
            self._pending_urls = self._pending_urls[:max_queue_size]
            return

        # 显示提示
        if len(urls) > 1:
            show_click_tooltip(self, f"正在添加 {len(urls)} 个任务...", "⏳")

        # 使用定时器批量处理，避免一次性创建大量工作器
        if not self._batch_timer.isActive():
            self._batch_timer.start(self._batch_delay)

    def _on_start_all_downloads(self):
        """开始下载所有待下载任务（支持并发控制）"""
        pending_tasks = [
            task_id
            for task_id, card in self._task_cards.items()
            if card.status == "pending"
        ]

        if pending_tasks:
            # 标记队列已开始，记录任务总数
            self._queue_started = True
            self._queue_total = len(pending_tasks)
            show_click_tooltip(self, f"开始下载 {self._queue_total} 个任务", "🚀")

            # 根据最大并发数启动任务
            self._start_next_pending_tasks()

    def _start_next_pending_tasks(self):
        """启动下一批待下载任务（根据并发限制）"""
        # 统计当前正在下载的任务数
        downloading = sum(
            1 for card in self._task_cards.values() if card.status == "downloading"
        )

        # 计算还能启动多少个任务
        slots_available = self._max_concurrent_downloads - downloading

        if slots_available <= 0:
            return

        # 获取待下载任务列表
        pending_tasks = [
            task_id
            for task_id, card in self._task_cards.items()
            if card.status == "pending"
        ]

        # 启动任务（不超过可用槽位数）
        tasks_to_start = pending_tasks[:slots_available]
        for task_id in tasks_to_start:
            self._start_single_task(task_id)

    def _on_start_download(self, platform: str, mode: str, urls: list):
        """开始单个/多个下载（兼容旧接口）"""
        for url in urls:
            self._create_download_task(platform, mode, url)

    def _on_batch_download(self, platform: str, mode: str, urls: list):
        """批量下载（兼容旧接口）"""
        for url in urls:
            self._create_download_task(platform, mode, url)

    def _process_batch_urls(self):
        """批量处理待添加的URL - 分批创建工作器避免卡顿"""
        if not self._pending_urls:
            return

        # 检查当前解析工作器数量，避免创建过多
        active_workers = len(self._parse_workers)
        available_slots = max(0, self._max_parse_workers - active_workers)

        if available_slots == 0:
            # 如果没有空闲槽位，延迟处理
            self._batch_timer.start(200)
            return

        # 取出一批URL进行处理
        batch_size = min(available_slots, len(self._pending_urls))
        batch = self._pending_urls[:batch_size]
        self._pending_urls = self._pending_urls[batch_size:]

        # 处理这批URL
        for platform, mode, url in batch:
            self._add_task_to_queue(platform, mode, url)

        # 如果还有待处理的URL，继续处理
        if self._pending_urls:
            self._batch_timer.start(self._batch_delay)
        else:
            # 所有URL处理完成
            total_added = len(self._task_cards)
            if total_added > 0:
                show_click_tooltip(self, f"已添加 {total_added} 个任务到队列", "✅")

    def _add_task_to_queue(self, platform: str, mode: str, url: str):
        """添加任务到队列（先解析信息再添加）"""
        task_id = str(uuid.uuid4())[:8]

        # 检查是否超过最大解析工作器数量
        if len(self._parse_workers) >= self._max_parse_workers:
            logger.warning(
                f"解析工作器已达上限({self._max_parse_workers})，任务将稍后处理"
            )
            self._pending_urls.append((platform, mode, url))
            return

        # 获取完整的配置（包含所有设置项）
        config = self._get_full_config()

        # 创建解析工作器
        worker = UrlParseWorker(platform, url, config)
        thread = QThread()
        worker.moveToThread(thread)

        # 创建超时定时器（防止解析卡死）
        from PyQt6.QtCore import QTimer

        timeout_timer = QTimer()
        timeout_timer.setSingleShot(True)
        timeout_timer.timeout.connect(
            lambda: self._on_parse_timeout(task_id, worker, thread)
        )

        # 连接信号
        thread.started.connect(worker.parse)
        worker.finished.connect(
            lambda parsed_url, nickname, user_id, url_type, error: self._on_parse_finished(
                task_id,
                platform,
                mode,
                url,
                parsed_url,
                nickname,
                user_id,
                url_type,
                error,
                config,
            )
        )
        worker.finished.connect(timeout_timer.stop)  # 解析完成后停止超时定时器
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(lambda: self._cleanup_parse_worker(task_id))

        # 保存引用防止被垃圾回收
        self._parse_workers[task_id] = {
            "worker": worker,
            "thread": thread,
            "timeout_timer": timeout_timer,
        }

        # 开始解析并启动超时定时器（30秒超时）
        thread.start()
        timeout_timer.start(30000)  # 30秒超时

    def _on_parse_timeout(self, task_id: str, worker, thread):
        """解析超时处理"""
        logger.warning(f"任务 {task_id} 解析超时（30秒），强制终止")

        try:
            # 强制退出线程
            if thread and thread.isRunning():
                thread.quit()
                thread.wait(1000)
                if thread.isRunning():
                    thread.terminate()  # 强制终止

            # 清理工作器
            self._cleanup_parse_worker(task_id)

            # 显示超时提示
            show_click_tooltip(self, "有任务解析超时，已自动跳过", "⏰")
        except Exception as e:
            logger.error(f"处理解析超时时出错: {e}")

    def _get_full_config(self) -> dict:
        """获取完整的配置信息"""
        config = self.config_manager.get_all()
        return {
            "download": config.get("download", {}),
            "cookies": config.get("cookies", {}),
            "proxy": config.get("proxy", {}),
            "time_filter": config.get("time_filter", {}),
            "advanced": config.get("advanced", {}),
        }

    def _on_parse_finished(
        self,
        task_id: str,
        platform: str,
        mode: str,
        original_url: str,
        parsed_url: str,
        nickname: str,
        user_id: str,
        url_type: str,
        error: str,
        config: dict,
    ):
        """URL解析完成回调 - 创建任务卡片，自动切换模式"""
        # 根据检测到的 URL 类型自动调整模式
        auto_mode = self._auto_detect_mode(platform, mode, url_type)
        if auto_mode != mode:
            show_click_tooltip(
                self, f"检测到{self._get_url_type_name(url_type)}链接，已切换模式", "🔄"
            )
            mode = auto_mode
            # 同步更新首页的模式选择
            self.home_page.set_mode(auto_mode)

        # 获取平台和模式的显示名称
        platform_name = PLATFORM_CONFIG.get(platform, {}).get("name", platform.upper())
        mode_name = MODE_NAMES.get(mode, mode)

        # 创建任务卡片 - 使用解析后的信息
        task_card = DownloadTaskCard(
            task_id=task_id,
            title=f"{platform_name} - {mode_name}",
            platform=platform,
            mode=mode,
            url=parsed_url if parsed_url else original_url,
            nickname=nickname,
            user_id=user_id,
        )
        task_card.start_clicked.connect(
            lambda tid=task_id: self._start_single_task(tid)
        )
        task_card.pause_clicked.connect(lambda tid=task_id: self._on_task_pause(tid))
        task_card.resume_clicked.connect(lambda tid=task_id: self._on_task_resume(tid))
        task_card.cancel_clicked.connect(lambda tid=task_id: self._on_task_cancel(tid))

        # 添加到首页
        self.home_page.add_task_card(task_card)
        self._task_cards[task_id] = task_card

        # 保存任务元数据 (用于历史记录和后续下载)
        task_card.task_meta = {
            "platform": platform,
            "mode": mode,
            "url": parsed_url if parsed_url else original_url,
            "original_url": original_url,
            "config": config,
            "history_id": None,
            "nickname": nickname,
            "user_id": user_id,
        }

        # 设置状态为等待中
        task_card.set_status("pending")

        # 如果有错误，显示警告
        if error:
            logger.warning(f"⚠️ 解析警告 [{task_id}]: {error}")

        # 更新统计
        self._update_stats()

    def _auto_detect_mode(self, platform: str, current_mode: str, url_type: str) -> str:
        """根据 URL 类型自动检测合适的模式

        Args:
            platform: 平台名称
            current_mode: 当前选择的模式
            url_type: 检测到的 URL 类型 (video/user/mix/live/unknown)

        Returns:
            str: 推荐的模式
        """
        if url_type == "unknown":
            return current_mode

        # URL类型到模式的映射
        type_to_mode = {
            "video": "one",  # 单个作品
            "user": "post",  # 用户主页 -> 主页作品
            "mix": "mix",  # 合集
            "live": "live",  # 直播
        }

        suggested_mode = type_to_mode.get(url_type, current_mode)

        # 检查平台是否支持该模式
        platform_modes = PLATFORM_CONFIG.get(platform, {}).get("modes", [])
        if suggested_mode in platform_modes:
            return suggested_mode

        return current_mode

    def _get_url_type_name(self, url_type: str) -> str:
        """获取 URL 类型的中文名称"""
        type_names = {
            "video": "单个作品",
            "user": "用户主页",
            "mix": "合集",
            "live": "直播",
            "unknown": "未知",
        }
        return type_names.get(url_type, url_type)

    def _cleanup_parse_worker(self, task_id: str):
        """清理解析工作器"""
        if task_id in self._parse_workers:
            try:
                worker_info = self._parse_workers[task_id]

                # 停止超时定时器
                timeout_timer = worker_info.get("timeout_timer")
                if timeout_timer:
                    timeout_timer.stop()

                # 确保线程已经停止
                thread = worker_info.get("thread")
                if thread and thread.isRunning():
                    thread.quit()
                    thread.wait(500)  # 最多等待500ms

                del self._parse_workers[task_id]
            except Exception as e:
                logger.error(f"清理解析工作器 {task_id} 时出错: {e}")
                # 强制删除
                if task_id in self._parse_workers:
                    del self._parse_workers[task_id]

        # 如果有待处理的URL，继续处理
        if self._pending_urls and not self._batch_timer.isActive():
            self._batch_timer.start(self._batch_delay)
        if self._pending_urls and not self._batch_timer.isActive():
            self._batch_timer.start(self._batch_delay)

    def _process_ui_updates(self):
        """批量处理UI更新 - 避免频繁更新导致卡顿"""
        if not self._pending_ui_updates:
            self._ui_update_timer.stop()
            return

        # 取出一批更新
        batch_size = min(10, len(self._pending_ui_updates))
        updates = self._pending_ui_updates[:batch_size]
        self._pending_ui_updates = self._pending_ui_updates[batch_size:]

        # 执行更新
        for update_func in updates:
            try:
                update_func()
            except Exception as e:
                logger.error(f"UI更新出错: {e}")

        # 如果还有待处理的更新，继续
        if not self._pending_ui_updates:
            self._ui_update_timer.stop()

    def _schedule_ui_update(self, update_func):
        """调度UI更新 - 批量处理避免卡顿"""
        self._pending_ui_updates.append(update_func)
        if not self._ui_update_timer.isActive():
            self._ui_update_timer.start()

    def _start_single_task(self, task_id: str):
        """开始单个任务下载"""
        if task_id not in self._task_cards:
            return

        card = self._task_cards[task_id]
        if card.status != "pending":
            return

        meta = getattr(card, "task_meta", {})
        platform = meta.get("platform", "douyin")
        mode = meta.get("mode", "one")
        url = meta.get("url", "")
        config = meta.get("config", {})

        # 开始下载
        self.download_controller.start_download(task_id, platform, mode, url, config)

        # 更新统计
        self._update_stats()

    def _create_download_task(self, platform: str, mode: str, url: str):
        """创建下载任务（立即开始下载 - 兼容旧接口）"""
        task_id = str(uuid.uuid4())[:8]

        # 获取完整的配置（包含所有设置项）
        config = self._get_full_config()

        # 获取平台和模式的显示名称
        platform_name = PLATFORM_CONFIG.get(platform, {}).get("name", platform.upper())
        mode_name = MODE_NAMES.get(mode, mode)

        # 创建任务卡片 - 使用新的参数
        task_card = DownloadTaskCard(
            task_id=task_id,
            title=f"{platform_name} - {mode_name}",
            platform=platform,
            mode=mode,
            url=url,
        )
        task_card.start_clicked.connect(
            lambda tid=task_id: self._start_single_task(tid)
        )
        task_card.pause_clicked.connect(lambda tid=task_id: self._on_task_pause(tid))
        task_card.resume_clicked.connect(lambda tid=task_id: self._on_task_resume(tid))
        task_card.cancel_clicked.connect(lambda tid=task_id: self._on_task_cancel(tid))

        # 添加到首页
        self.home_page.add_task_card(task_card)
        self._task_cards[task_id] = task_card

        # 保存任务元数据 (用于历史记录)
        task_card.task_meta = {
            "platform": platform,
            "mode": mode,
            "url": url,
            "config": config,
            "history_id": None,
        }

        # 开始下载
        self.download_controller.start_download(task_id, platform, mode, url, config)

        # 更新统计
        self._update_stats()

    def _on_task_pause(self, task_id: str):
        """暂停任务"""
        self.download_controller.pause_download(task_id)

    def _on_task_resume(self, task_id: str):
        """继续任务"""
        self.download_controller.resume_download(task_id)

    def _on_task_cancel(self, task_id: str):
        """取消任务"""
        self.download_controller.cancel_download(task_id)
        if task_id in self._task_cards:
            card = self._task_cards.pop(task_id)
            card.deleteLater()
        self._update_stats()

    def _on_task_progress(self, task_id: str, current: int, total: int):
        """任务进度更新

        Args:
            task_id: 任务ID
            current: 当前进度，-1 表示不确定进度模式
            total: 总进度
        """
        if task_id in self._task_cards:
            card = self._task_cards[task_id]

            if current < 0:
                # 不确定进度模式（脉冲动画）
                card.set_progress(-1)
            else:
                progress = int((current / total) * 100) if total > 0 else 0
                card.set_progress(progress)

            # 强制刷新 UI
            card.progress_bar.repaint()

    def _on_task_status_changed(self, task_id: str, status: str):
        """任务状态变化"""
        if task_id in self._task_cards:
            card = self._task_cards[task_id]
            card.set_status(status)

            # 任务完成或失败时，移动到已完成区域
            if status in ["completed", "failed", "error"]:
                self.home_page.move_to_completed(card)

        self._update_stats()

    def _on_task_message(self, task_id: str, message: str):
        """任务消息"""
        # 在控制台显示消息（带任务ID前缀便于区分）
        logger.info(f"[{task_id[:8]}] {message}")

    def _on_task_title_changed(self, task_id: str, title: str):
        """任务标题更新 - 显示用户名"""
        if task_id in self._task_cards:
            self._task_cards[task_id].set_title(title)

    def _on_task_user_info_changed(self, task_id: str, nickname: str, user_id: str):
        """用户信息更新 - 更新任务卡片的用户名和ID"""
        if task_id in self._task_cards:
            card = self._task_cards[task_id]
            # 使用稳定ID映射后的昵称进行展示
            display_nickname = get_display_nickname(
                getattr(card, "_platform", ""), user_id, fallback=nickname
            )
            card.set_user_info(display_nickname, user_id)
            # 同步更新 task_meta 以便历史记录正确保存
            if hasattr(card, "task_meta"):
                card.task_meta["nickname"] = display_nickname
                card.task_meta["user_id"] = user_id

    def _on_task_url_parsed(self, task_id: str, parsed_url: str):
        """URL解析完成 - 更新任务卡片显示解析后的URL"""
        if task_id in self._task_cards:
            card = self._task_cards[task_id]
            card.set_url(parsed_url)
            # 同步更新 task_meta 以便历史记录正确保存
            if hasattr(card, "task_meta"):
                card.task_meta["url"] = parsed_url

    def _on_task_completed(self, task_id: str, nickname: str):
        """任务完成 - 带用户名的完成通知"""
        display_name = nickname if nickname else task_id[:8]
        logger.info(f"✅ 任务完成: {display_name}")

        # 保存到历史记录
        if task_id in self._task_cards:
            card = self._task_cards[task_id]
            meta = getattr(card, "task_meta", {})

            # 使用解析后的 URL，不是原始分享文本
            parsed_url = meta.get("url", "") or meta.get("original_url", "")

            history_manager.add_record(
                platform=meta.get("platform", "douyin"),
                url=parsed_url,
                download_type="视频",
                status="成功",
                file_count=0,
                mode=meta.get("mode", "one"),
                nickname=display_name,
                user_id=meta.get("user_id", ""),
            )

            # 刷新历史页面
            self.history_page.refresh()

        # 检查队列是否全部完成
        self._check_queue_completion()

    def _on_task_finished(self, task_id: str):
        """任务完成"""
        # 状态已经由 task_status_changed 处理
        self._update_stats()
        # 检查队列是否全部完成
        self._check_queue_completion()

    def _check_queue_completion(self):
        """检查队列是否全部完成，发送通知；如果有待下载任务则自动启动"""
        if not self._queue_started:
            return

        # 统计当前状态
        pending = sum(
            1 for card in self._task_cards.values() if card.status == "pending"
        )
        downloading = sum(
            1 for card in self._task_cards.values() if card.status == "downloading"
        )
        completed = sum(
            1 for card in self._task_cards.values() if card.status == "completed"
        )
        failed = sum(
            1
            for card in self._task_cards.values()
            if card.status in ["failed", "error"]
        )

        # 如果有待下载任务且下载槽位有空闲，启动下一批任务
        if pending > 0 and downloading < self._max_concurrent_downloads:
            self._start_next_pending_tasks()
            return

        # 如果没有待下载和正在下载的任务，说明队列完成
        if pending == 0 and downloading == 0:
            self._queue_started = False

            # 显示队列完成通知
            if failed > 0:
                show_click_tooltip(
                    self, f"队列完成：{completed} 成功，{failed} 失败", "⚠️"
                )
                # 在终端也提示队列完成信息，便于无 GUI 场景或日志查看
                logger.info(f"⚠️ 队列完成：{completed} 成功，{failed} 失败")
            else:
                show_click_tooltip(self, f"全部 {completed} 个任务下载完成！", "🎉")
                # 在终端也提示队列全部完成
                logger.info(f"🎉 全部 {completed} 个任务下载完成")

    def _on_task_error(self, task_id: str, error: str):
        """任务出错"""
        # 尝试获取任务卡片的标题
        display_name = task_id[:8]
        nickname = ""
        if task_id in self._task_cards:
            card = self._task_cards[task_id]
            if hasattr(card, "get_title"):
                title = card.get_title()
            else:
                title = getattr(card, "_title", "")
            if title and not title.startswith(task_id[:8]):
                display_name = title
                nickname = title

            # 保存失败记录到历史
            meta = getattr(card, "task_meta", {})

            # 使用解析后的 URL
            parsed_url = meta.get("url", "") or meta.get("original_url", "")

            history_manager.add_record(
                platform=meta.get("platform", "douyin"),
                url=parsed_url,
                download_type="视频",
                status="失败",
                file_count=0,
                mode=meta.get("mode", "one"),
                nickname=nickname,
                user_id=meta.get("user_id", ""),
                error=error,
            )

            # 刷新历史页面
            self.history_page.refresh()

        logger.error(f"❌ 任务出错: {display_name} - {error}")
        self._update_stats()

    def _on_add_from_history(self, platform: str, mode: str, url: str):
        """从历史记录添加到下载队列（不立即下载）"""
        self._add_task_to_queue(platform, mode, url)
        # 切换到首页
        self._switch_page(0)

    def _update_stats(self):
        """更新统计信息"""
        total = len(self._task_cards)
        pending = sum(
            1 for card in self._task_cards.values() if card.status == "pending"
        )
        downloading = sum(
            1 for card in self._task_cards.values() if card.status == "downloading"
        )
        completed = sum(
            1 for card in self._task_cards.values() if card.status == "completed"
        )
        failed = sum(1 for card in self._task_cards.values() if card.status == "failed")
        # 等待中的任务显示在下载中（合并显示）
        self.home_page.update_stats(total, downloading + pending, completed, failed)

    def _on_theme_changed(self, theme: str):
        """主题变化回调"""
        # 保存主题设置
        self.config_manager.set("theme", theme)
        self.config_manager.save()

    def _on_settings_changed(self, settings: dict):
        """设置变化回调 - 自动保存"""
        # 创建配置副本，避免修改原始数据
        settings_to_save = settings.copy()

        # 更新最大并发下载数
        if "download" in settings:
            download_config = settings["download"]
            if "max_connections" in download_config:
                self._max_concurrent_downloads = download_config["max_connections"]
                logger.info(f"最大并发下载数已更新为: {self._max_concurrent_downloads}")

        # 单独保存 cookies 到 secrets 文件
        if "cookies" in settings_to_save:
            cookies = settings_to_save.pop("cookies")
            self.config_manager.save_secrets(cookies)

        # 保存 Bark 配置到 F2 配置文件
        if "bark" in settings_to_save:
            bark_settings = settings_to_save.pop("bark")
            self._save_bark_config(bark_settings)

        self.config_manager.update(settings_to_save)
        self.config_manager.save()

    def _save_bark_config(self, bark_settings: dict):
        """保存 Bark 配置到 GUI 配置文件"""
        try:
            # 保存到 GUI 配置文件
            self.config_manager.set("bark", bark_settings)
            self.config_manager.save()

        except Exception as e:
            logger.error(f"保存 Bark 配置失败: {e}")

    def _load_config(self):
        """加载配置"""
        config = self.config_manager.get_all()

        # 加载最大并发下载数设置
        download_config = config.get("download", {})
        self._max_concurrent_downloads = download_config.get("max_connections", 3)
        logger.info(f"已加载最大并发下载数: {self._max_concurrent_downloads}")

        # 窗口位置将在 showEvent 中恢复，这里只做基本设置
        window_config = config.get("window", {})
        if not window_config.get("maximized"):
            width = window_config.get("width", DEFAULT_WINDOW_WIDTH)
            height = window_config.get("height", DEFAULT_WINDOW_HEIGHT)
            self.resize(width, height)

        # 加载主题
        theme = config.get("theme", "light")
        tm = get_theme_manager()
        if theme == "dark":
            tm.set_theme("dark")
            app = QApplication.instance()
            if app:
                tm.apply_to_app(app)
            self.theme_btn.setText("☀️ 浅色模式")
        else:
            # 确保设置为 light 主题
            tm.set_theme("light")
            app = QApplication.instance()
            if app:
                tm.apply_to_app(app)
            self.theme_btn.setText("🌙 深色模式")

        # 加载设置页面配置
        self.settings_page.load_settings(config)

    def showEvent(self, event):
        """窗口显示事件 - 首次显示时恢复窗口位置"""
        super().showEvent(event)
        if self._first_show:
            self._first_show = False
            # 在窗口首次显示后重新应用位置
            self._restore_window_geometry()

    def _restore_window_geometry(self):
        """恢复窗口位置和大小"""
        window_config = self.config_manager.get("window") or {}

        if window_config.get("maximized"):
            self.showMaximized()
            return

        # 恢复窗口大小
        width = window_config.get("width", DEFAULT_WINDOW_WIDTH)
        height = window_config.get("height", DEFAULT_WINDOW_HEIGHT)
        self.resize(width, height)

        # 恢复窗口位置
        x = window_config.get("x")
        y = window_config.get("y")
        if x is not None and y is not None:
            # 获取所有屏幕的虚拟桌面范围（支持多显示器）
            screen = QApplication.primaryScreen()
            if screen:
                # 使用虚拟桌面几何，支持多显示器
                virtual_geo = screen.virtualGeometry()
                # 确保窗口位置在虚拟桌面范围内
                x = max(virtual_geo.x(), min(x, virtual_geo.right() - 100))
                y = max(virtual_geo.y(), min(y, virtual_geo.bottom() - 100))
            self.move(x, y)

    def closeEvent(self, event):
        """窗口关闭事件 - 保存配置并清理资源"""
        try:
            # 停止所有定时器
            if self._batch_timer:
                self._batch_timer.stop()
            if self._ui_update_timer:
                self._ui_update_timer.stop()

            # 清理所有解析工作器
            for task_id in list(self._parse_workers.keys()):
                try:
                    worker_info = self._parse_workers.get(task_id)
                    if worker_info:
                        thread = worker_info.get("thread")
                        if thread and thread.isRunning():
                            thread.quit()
                            thread.wait(1000)  # 最多等待1秒
                except Exception as e:
                    logger.error(f"清理解析工作器 {task_id} 时出错: {e}")

            self._parse_workers.clear()

            # 停止所有下载任务
            if self._task_cards:
                for task_id in list(self._task_cards.keys()):
                    try:
                        self.download_controller.cancel_download(task_id)
                    except Exception as e:
                        logger.error(f"取消任务 {task_id} 失败: {e}")

            # 保存窗口状态
            self.config_manager.set("window.width", self.width())
            self.config_manager.set("window.height", self.height())
            self.config_manager.set("window.maximized", self.isMaximized())

            # 保存窗口位置
            if not self.isMaximized():
                pos = self.pos()
                self.config_manager.set("window.x", pos.x())
                self.config_manager.set("window.y", pos.y())

            self.config_manager.save()

            logger.info("应用程序正常关闭")
        except Exception as e:
            logger.error(f"关闭窗口时出错: {e}")
        finally:
            event.accept()
