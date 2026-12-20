import sys
import os
import ctypes
import configparser
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QVBoxLayout, QPushButton,
    QSlider, QMenu, QHBoxLayout
)
from PySide6.QtGui import (
    QImageReader, QPixmap, QPainter, QTransform,
    QColor, QPen, QIcon, QCursor, QAction
)
from PySide6.QtCore import Qt, QTimer, QSize

IS_WINDOWS = sys.platform.startswith("win")
if IS_WINDOWS:
    import ctypes


def get_base_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def get_internal_dir():
    try:
        return sys._MEIPASS
    except Exception:
        return get_base_dir()


def get_asset_path(role_name, action_name):
    if action_name == "idle":
        suffix = "stay"
    elif action_name == "typing":
        suffix = "keyboard"
    elif action_name == "jump":
        suffix = "ex"
    else:
        suffix = action_name

    dirs = [
        os.path.join(get_base_dir(), "assets", role_name),
        os.path.join(get_internal_dir(), "assets", role_name)
    ]

    for d in dirs:
        if not os.path.exists(d):
            continue
        for f in os.listdir(d):
            if f.lower().endswith(f"{suffix}.gif"):
                return os.path.join(d, f)
        for f in os.listdir(d):
            if f.lower().endswith("stay.gif"):
                return os.path.join(d, f)
    return ""


class CursorFollower(QWidget):
    def __init__(self, pixmap):
        super().__init__()
        self.pixmap = pixmap
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(pixmap.size())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.follow_mouse)
        self.timer.start(16)

    def follow_mouse(self):
        pos = QCursor.pos()
        self.move(pos.x() + 16, pos.y() + 16)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self.pixmap)


# 每个角色的道具配置：role -> (png文件名, 触发GIF后缀)
ROLE_ITEMS = {
    "zhuxiaoqian": ("zhuhongbao.png", "zhuhongbao"),
    "yangtao": ("taoclothes.png", "taoclothes"),
    "nuobaicai": ("bike.png", "bike"),
    "maqingqing": ("mabedmition.png", "mabedmition"),
    "xiaoxiaoli": ("lifan.png", "lifan"),
    "longbao": ("longmao.png", "longmao"),
}

ITEM_LABELS = {
    "zhuxiaoqian": "红包",
    "yangtao": " 衣服",
    "nuobaicai": "车车",
    "maqingqing": "羽毛球拍",
    "xiaoxiaoli": "扇扇",
    "longbao": "帽帽",
}


