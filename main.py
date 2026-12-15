import sys
import os
import configparser
import urllib.request
import zipfile
import threading
import shutil
from PySide6.QtWidgets import QApplication, QWidget, QLabel, QVBoxLayout, QPushButton, QMessageBox
from PySide6.QtGui import QImageReader, QPixmap, QPainter, QTransform, QColor, QPen, QIcon
from PySide6.QtCore import Qt, QTimer, QSize

# 只有 Windows 才有 ctypes.windll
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


class SettingsWindow(QWidget):
    def __init__(self, pet):
        super().__init__()
        self.pet = pet
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.Popup)
        self.setAttribute(Qt.WA_TranslucentBackground)

        num_roles = len(self.pet.available_roles)
        self.resize(170, 60 + num_roles * 34)
        self.bg_color = QColor("#F0C2CC")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)

        text_style = """
            QPushButton {
                background-color: transparent;
                color: #555555;
                border-radius: 6px;
                padding: 4px;
                font-size: 13px;
                font-weight: bold;
                text-align: left;
            }
            QPushButton:hover { background-color: rgba(255, 255, 255, 0.6); }
            QPushButton:pressed { background-color: rgba(255, 255, 255, 0.9); }
        """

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

        btn_update = QPushButton("检查更新", self)
        btn_update.setStyleSheet(text_style)
        btn_update.clicked.connect(self.pet.check_update)
        layout.addWidget(btn_update)

        btn_quit = QPushButton("❌ 退出", self)
        btn_quit.setStyleSheet("""
            QPushButton { background-color: transparent; color: #000000; border-radius: 6px; padding: 4px; font-size: 13px; font-weight: bold; text-align: left; }
            QPushButton:hover { background-color: rgba(255, 100, 100, 0.2); }
        """)
        btn_quit.clicked.connect(QApplication.quit)
        layout.addWidget(btn_quit)

        self.update_theme(self.pet.current_role)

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
            "xiaoxiaoli": "#eb8c58"
        }
        self.bg_color = QColor(default_colors.get(role, "#E0E0E0"))
        self.update()

    def change_role(self, role_name):
        self.pet.switch_role(role_name)
        self.update_theme(role_name)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor(0, 0, 0, 20))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(1, 1, self.width() - 2, self.height() - 2, 10, 10)
        painter.setBrush(self.bg_color)
        painter.drawRoundedRect(2, 2, self.width() - 4, self.height() - 4, 8, 8)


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

        # Windows 才启用全局键盘监听
        self.prev_key_state = [False] * 256
        self.key_poll_timer = QTimer(self)
        self.key_poll_timer.timeout.connect(self.poll_keyboard)
        if IS_WINDOWS:
            self.user32 = ctypes.windll.user32
            self.key_poll_timer.start(10)

        self.settings_window = None

        self.global_click_timer = QTimer(self)
        self.global_click_timer.timeout.connect(self.check_global_click)
        self.global_click_timer.start(50)
        self.left_key_was_down = False

        self.load_gif(self.current_gif_path)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.width() - self.width() - 50, screen.height() - self.height() - 50)

        self.update_window_icon(self.current_role)
        self.show()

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
            "xiaoxiaoli": "小小狸"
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
            cursor_pos = self.cursor().pos()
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
                    if item == "icons":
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
            if config.has_section('Settings') and config.has_option('Settings', 'role'):
                self.current_role = config.get('Settings', 'role')

    def save_config(self):
        config = configparser.ConfigParser()
        path = os.path.join(get_base_dir(), "config.ini")
        if os.path.exists(path):
            config.read(path, encoding='utf-8')
        if not config.has_section('Settings'):
            config.add_section('Settings')
        config.set('Settings', 'role', self.current_role)
        with open(path, 'w', encoding='utf-8') as f:
            config.write(f)

    def switch_role(self, role_name):
        if self.current_role == role_name:
            return
        self.current_role = role_name
        self.save_config()
        self.update_window_icon(self.current_role)
        self.reset_to_idle()

    def check_update(self):
        if self.settings_window is not None:
            self.settings_window.close()

        update_url = "https://gitee.com/what-in-the-world/mie-mie/raw/master/maqingqing.zip"
        print(f"\n--- 开始检查更新 ---\n目标链接: {update_url}")

        def download_task():
            try:
                external_assets = os.path.join(get_base_dir(), "assets")
                if not os.path.exists(external_assets):
                    os.makedirs(external_assets)
                temp_zip = os.path.join(external_assets, "temp_update.zip")

                req = urllib.request.Request(
                    update_url,
                    headers={
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                        'Accept': '*/*',
                        'Referer': 'https://gitee.com/'
                    }
                )
                with urllib.request.urlopen(req, timeout=30) as response, open(temp_zip, 'wb') as out_file:
                    out_file.write(response.read())

                remote_version = None
                with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
                    names = zip_ref.namelist()
                    ver_files = [n for n in names if n.lower().endswith("version.txt")]
                    if ver_files:
                        with zip_ref.open(ver_files[0]) as vf:
                            remote_version = vf.read().decode("utf-8").strip()

                local_version = self.get_local_version()
                if remote_version is not None and remote_version == local_version:
                    os.remove(temp_zip)
                    QTimer.singleShot(0, lambda: self.show_update_message("无需更新"))
                    return

                temp_extract = os.path.join(external_assets, "_temp_extract")
                if os.path.exists(temp_extract):
                    shutil.rmtree(temp_extract)
                os.makedirs(temp_extract)

                with zipfile.ZipFile(temp_zip, 'r') as zip_ref:
                    zip_ref.extractall(temp_extract)

                items = os.listdir(temp_extract)
                for i in list(items):
                    if i.lower() == "version.txt":
                        os.remove(os.path.join(temp_extract, i))
                        items.remove(i)

                if len(items) == 1 and os.path.isdir(os.path.join(temp_extract, items[0])):
                    role_folder = os.path.join(temp_extract, items[0])
                    role_name = items[0]
                    target_role_folder = os.path.join(external_assets, role_name)
                    if os.path.exists(target_role_folder):
                        shutil.rmtree(target_role_folder)
                    shutil.move(role_folder, target_role_folder)
                else:
                    fallback_role = "maqingqing"
                    target_role_folder = os.path.join(external_assets, fallback_role)
                    os.makedirs(target_role_folder, exist_ok=True)
                    for item in items:
                        src = os.path.join(temp_extract, item)
                        dst = os.path.join(target_role_folder, item)
                        if os.path.exists(dst):
                            os.remove(dst)
                        shutil.move(src, dst)

                os.remove(temp_zip)
                if os.path.exists(temp_extract):
                    shutil.rmtree(temp_extract)

                if remote_version:
                    self.save_local_version(remote_version)

                QTimer.singleShot(0, self.on_update_finished)

            except Exception as e:
                QTimer.singleShot(0, lambda: self.show_update_message(f"更新失败: {e}"))

        threading.Thread(target=download_task, daemon=True).start()

    def get_local_version(self):
        config = configparser.ConfigParser()
        path = os.path.join(get_base_dir(), "config.ini")
        if os.path.exists(path):
            config.read(path, encoding='utf-8')
            if config.has_section('Update') and config.has_option('Update', 'version'):
                return config.get('Update', 'version')
        return "0.0"

    def save_local_version(self, ver):
        config = configparser.ConfigParser()
        path = os.path.join(get_base_dir(), "config.ini")
        if os.path.exists(path):
            config.read(path, encoding='utf-8')
        if not config.has_section('Update'):
            config.add_section('Update')
        config.set('Update', 'version', ver)
        with open(path, 'w', encoding='utf-8') as f:
            config.write(f)

    def on_update_finished(self):
        self.scan_roles()
        if self.available_roles:
            self.current_role = self.available_roles[-1]
            self.save_config()
            self.update_window_icon(self.current_role)
            self.reset_to_idle()
        self.show_update_message("更新成功！右键面板查看新角色。")

    def show_update_message(self, msg):
        QMessageBox.information(self, "更新提示", msg)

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

        self.settings_window = SettingsWindow(self)

        x = self.x() - self.settings_window.width() - 10
        y = self.y()
        if x < 0:
            x = self.x() + self.width() + 10

        self.settings_window.move(x, y)
        self.settings_window.show()

    def closeEvent(self, event):
        if self.settings_window is not None:
            self.settings_window.close()
        super().closeEvent(event)


if __name__ == "__main__":
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    pet = DesktopPet()
    sys.exit(app.exec())