class SettingsWindow(QWidget):
    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(320, 440)

        self.bg_color = QColor("#F0C2CC")
        self.drag_pos = None
        self.update_theme(self.pet.current_role)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(8)

        top_bar = QHBoxLayout()
        title = QLabel("🐾 梦叽桌宠设置", self)
        title.setStyleSheet("font-size: 18px; font-weight: bold; color: #444444;")
        top_bar.addWidget(title)
        top_bar.addStretch()

        btn_close = QPushButton("✕", self)
        btn_close.setFixedSize(30, 30)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #666666;
                font-size: 18px;
                font-weight: bold;
                border: none;
            }
            QPushButton:hover { color: #FF0000; }
        """)
        btn_close.clicked.connect(self.close)
        top_bar.addWidget(btn_close)
        layout.addLayout(top_bar)

        text_style = """
            QPushButton {
                background-color: transparent;
                color: #555555;
                border-radius: 6px;
                padding: 6px;
                font-size: 14px;
                font-weight: bold;
                text-align: left;
            }
            QPushButton:hover { background-color: rgba(255, 255, 255, 0.6); }
        """

        role_title = QLabel("切换角色", self)
        role_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #555555;")
        layout.addWidget(role_title)

        for role in self.pet.available_roles:
            display_name = self.pet.get_display_name(role)
            btn = QPushButton(display_name, self)
            icon_paths = [
                os.path.join(get_base_dir(), "assets", "icons", f"{role}.png"),
                os.path.join(get_base_dir(), "assets", "icons", f"{role}.ico"),
                os.path.join(get_internal_dir(), "assets", "icons", f"{role}.png"),
                os.path.join(get_internal_dir(), "assets", "icons", f"{role}.ico"),
            ]
            for icon_path in icon_paths:
                if os.path.exists(icon_path):
                    btn.setIcon(QIcon(icon_path))
                    break
            btn.setStyleSheet(text_style)
            btn.clicked.connect(lambda checked=False, r=role: self.change_role(r))
            layout.addWidget(btn)

            # 角色专属道具
            if role in ROLE_ITEMS:
                item_png, _ = ROLE_ITEMS[role]
                label = ITEM_LABELS.get(role, "道具")
                btn_item = QPushButton(f"    {label}", self)
                btn_item.setStyleSheet(text_style)
                btn_item.clicked.connect(lambda checked=False, r=role, p=item_png: self.pet.show_role_item(r, p))
                layout.addWidget(btn_item)

        scale_title = QLabel("大小调节", self)
        scale_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #555555;")
        layout.addWidget(scale_title)

        self.scale_label = QLabel(f"当前大小：{int(self.pet.scale_factor * 100)}%", self)
        self.scale_label.setStyleSheet("color: #555555;")
        layout.addWidget(self.scale_label)

        self.scale_slider = QSlider(Qt.Horizontal, self)
        self.scale_slider.setRange(30, 150)
        self.scale_slider.setValue(int(self.pet.scale_factor * 100))
        self.scale_slider.valueChanged.connect(self.on_scale_changed)
        layout.addWidget(self.scale_slider)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_pos and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self.drag_pos = None

    def on_scale_changed(self, value):
        self.scale_label.setText(f"当前大小：{value}%")
        self.pet.set_scale(value / 100.0)

    def change_role(self, role_name):
        self.pet.switch_role(role_name)
        self.update_theme(role_name)

    def update_theme(self, role):
        for d in [os.path.join(get_base_dir(), "assets", role),
                  os.path.join(get_internal_dir(), "assets", role)]:
            color_file = os.path.join(d, "color.txt")
            if os.path.exists(color_file):
                try:
                    with open(color_file, "r", encoding="utf-8") as f:
                        c = f.read().strip()
                        if c:
                            self.bg_color = QColor(c)
                            self.update()
                            return
                except Exception:
                    pass

        default_colors = {
            "zhuxiaoqian": "#F0C2CC",
            "yangtao": "#FAEB85",
            "nuobaicai": "#D1F0C2",
            "maqingqing": "#eb8c58"
        }
        self.bg_color = QColor(default_colors.get(role, "#E0E0E0"))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(0, 0, 0, 25))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(2, 2, self.width() - 4, self.height() - 4, 14, 14)
        painter.setBrush(self.bg_color)
        painter.drawRoundedRect(4, 4, self.width() - 8, self.height() - 8, 12, 12)


class DesktopPet(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)

        self.scale_factor = 0.75
        self.base_size = QSize(240, 240)

        self.available_roles = []
        self.current_role = "zhuxiaoqian"

        self.current_frames, self.current_durations, self.current_frame_index = [], [], 0
        self.mirrored, self.is_dragging, self.drag_pos = False, False, None
        self.has_moved = False

        self.scan_roles()
        self.load_config()
        if self.current_role not in self.available_roles and self.available_roles:
            self.current_role = self.available_roles[0]

        self.current_gif_path = get_asset_path(self.current_role, "idle")

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self.next_frame)

        self.revert_timer = QTimer(self)
        self.revert_timer.setSingleShot(True)
        self.revert_timer.timeout.connect(self.reset_to_idle)

        self.prev_key_state = [False] * 256
        self.key_poll_timer = QTimer(self)
        self.key_poll_timer.timeout.connect(self.poll_keyboard)
        if IS_WINDOWS:
            self.user32 = ctypes.windll.user32
            self.key_poll_timer.start(10)

        self.settings_window = None
        self.item_follower = None
        self.item_check_timer = QTimer(self)
        self.item_check_timer.timeout.connect(self.check_item_overlap)
        self.pending_item_gif = None

        self.global_click_timer = QTimer(self)
        self.global_click_timer.timeout.connect(self.check_global_click)
        self.global_click_timer.start(50)
        self.left_key_was_down = False

        self.load_gif(self.current_gif_path)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.width() - self.width() - 50, screen.height() - self.height() - 50)

        self.update_window_icon(self.current_role)
        self.show()

    def set_scale(self, new_scale):
        new_scale = max(0.3, min(1.5, new_scale))
        if abs(new_scale - self.scale_factor) < 0.005:
            return
        self.scale_factor = new_scale
        self.save_config()
        cur_path = self.current_gif_path
        self.current_frames = []
        self.load_gif(cur_path)

    def show_role_item(self, role, item_png):
        if self.settings_window is not None:
            self.settings_window.close()
            self.settings_window = None

        if self.current_role != role:
            self.switch_role(role)

        self.pending_item_gif = ROLE_ITEMS[role][1]

        if self.item_follower is not None:
            self.item_follower.close()
            self.item_follower = None

        item_path = os.path.join(get_base_dir(), "assets", item_png)
        if not os.path.exists(item_path):
            item_path = os.path.join(get_internal_dir(), "assets", item_png)
        if not os.path.exists(item_path):
            print(f"⚠️ 道具图片不存在: assets/{item_png}")
            return

        pixmap = QPixmap(item_path)
        if pixmap.isNull():
            print("⚠️ 道具图片读取失败")
            return

        pixmap = pixmap.scaled(80, 80, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.item_follower = CursorFollower(pixmap)
        self.item_follower.show()
        self.item_check_timer.start(50)

    def check_item_overlap(self):
        if self.item_follower is None:
            self.item_check_timer.stop()
            return
        cursor_pos = QCursor.pos()
        pet_rect = self.frameGeometry()
        if pet_rect.contains(cursor_pos):
            self.item_check_timer.stop()
            self.item_follower.hide()
            self.on_item_dropped()

    def on_item_dropped(self):
        self.revert_timer.stop()
        if not self.pending_item_gif:
            return
        gif_path = get_asset_path(self.current_role, self.pending_item_gif)
        if os.path.exists(gif_path):
            self.load_gif(gif_path)
            self.revert_timer.start(2000)
        else:
            print(f"⚠️ 当前角色没有 {self.pending_item_gif}.gif")

    def update_window_icon(self, role):
        icon_dirs = [
            os.path.join(get_base_dir(), "assets", "icons"),
            os.path.join(get_internal_dir(), "assets", "icons")
        ]
        for d in icon_dirs:
            for ext in [".png", ".ico", ".jpg"]:
                p = os.path.join(d, f"{role}{ext}")
                if os.path.exists(p):
                    self.setWindowIcon(QIcon(p))
                    return

        gif_path = get_asset_path(role, "idle")
        if gif_path and os.path.exists(gif_path):
            reader = QImageReader(gif_path)
            image = reader.read()
            if not image.isNull():
                self.setWindowIcon(QIcon(QPixmap.fromImage(image)))

    def get_display_name(self, role):
        for d in [os.path.join(get_base_dir(), "assets", role),
                  os.path.join(get_internal_dir(), "assets", role)]:
            name_file = os.path.join(d, "name.txt")
            if os.path.exists(name_file):
                try:
                    with open(name_file, "r", encoding="utf-8") as f:
                        n = f.read().strip()
                        if n:
                            return n
                except Exception:
                    pass

        mapping = {
            "zhuxiaoqian": "猪小钎",
            "yangtao": "杨桃",
            "nuobaicai": "诺白菜",
            "xiaoxiaoli": "小小狸",
            "maqingqing": "马清清"
        }
        return mapping.get(role, role)

    def check_global_click(self):
        if not IS_WINDOWS:
            return
        if self.settings_window is None or not self.settings_window.isVisible():
            return

        state = self.user32.GetAsyncKeyState(0x01) & 0x8000
        is_down = (state != 0)

        if is_down and not self.left_key_was_down:
            cursor_pos = QCursor.pos()
            if not self.settings_window.geometry().contains(cursor_pos):
                self.settings_window.close()
                self.settings_window = None

        self.left_key_was_down = is_down

    def reset_to_idle(self):
        self.load_gif(get_asset_path(self.current_role, "idle"))

    def scan_roles(self):
        self.available_roles = []
        dirs = [os.path.join(get_base_dir(), "assets"), os.path.join(get_internal_dir(), "assets")]
        for d in dirs:
            if os.path.exists(d):
                for item in os.listdir(d):
                    if item in ("icons", "bike.png", "mabedmition.png", "taoclothes.png", "zhuhongbao.png"):
                        continue
                    role_path = os.path.join(d, item)
                    if os.path.isdir(role_path):
                        has_gif = any(f.lower().endswith(".gif") for f in os.listdir(role_path))
                        if has_gif and item not in self.available_roles:
                            self.available_roles.append(item)
        self.available_roles.sort()

    def load_config(self):
        config = configparser.ConfigParser()
        path = os.path.join(get_base_dir(), "config.ini")
        if os.path.exists(path):
            config.read(path, encoding='utf-8')
            if config.has_section('Settings'):
                if config.has_option('Settings', 'role'):
                    self.current_role = config.get('Settings', 'role')
                if config.has_option('Settings', 'scale'):
                    try:
                        self.scale_factor = float(config.get('Settings', 'scale'))
                    except Exception:
                        pass

    def save_config(self):
        config = configparser.ConfigParser()
        path = os.path.join(get_base_dir(), "config.ini")
        if os.path.exists(path):
            config.read(path, encoding='utf-8')
        if not config.has_section('Settings'):
            config.add_section('Settings')
        config.set('Settings', 'role', self.current_role)
        config.set('Settings', 'scale', str(self.scale_factor))
        with open(path, 'w', encoding='utf-8') as f:
            config.write(f)

    def switch_role(self, role_name):
        if self.current_role == role_name:
            return
        self.current_role = role_name
        self.save_config()
        self.update_window_icon(self.current_role)
        self.reset_to_idle()

    def poll_keyboard(self):
        if not IS_WINDOWS:
            return
        if self.is_dragging:
            return
        for vk_code in range(256):
            if vk_code in (0x01, 0x02, 0x04, 0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C):
                continue
            state = self.user32.GetAsyncKeyState(vk_code) & 0x8000
            is_down = (state != 0)
            if is_down and not self.prev_key_state[vk_code]:
                typing_path = get_asset_path(self.current_role, "typing")
                if os.path.exists(typing_path) and self.current_gif_path != typing_path:
                    self.load_gif(typing_path)
                self.revert_timer.start(1750)
            self.prev_key_state[vk_code] = is_down

    def load_gif(self, gif_path):
        if self.current_gif_path == gif_path and self.current_frames:
            return
        self.anim_timer.stop()
        self.current_gif_path = gif_path
        self.current_frames, self.current_durations, self.current_frame_index = [], [], 0

        if not gif_path or not os.path.exists(gif_path):
            print(f"⚠️ 图片文件不存在: {gif_path}")
            return

        reader = QImageReader(gif_path)
        while reader.canRead():
            image = reader.read()
            if image.isNull():
                break
            target_w = int(self.base_size.width() * self.scale_factor)
            target_h = int(self.base_size.height() * self.scale_factor)
            image = image.scaled(target_w, target_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.current_frames.append(QPixmap.fromImage(image))
            self.current_durations.append(reader.nextImageDelay())

        if not self.current_frames:
            print(f"⚠️ 图片读取失败: {gif_path}")
            return

        self.resize(self.current_frames[0].size())
        delay = self.current_durations[0] if self.current_durations[0] > 0 else 100
        self.anim_timer.start(delay)
        self.update()

    def next_frame(self):
        if not self.current_frames:
            return
        self.current_frame_index = (self.current_frame_index + 1) % len(self.current_frames)
        self.update()
        delay = self.current_durations[self.current_frame_index]
        self.anim_timer.start(max(delay, 100))

    def paintEvent(self, event):
        if not self.current_frames:
            return
        pixmap = self.current_frames[self.current_frame_index]
        painter = QPainter(self)
        if self.mirrored:
            transform = QTransform()
            transform.scale(-1, 1)
            painter.setTransform(transform)
            painter.translate(-pixmap.width(), 0)
        painter.drawPixmap((self.width() - pixmap.width()) // 2, (self.height() - pixmap.height()) // 2, pixmap)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.revert_timer.stop()
            self.press_start_pos = event.globalPosition().toPoint()
            self.drag_pos = self.press_start_pos - self.frameGeometry().topLeft()
            self.is_dragging = True
            self.has_moved = False
            event.accept()

    def mouseMoveEvent(self, event):
        if self.is_dragging and event.buttons() & Qt.LeftButton:
            current_pos = event.globalPosition().toPoint()
            if self.press_start_pos and (current_pos - self.press_start_pos).manhattanLength() > 8:
                self.has_moved = True

            self.move(current_pos - self.drag_pos)

            if self.settings_window is not None and self.settings_window.isVisible():
                panel_x = self.x() - self.settings_window.width() - 10
                panel_y = self.y()
                if panel_x < 0:
                    panel_x = self.x() + self.width() + 10
                self.settings_window.move(panel_x, panel_y)

            event.accept()

    def mouseReleaseEvent(self, event):
        if self.is_dragging and not self.has_moved:
            self.revert_timer.stop()

            jump_path = get_asset_path(self.current_role, "jump")
            if os.path.exists(jump_path):
                self.load_gif(jump_path)
                self.revert_timer.start(1750)

        self.drag_pos = None
        self.is_dragging = False
        self.press_start_pos = None
        event.accept()

    def contextMenuEvent(self, event):
        if self.settings_window is not None:
            self.settings_window.close()
            self.settings_window = None

        menu = QMenu(self)
        color = self.get_theme_color()
        menu.setStyleSheet(f"""
            QMenu {{
                background-color: {color.name()};
                color: #555555;
                border: 1px solid #CCCCCC;
                border-radius: 8px;
                padding: 6px;
                font-size: 13px;
                font-weight: bold;
            }}
            QMenu::item {{
                padding: 6px 20px;
                border-radius: 4px;
            }}
            QMenu::item:selected {{
                background-color: rgba(255, 255, 255, 0.6);
            }}
        """)

        action_settings = QAction("设置", self)
        action_settings.triggered.connect(self.open_settings)
        action_quit = QAction("退出", self)
        action_quit.triggered.connect(QApplication.quit)

        menu.addAction(action_settings)
        menu.addAction(action_quit)
        menu.exec(event.globalPos())

    def get_theme_color(self):
        for d in [os.path.join(get_base_dir(), "assets", self.current_role),
                  os.path.join(get_internal_dir(), "assets", self.current_role)]:
            color_file = os.path.join(d, "color.txt")
            if os.path.exists(color_file):
                try:
                    with open(color_file, "r", encoding="utf-8") as f:
                        c = f.read().strip()
                        if c:
                            return QColor(c)
                except Exception:
                    pass

        default_colors = {
            "zhuxiaoqian": "#F0C2CC",
            "yangtao": "#FAEB85",
            "nuobaicai": "#D1F0C2",
            "maqingqing": "#eb8c58"
        }
        return QColor(default_colors.get(self.current_role, "#E0E0E0"))

    def open_settings(self):
        if self.settings_window is not None:
            self.settings_window.close()

        self.settings_window = SettingsWindow(self)

        screen = QApplication.primaryScreen().availableGeometry()
        x = (screen.width() - self.settings_window.width()) // 2
        y = (screen.height() - self.settings_window.height()) // 2
        self.settings_window.move(x, y)
        self.settings_window.show()

    def closeEvent(self, event):
        if self.settings_window is not None:
            self.settings_window.close()
        if self.item_follower is not None:
            self.item_follower.close()
        super().closeEvent(event)


if __name__ == "__main__":
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    pet = DesktopPet()
    sys.exit(app.exec())