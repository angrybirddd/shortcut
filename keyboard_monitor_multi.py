#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多快捷键键盘监控程序
功能：支持APP/文件夹和文件的快捷键启动
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import json
import os
import sys
import subprocess
import threading
import platform
import uuid
from pathlib import Path

# 根据操作系统导入不同的键盘监听库
if platform.system() == "Windows":
    try:
        import pynput
        from pynput import keyboard
    except ImportError:
        print("请安装 pynput: pip install pynput")
        sys.exit(1)
elif platform.system() == "Darwin":  # macOS
    try:
        import pynput
        from pynput import keyboard
    except ImportError:
        print("请安装 pynput: pip install pynput")
        sys.exit(1)
else:  # Linux
    try:
        import pynput
        from pynput import keyboard
    except ImportError:
        print("请安装 pynput: pip install pynput")
        sys.exit(1)


class HotkeyEntry:
    """自定义快捷键输入控件"""
    def __init__(self, parent, width=15, **kwargs):
        self.entry = ttk.Entry(parent, width=width, **kwargs)
        self.entry._is_hotkey_entry = True  # 标记供全局点击处理使用
        self.entry.bind('<FocusIn>', self.on_focus_in)
        self.entry.bind('<FocusOut>', self.on_focus_out)
        
        self.capturing = False
        self.current_keys = set()
        self.modifier_keys = {'ctrl', 'alt', 'shift', 'cmd', 'super', 'space'}
        self.raw_value = ""
        self.is_macos = (platform.system() == 'Darwin')
        self.on_change_callback = None
        
        # 按键映射
        self.key_mapping = {
            'space': 'space',
            'return': 'enter',
            'tab': 'tab',
            'escape': 'esc',
            'backspace': 'backspace',
            'delete': 'delete',
            'up': 'up',
            'down': 'down',
            'left': 'left',
            'right': 'right',
            'home': 'home',
            'end': 'end',
            'prior': 'page_up',
            'next': 'page_down',
            'insert': 'insert',
            'print_screen': 'print_screen',
            'scroll_lock': 'scroll_lock',
            'pause': 'pause',
            'menu': 'menu'
        }
        
        # 功能键映射
        for i in range(1, 13):
            self.key_mapping[f'f{i}'] = f'f{i}'
        # 小键盘数字映射
        for d in range(0, 10):
            self.key_mapping[f'kp_{d}'] = str(d)
        # 常见符号到数字（Shift 行为）
        self.shift_symbol_to_digit = {
            '!': '1', '@': '2', '#': '3', '$': '4', '%': '5', '^': '6', '&': '7', '*': '8', '(': '9', ')': '0'
        }
        # macOS Option+数字对应的字符到数字（US 键盘布局常见）
        self.option_symbol_to_digit = {
            '¡': '1', '™': '2', '£': '3', '¢': '4', '∞': '5', '§': '6', '¶': '7', '•': '8', 'ª': '9', 'º': '0'
        }
        # macOS 下这些 keysym 名称对应 Option+数字
        self.macos_keysym_to_digit = {
            'exclamdown': '1', 'trademark': '2', 'sterling': '3', 'cent': '4', 'infinity': '5',
            'section': '6', 'paragraph': '7', 'bullet': '8', 'ordfeminine': '9', 'masculine': '0'
        }
        # macOS 顶部数字行硬件 keycode 到数字（Tk: event.keycode）
        self.macos_toprow_keycode_to_digit = {
            18: '1', 19: '2', 20: '3', 21: '4', 23: '5', 22: '6', 26: '7', 28: '8', 25: '9', 29: '0'
        }
    
    def pack(self, **kwargs):
        """包装Entry的pack方法"""
        return self.entry.pack(**kwargs)
    
    def get(self):
        """获取当前值"""
        # 返回规范化的内部值
        return self.raw_value or self.entry.get()
    
    def set(self, value):
        """设置值（支持macOS符号与通用文本），内部保持规范化字符串。"""
        normalized = self.normalize_hotkey_input(value)
        self.raw_value = normalized
        display = self.format_display(normalized)
        
        self.entry.delete(0, tk.END)
        if not display:
            self.show_placeholder()
        else:
            self.entry.insert(0, display)
            self.entry.config(foreground='black')
        return True

    def show_placeholder(self):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, "按下快捷键...")
        self.entry.config(foreground='gray')

    def clear_hotkey(self):
        """清空当前快捷键显示"""
        self.raw_value = ""
        self.current_keys.clear()
        self.show_placeholder()

    def normalize_hotkey_input(self, hotkey_str):
        """将任意输入（包含macOS符号或通用文本）归一化为 ctrl/alt/shift/cmd 等形式。"""
        if not hotkey_str:
            return ""
        s = hotkey_str.strip()
        # 将macOS符号替换为通用标识
        symbol_to_token = {
            '⌘': 'cmd',
            '⌥': 'alt',
            '⌃': 'ctrl',
            '⇧': 'shift',
            '⏎': 'enter', '↩': 'enter',
            '⎋': 'esc',
            '⇥': 'tab',
            '⌫': 'backspace',
            '⌦': 'delete',
            '↑': 'up', '↓': 'down', '←': 'left', '→': 'right',
            '⇞': 'page_up', '⇟': 'page_down',
            '␣': 'space',
        }
        # 支持用户用空格+加号或直接符号粘贴
        parts = [p for p in s.replace(' ', '').split('+') if p]
        tokens = []
        for p in parts:
            # 符号映射
            mapped = symbol_to_token.get(p, None)
            if mapped:
                tokens.append(mapped)
                continue
            # F键
            if len(p) >= 2 and (p[0] in ('f', 'F')) and p[1:].isdigit():
                tokens.append(p.lower())
                continue
            # 单字符主键
            if len(p) == 1 and p.isalnum():
                tokens.append(p.lower())
                continue
            # 通用关键字
            t = p.lower()
            alias = {
                'control': 'ctrl', 'option': 'alt', 'command': 'cmd', 'super': 'cmd',
                'return': 'enter', 'escape': 'esc', 'pgup': 'page_up', 'pgdn': 'page_down',
            }
            tokens.append(alias.get(t, t))
        # 排序修饰键并生成规范字符串
        mods = []
        main = []
        for k in tokens:
            if k in self.modifier_keys:
                mods.append(k)
            else:
                main.append(k)
        modifier_order = ['ctrl', 'alt', 'shift', 'cmd', 'super', 'space']
        sorted_modifiers = [m for m in modifier_order if m in mods]
        normalized = '+'.join(sorted_modifiers + main)
        return normalized

    def format_display(self, normalized_hotkey):
        """根据平台生成显示友好的字符串：
        - 在macOS下显示 ⌘ ⌥ ⌃ ⇧ 等符号
        - 其他平台保持原样
        """
        if not normalized_hotkey:
            return ""
        is_macos = (platform.system() == 'Darwin')
        if not is_macos:
            return normalized_hotkey
        token_to_symbol = {
            'cmd': '⌘', 'alt': '⌥', 'ctrl': '⌃', 'shift': '⇧',
            'enter': '⏎', 'esc': '⎋', 'tab': '⇥', 'backspace': '⌫', 'delete': '⌦',
            'up': '↑', 'down': '↓', 'left': '←', 'right': '→',
            'page_up': '⇞', 'page_down': '⇟', 'space': '␣',
        }
        parts = [t.strip() for t in normalized_hotkey.split('+') if t.strip()]
        display_parts = []
        for t in parts:
            # F1..F12 保持
            if (len(t) >= 2 and t[0] == 'f' and t[1:].isdigit()):
                display_parts.append(t.upper())
                continue
            # 单字符字母/数字保持大写
            if len(t) == 1 and t.isalnum():
                display_parts.append(t.upper())
                continue
            display_parts.append(token_to_symbol.get(t, t))
        return '+'.join(display_parts)
    
    def on_focus_in(self, event):
        """获得焦点时开始捕获"""
        self.capturing = True
        self.clear_hotkey()
        
        # 绑定按键事件
        self.entry.bind('<KeyPress>', self.on_key_press)
        self.entry.bind('<KeyRelease>', self.on_key_release)
    
    def on_focus_out(self, event):
        """失去焦点时停止捕获"""
        self.capturing = False
        val = self.entry.get()
        if val == "按下快捷键...":
            if self.raw_value:
                # 恢复之前的值
                display = self.format_display(self.raw_value)
                self.entry.delete(0, tk.END)
                self.entry.insert(0, display)
                self.entry.config(foreground='black')
            else:
                # 保持占位符
                pass
        else:
             # 如果用户手动输入了文本，尝试解析
             if val:
                 self.set(val)
             else:
                 # 用户清空了输入
                 self.raw_value = ""
                 self.show_placeholder()
        
        # 解绑按键事件
        self.entry.unbind('<KeyPress>')
        self.entry.unbind('<KeyRelease>')

        # 触发回调
        if self.on_change_callback:
            self.on_change_callback()
    
    def on_key_press(self, event):
        """处理按键按下事件"""
        if not self.capturing:
            return
        
        # 获取按键名称
        key_name = event.keysym.lower()

        if key_name == 'backspace':
            had_value = bool(self.raw_value)
            self.clear_hotkey()
            if had_value and self.on_change_callback:
                self.on_change_callback()
            return "break"
        
        # 处理修饰键
        if key_name in ['control_l', 'control_r']:
            key_name = 'ctrl'
        elif key_name in ['alt_l', 'alt_r']:
            key_name = 'alt'
        elif key_name in ['option_l', 'option_r']:
            key_name = 'alt'
        elif key_name in ['shift_l', 'shift_r']:
            key_name = 'shift'
        elif key_name in ['super_l', 'super_r']:
            key_name = 'super'
        elif key_name in ['command_l', 'command_r', 'meta_l', 'meta_r', 'command']:
            key_name = 'cmd'
        else:
            # 归一化非修饰键
            mapped = self.key_mapping.get(key_name)
            if mapped:
                key_name = mapped
            else:
                # macOS 下尽量将数字行识别为数字
                if self.is_macos:
                    try:
                        # 先根据 keysym 名称映射（处理 exclamdown 等）
                        if key_name in self.macos_keysym_to_digit:
                            key_name = self.macos_keysym_to_digit[key_name]
                        else:
                            # 再尝试硬件 keycode
                            kc = getattr(event, 'keycode', None)
                            if kc in self.macos_toprow_keycode_to_digit:
                                key_name = self.macos_toprow_keycode_to_digit[kc]
                            else:
                                # 最后尝试字符映射（Shift/Option 符号反向映射）
                                ch = getattr(event, 'char', '') or ''
                                if ch in self.shift_symbol_to_digit:
                                    key_name = self.shift_symbol_to_digit[ch]
                                elif ch in self.option_symbol_to_digit:
                                    key_name = self.option_symbol_to_digit[ch]
                                # 退路：单字符字母/数字
                                elif len(ch) == 1 and ch.isalnum():
                                    key_name = ch.lower()
                    except Exception:
                        pass
        
        # 添加到当前按键集合
        self.current_keys.add(key_name)
        
        # 如果不是修饰键，说明快捷键输入完成
        if key_name not in self.modifier_keys:
            self.finish_capture()
        
        # 阻止默认行为
        return "break"
    
    def on_key_release(self, event):
        """处理按键释放事件"""
        if not self.capturing:
            return
        
        # 如果释放的是 space 且当前只按下了 space，说明是单独按键，触发完成
        key_name = event.keysym.lower()
        if key_name == 'space' and self.current_keys == {'space'}:
            self.finish_capture()

        # 阻止默认行为
        return "break"
    
    def finish_capture(self):
        """完成快捷键捕获"""
        if len(self.current_keys) == 0:
            return
        
        # 构建快捷键字符串
        modifiers = []
        main_key = None
        
        for key in self.current_keys:
            if key in self.modifier_keys:
                modifiers.append(key)
            else:
                main_key = key
        
        # 如果没有主键，我们需要检查是否是允许的单键（如Space）
        # 或者组合键全是修饰键的情况（如Ctrl+Space，现在Space也是修饰键）
        if main_key is None:
            # 必须包含至少一个按键
            if not modifiers:
                return
            # 如果只有Space，或者是修饰键组合（如Ctrl+Space），我们都允许
            # 只要不是空的就行
            pass
        
        # 排序修饰键
        modifier_order = ['ctrl', 'alt', 'shift', 'cmd', 'super', 'space']
        sorted_modifiers = []
        for mod in modifier_order:
            if mod in modifiers:
                sorted_modifiers.append(mod)
        
        # 构建最终字符串
        parts = sorted_modifiers[:]
        if main_key:
            parts.append(main_key)
            
        hotkey_str = '+'.join(parts)
        
        # 更新内部值与显示
        self.raw_value = hotkey_str
        display = self.format_display(hotkey_str)
        self.entry.delete(0, tk.END)
        self.entry.insert(0, display)
        self.entry.config(foreground='black')
        
        # 保持捕获状态，以便同一输入框可以再次捕获新的组合
        self.current_keys.clear()
        
        # 真正移除焦点，触发 on_focus_out
        try:
            # 尝试将焦点移动到根窗口，确保Entry失去焦点
            self.entry.winfo_toplevel().focus_set()
        except Exception:
            pass


class ShortcutItem:
    """单个快捷键配置项"""
    def __init__(self, path="", hotkey="", enabled=True, id=None, params=None):
        self.id = id or str(uuid.uuid4())
        self.path = path
        self.hotkey = hotkey
        self.enabled = enabled
        self.params = params or {}
        self.selected = False  # 用于UI选择

    def to_dict(self):
        return {
            "id": self.id,
            "path": self.path,
            "hotkey": self.hotkey,
            "enabled": self.enabled,
            "params": self.params
        }
    
    @classmethod
    def from_dict(cls, data):
        return cls(
            id=data.get("id"),
            path=data.get("path", "") or data.get("file_path", ""),  # 兼容旧字段
            hotkey=data.get("hotkey", ""),
            enabled=data.get("enabled", True),
            params=data.get("params", {})
        )


class MultiKeyboardMonitor:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("✨  快捷键助手  ✨")
        self.root.geometry("900x600")
        self.root.resizable(True, True)
        
        # 配置路径
        config_name = "multi_keyboard_config.json"
        try:
            if getattr(sys, "frozen", False):
                system_name = platform.system()
                if system_name == "Darwin":
                    base_dir = Path.home() / "Library" / "Application Support" / "Shortcut"
                elif system_name == "Windows":
                    appdata = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
                    base_dir = Path(appdata) / "Shortcut"
                else:
                    base_dir = Path.home() / ".config" / "shortcut"
                base_dir.mkdir(parents=True, exist_ok=True)
                self.config_file = str(base_dir / config_name)
            else:
                self.config_file = config_name
        except Exception:
            self.config_file = config_name
            
        # 加载配置
        self.shortcuts = {"apps": [], "folders": [], "files": [], "windows": [], "urls": []}
        self.load_config()
        
        # 当前视图状态
        self.current_view = "apps"  # "apps", "folders", "files"
        self.row_widgets = [] # 存储当前显示的行控件引用
        self.selected_row_index = None # 当前选中的行索引
        
        # 监控状态
        self.helper_procs = {} # Map[uuid, subprocess.Popen]
        self.helper_threads = {} # Map[uuid, threading.Thread]
        
        # 创建界面
        self.create_widgets()
        
        # 绑定关闭事件
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # 启动初始监控
        self.start_all_monitors()
        
    def load_config(self):
        """加载配置，支持旧版本迁移"""
        try:
            if os.path.exists(self.config_file):
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    
                # 检查是否是新格式
                if "apps" in data or "files" in data or "folders" in data or "windows" in data or "urls" in data:
                    for item in data.get("apps", []):
                        self.shortcuts["apps"].append(ShortcutItem.from_dict(item))
                    for item in data.get("folders", []):
                        self.shortcuts["folders"].append(ShortcutItem.from_dict(item))
                    for item in data.get("files", []):
                        self.shortcuts["files"].append(ShortcutItem.from_dict(item))
                    for item in data.get("windows", []):
                        self.shortcuts["windows"].append(ShortcutItem.from_dict(item))
                    for item in data.get("urls", []):
                        self.shortcuts["urls"].append(ShortcutItem.from_dict(item))
                else:
                    # 旧格式迁移
                    print("检测到旧版配置，正在迁移...")
                    migrated_files = []
                    for key, val in data.items():
                        if key.startswith("hotkey_") and isinstance(val, dict):
                            item = ShortcutItem.from_dict(val)
                            migrated_files.append(item)
                    self.shortcuts["files"] = migrated_files
                    self.shortcuts["apps"] = []
                    self.shortcuts["folders"] = []
                    self.shortcuts["windows"] = []
        except Exception as e:
            print(f"加载配置失败: {e}")
            self.shortcuts = {"apps": [], "folders": [], "files": [], "windows": [], "urls": []}

    def create_widgets(self):
        """构建新版UI布局"""
        # 主体区域 (左右布局)
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        # 左侧侧边栏
        sidebar = ttk.Frame(main_frame, width=150)
        sidebar.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        
        self.btn_apps = ttk.Button(sidebar, text="APP", command=lambda: self.switch_view("apps"))
        self.btn_apps.pack(fill=tk.X, pady=5)

        self.btn_folders = ttk.Button(sidebar, text="文件夹", command=lambda: self.switch_view("folders"))
        self.btn_folders.pack(fill=tk.X, pady=5)
        
        self.btn_files = ttk.Button(sidebar, text="文件", command=lambda: self.switch_view("files"))
        self.btn_files.pack(fill=tk.X, pady=5)

        self.btn_urls = ttk.Button(sidebar, text="浏览器", command=lambda: self.switch_view("urls"))
        self.btn_urls.pack(fill=tk.X, pady=5)

        self.btn_windows = ttk.Button(sidebar, text="窗口比例调整", command=lambda: self.switch_view("windows"))
        self.btn_windows.pack(fill=tk.X, pady=5)

        ttk.Frame(sidebar).pack(expand=True, fill=tk.Y)
        help_footer = ttk.Frame(sidebar)
        help_footer.pack(side=tk.BOTTOM, fill=tk.X)
        ttk.Separator(help_footer, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=(0, 4))
        ttk.Button(help_footer, text="使用说明", command=self.show_help_dialog).pack(fill=tk.X, ipady=4)

        # 右侧功能区
        content_area = ttk.Frame(main_frame, relief=tk.GROOVE, borderwidth=1)
        content_area.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        
        # 标题栏
        header_frame = ttk.Frame(content_area, padding=5)
        header_frame.pack(side=tk.TOP, fill=tk.X)
        
        # 快捷键标题 (右侧)
        # 宽度适配 HotkeyEntry (width=12) + padding
        lbl_h_hotkey = ttk.Label(header_frame, text="快捷键", width=15, anchor="center")
        lbl_h_hotkey.pack(side=tk.RIGHT, padx=5)
        
        # 路径标题 (左侧)
        self.lbl_h_path = ttk.Label(header_frame, text="路径")
        # padx=30 预留勾选框位置
        self.lbl_h_path.pack(side=tk.LEFT, padx=(30, 5), fill=tk.X, expand=True)
        
        ttk.Separator(content_area, orient=tk.HORIZONTAL).pack(fill=tk.X)
        
        # 列表滚动区域
        self.canvas = tk.Canvas(content_area)
        scrollbar = ttk.Scrollbar(content_area, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = ttk.Frame(self.canvas)
        
        self.scroll_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )
        
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        
        self.canvas.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        
        # 确保 canvas 宽度适应
        def _on_canvas_configure(event):
            self.canvas.itemconfig(self.canvas.find_withtag("all")[0], width=event.width)
        self.canvas.bind("<Configure>", _on_canvas_configure)

        # 绑定鼠标滚轮
        def _on_mousewheel(event):
            self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")
        self.canvas.bind_all("<MouseWheel>", _on_mousewheel)

        # 功能区底部的 + - 按钮
        action_bar = ttk.Frame(content_area, padding=5)
        action_bar.pack(side=tk.BOTTOM, fill=tk.X)
        
        ttk.Button(action_bar, text=" + ", width=5, command=self.add_row).pack(side=tk.LEFT, padx=5)
        ttk.Button(action_bar, text=" - ", width=5, command=self.remove_rows).pack(side=tk.LEFT, padx=5)
        
        # 初始化视图
        self.switch_view("apps")
        # 全局点击监听用于处理快捷键输入框焦点
        self.root.bind_all("<Button-1>", self._handle_global_click, add="+")

    def switch_view(self, view_name):
        """切换视图"""
        self.current_view = view_name
        self.selected_row_index = None # 重置选择
        
        # 更新按钮样式
        for btn, name in [(self.btn_apps, "apps"), (self.btn_folders, "folders"), (self.btn_files, "files"), (self.btn_windows, "windows"), (self.btn_urls, "urls")]:
            if name == view_name:
                btn.state(['pressed'])
            else:
                btn.state(['!pressed'])
        
        # 更新标题
        if view_name == "windows":
            self.lbl_h_path.config(text=" 设置窗体宽度%    |    设置窗体高度%")
        elif view_name == "urls":
            self.lbl_h_path.config(text="网址 URL (例如 https://www.google.com)")
        else:
            self.lbl_h_path.config(text="路径")
            
        self.refresh_list()

    def _handle_global_click(self, event):
        """在点击空白区域时移除焦点（支持所有输入框）"""
        current_focus = self.root.focus_get()
        # 移除对 _is_hotkey_entry 的检查，使所有输入框点击外部都能失去焦点
        if not current_focus:
            return

        target_widget = event.widget
        if target_widget is current_focus:
            return

        def _blur_if_needed():
            focused = self.root.focus_get()
            if focused is current_focus:
                try:
                    target_widget.focus_set()
                except Exception:
                    try:
                        self.root.focus_set()
                    except Exception:
                        pass

        self.root.after_idle(_blur_if_needed)

    def show_help_dialog(self):
        """展示使用说明"""
        existing = getattr(self, "help_window", None)
        if existing and existing.winfo_exists():
            existing.lift()
            existing.focus_force()
            return

        win = tk.Toplevel(self.root)
        win.title("使用说明")
        win.geometry("520x560")
        win.resizable(True, True)
        win.transient(self.root)
        try:
            win.grab_set()
        except Exception:
            pass
        self.help_window = win

        container = ttk.Frame(win, padding=15)
        container.pack(fill=tk.BOTH, expand=True)

        ttk.Label(container, text="程序版本 V0.9.8 📖", font=("Helvetica", 12, "bold")).pack(anchor="w")

        text_frame = ttk.Frame(container)
        text_frame.pack(fill=tk.BOTH, expand=True, pady=(12, 12))

        help_text = tk.Text(text_frame, wrap="word", height=20)
        help_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=help_text.yview)
        help_text.configure(yscrollcommand=help_scroll.set)
        help_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        help_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        help_text.insert("1.0", self._get_help_text())
        help_text.configure(state="disabled")

        ttk.Button(container, text="关闭", command=self._close_help_dialog).pack(anchor="e")
        win.protocol("WM_DELETE_WINDOW", self._close_help_dialog)

    def _close_help_dialog(self):
        win = getattr(self, "help_window", None)
        if win and win.winfo_exists():
            win.destroy()
        self.help_window = None

    def _get_help_text(self):
        sections = [
            "欢迎使用快捷键助手！✨",
            "很高兴您选择这款小工具，希望它能成为您高效工作的得力帮手。\n\n"
            "开始使用，只需两步：\n"
            "1. 帮它获得\"权限\" 💡\n"
                "为了让快捷键在任何地方都能工作，它需要您授予两个权限：\n"
                "    ◦  辅助功能\n"
                "    ◦  输入监控\n"
                "您可以在 系统设置 -> 隐私与安全性 中找到它们并勾选本应用。\n"
                "注意！ 开启权限后，请重新打开本应用，相应监控功能才能工作。\n\n"

            "2. 配置快捷键 ⚙️\n"
            "  • 左侧切换 APP / 文件夹 / 文件 分类，点击界面下方 + 号添加目标。",
            "  • 点击快捷键输入框录入组合，勾选即可启用；取消勾选可暂停。",
            "  • 所有更改会自动保存。",
            "",
            "使用技巧 🎨：",
            "  • 快捷键以 macOS 风格显示：⌘=Command、⌥=Option、⌃=Control、⇧=Shift。",
            "  • 新建项目未设置快捷键时不会启动监控，请及时录入组合键。",
            "  • 删除条目：选中行后点击界面下方 - 号按钮即可立即移除。",
            "",
            "期待您的反馈 💬：",
            "  本着先能用，再好用的原则，程序还有许多不足（界面果味儿严重不足）. ",
            "  如果您遇到了使用问题或有让它变得更好的想法，请一定要告诉我！",
            "",
            "使用新的版本：",
            "  在使用新版本之前，请一定将系统设置 -> 隐私与安全性",
            "  在辅助功能 和 输入监控 中已经添加的Shortcut删除掉",
            "  这样新版本运行时，会重新请求这两个权限，再次授予即可体验新的版本 :)"
        ]
        return "\n".join(sections)

    def refresh_list(self):
        """刷新当前列表显示"""
        # 清空现有控件
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()
        self.row_widgets = []
        self.selected_row_index = None
        
        items = self.shortcuts[self.current_view]
        
        for i, item in enumerate(items):
            self.create_row_widget(i, item)

    def create_row_widget(self, index, item):
        """创建单行配置控件"""
        # 使用 tk.Frame 以支持背景色修改 (选中效果)
        row_frame = tk.Frame(self.scroll_frame, pady=2)
        row_frame.pack(fill=tk.X, pady=2)
        
        # 点击选择逻辑
        def on_click(event):
            self.select_row(index)
            
        # 绑定点击事件到 frame
        row_frame.bind("<Button-1>", on_click)
        
        # 1. 启用复选框
        enable_var = tk.BooleanVar(value=item.enabled)
        chk = ttk.Checkbutton(row_frame, variable=enable_var, command=lambda: self.on_item_toggle(item, enable_var))
        chk.pack(side=tk.LEFT, padx=5)
        
        # 3. 快捷键 (右侧)
        hk_entry = HotkeyEntry(row_frame, width=12)
        hk_entry.set(item.hotkey)
        hk_entry.pack(side=tk.RIGHT, padx=5)
        hk_entry.entry.bind("<Button-1>", lambda e: self.select_row(index), add="+")
        # 快捷键变更回调
        hk_entry.on_change_callback = lambda: self.on_hotkey_change(item, hk_entry)
        
        if self.current_view == "windows":
            # 宽
            tk.Label(row_frame, text="W:").pack(side=tk.LEFT, padx=(5,0))
            w_var = tk.StringVar(value=str(item.params.get("width", 100)))
            w_entry = ttk.Entry(row_frame, textvariable=w_var, width=5)
            w_entry.pack(side=tk.LEFT, padx=2)
            tk.Label(row_frame, text="%").pack(side=tk.LEFT)
            
            # 高
            tk.Label(row_frame, text="H:").pack(side=tk.LEFT, padx=(10,0))
            h_var = tk.StringVar(value=str(item.params.get("height", 100)))
            h_entry = ttk.Entry(row_frame, textvariable=h_var, width=5)
            h_entry.pack(side=tk.LEFT, padx=2)
            tk.Label(row_frame, text="%").pack(side=tk.LEFT)
            
            # 绑定事件
            w_entry.bind("<Button-1>", on_click)
            h_entry.bind("<Button-1>", on_click)
            
            def on_size_change(*args):
                try:
                    w = int(w_var.get())
                    h = int(h_var.get())
                    w = max(10, min(w, 300))
                    h = max(10, min(h, 300))
                    w_var.set(str(w))
                    h_var.set(str(h))
                    item.params["width"] = w
                    item.params["height"] = h
                    self.save_config_silent()
                except ValueError:
                    pass

            w_entry.bind("<FocusOut>", on_size_change)
            h_entry.bind("<FocusOut>", on_size_change)
            
            # 保存引用
            self.row_widgets.append({
                "frame": row_frame,
                "index": index,
                "item": item,
                "hk_entry": hk_entry,
                "enable_var": enable_var,
                "w_var": w_var,
                "h_var": h_var
            })
        else:
            # 2. 路径 (左侧，占据剩余空间)
            path_var = tk.StringVar(value=item.path)
            path_entry = ttk.Entry(row_frame, textvariable=path_var)
            path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
            path_entry.bind("<Button-1>", on_click) # 点击输入框也选中行
            # 路径变更监听
            path_entry.bind("<FocusOut>", lambda e: self.on_path_change(item, path_var))
            
            self.row_widgets.append({
                "frame": row_frame,
                "index": index,
                "item": item,
                "path_var": path_var,
                "hk_entry": hk_entry,
                "enable_var": enable_var
            })

    def select_row(self, index):
        """选中某一行"""
        self.selected_row_index = index
        
        # 更新视觉效果
        for widget_data in self.row_widgets:
            frame = widget_data["frame"]
            if widget_data["index"] == index:
                # 浅灰色高亮，适配不同系统
                if platform.system() == "Darwin":
                     frame.configure(bg="#ececec") 
                else:
                     frame.configure(bg="#e0e0e0")
            else:
                # 恢复默认背景色
                if platform.system() == "Darwin":
                    frame.configure(bg="systemWindowBody")
                else:
                    frame.configure(bg="SystemButtonFace")

    def add_row(self):
        """添加新行：直接弹出选择框，选中后立即生效"""
        if self.current_view == "windows":
            # 默认全屏
            new_item = ShortcutItem(hotkey="", enabled=True, params={"width": 100, "height": 100})
            self.shortcuts["windows"].append(new_item)
            self.refresh_list()
            self.save_config_silent()
            return

        if self.current_view == "urls":
            # URL 模式，添加一个空行供输入
            new_item = ShortcutItem(path="https://", enabled=True)
            self.shortcuts["urls"].append(new_item)
            self.refresh_list()
            self.save_config_silent()
            return

        path = None
        if self.current_view == "apps":
            if platform.system() == "Darwin":
                # macOS 上直接允许选择任意文件/包，避免额外的过滤选项
                path = filedialog.askopenfilename(
                    title="选择应用程序",
                    filetypes=[("All Files", "*")],
                    initialdir="/Applications"
                )
            else:
                path = filedialog.askopenfilename(
                    title="选择可执行文件",
                    filetypes=[("Executables", "*.exe;*.bat;*.cmd"), ("All Files", "*.*")]
                )
        elif self.current_view == "folders":
            path = filedialog.askdirectory(title="选择文件夹")
        else:
            path = filedialog.askopenfilename(title="选择文件")
            
        if not path:
            return # 用户取消

        # 创建新项，默认启用
        new_item = ShortcutItem(path=path, enabled=True)
        self.shortcuts[self.current_view].append(new_item)
        self.refresh_list()
        
        # 自动保存并开启监控（如果配置了快捷键，但新添加的通常没有快捷键）
        # 这里新项没有快捷键，所以不会启动helper，但需要保存
        self.save_config_silent()

    def remove_rows(self):
        """删除选中的行"""
        if self.selected_row_index is None:
            messagebox.showinfo("提示", "请先点击选择要删除的项目")
            return
            
        # 获取要删除的项
        current_list = self.shortcuts[self.current_view]
        if 0 <= self.selected_row_index < len(current_list):
            item_to_remove = current_list[self.selected_row_index]
            
            # 停止该项的监控
            self._stop_helper_process(item_to_remove.id)
            
            # 删除
            del current_list[self.selected_row_index]
            
            # 刷新UI和保存
            self.refresh_list()
            self.save_config_silent()

    def save_config_silent(self):
        """静默保存配置"""
        data = {
            "apps": [item.to_dict() for item in self.shortcuts["apps"]],
            "folders": [item.to_dict() for item in self.shortcuts["folders"]],
            "files": [item.to_dict() for item in self.shortcuts["files"]],
            "windows": [item.to_dict() for item in self.shortcuts["windows"]],
            "urls": [item.to_dict() for item in self.shortcuts["urls"]]
        }
        
        try:
            with open(self.config_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"自动保存失败: {e}")

    def on_item_toggle(self, item, var):
        """复选框切换"""
        is_enabled = var.get()
        item.enabled = is_enabled
        self.save_config_silent()
        
        if is_enabled:
            # 尝试启动监控
            if item.hotkey:
                self._start_helper_process(item.id, item.hotkey)
        else:
            # 停止监控
            self._stop_helper_process(item.id)

    def on_path_change(self, item, var):
        """路径修改"""
        new_path = var.get().strip()
        if item.path != new_path:
            item.path = new_path
            self.save_config_silent()
            # 路径改变不需要重启监控，因为on_hotkey_trigger是实时读取item.path

    def on_hotkey_change(self, item, hk_entry):
        """快捷键修改"""
        new_hotkey = hk_entry.get().strip()
        if item.hotkey != new_hotkey:
            item.hotkey = new_hotkey
            self.save_config_silent()
            
            # 重启监控
            if item.enabled and item.hotkey:
                self._start_helper_process(item.id, item.hotkey)
            else:
                self._stop_helper_process(item.id)

    def start_all_monitors(self):
        """启动所有已启用且有快捷键的项目的监控"""
        all_items = self.shortcuts["apps"] + self.shortcuts["folders"] + self.shortcuts["files"] + self.shortcuts["windows"] + self.shortcuts["urls"]
        for item in all_items:
            if item.enabled and item.hotkey:
                self._start_helper_process(item.id, item.hotkey)

    def _start_helper_process(self, item_id, hotkey_str):
        """启动助手进程"""
        # 停止旧的（如果有）
        self._stop_helper_process(item_id)
        
        if not hotkey_str:
            return

        helper_executable = None
        try:
            if getattr(sys, 'frozen', False):
                exe_dir = Path(sys.executable).parent
                candidate = exe_dir / 'hotkey_helper_safe'
                if candidate.exists() and os.access(candidate, os.X_OK):
                    helper_executable = str(candidate)
        except Exception:
            pass

        if helper_executable is None:
            base_dir = Path(__file__).resolve().parent
            helper_path = base_dir / 'hotkey_helper_safe.py'
            if not helper_path.exists():
                helper_path = Path("hotkey_helper_safe.py").resolve()
                
            cmd = [sys.executable, str(helper_path), '--hotkey', hotkey_str]
        else:
            cmd = [helper_executable, '--hotkey', hotkey_str]

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            self.helper_procs[item_id] = proc

            def reader():
                try:
                    if proc.stdout:
                        for line in proc.stdout:
                            line = line.strip()
                            if line == 'FIRE':
                                self.root.after(0, lambda: self.on_hotkey_trigger(item_id))
                except Exception:
                    pass

            t = threading.Thread(target=reader, daemon=True)
            self.helper_threads[item_id] = t
            t.start()
        except Exception as e:
            print(f"启动监控失败 {hotkey_str}: {e}")

    def _stop_helper_process(self, item_id):
        proc = self.helper_procs.pop(item_id, None)
        self.helper_threads.pop(item_id, None)
        if proc:
            try:
                proc.terminate()
                proc.wait(timeout=0.5)
            except Exception:
                try:
                    proc.kill()
                except:
                    pass

    def _stop_all_helpers(self):
        for uid in list(self.helper_procs.keys()):
            self._stop_helper_process(uid)

    def on_hotkey_trigger(self, item_id):
        """快捷键触发回调"""
        # 查找 item
        found_item = None
        found_category = None
        for cat_name, cat_items in self.shortcuts.items():
            for item in cat_items:
                if item.id == item_id:
                    found_item = item
                    found_category = cat_name
                    break
            if found_item:
                break
        
        if not found_item:
            return
        
        if found_category == "windows":
            width_pct = found_item.params.get("width", 100)
            height_pct = found_item.params.get("height", 100)
            self.apply_window_resize(width_pct, height_pct)
        else:
            self.run_file(found_item.path)

    def apply_window_resize(self, width_pct, height_pct):
        """按照百分比调整当前前台窗口尺寸"""
        try:
            w = int(width_pct)
            h = int(height_pct)
        except (TypeError, ValueError):
            print("窗口比例需要是整数百分比")
            return

        # 合理范围：10%~300%，避免极端值导致异常
        w = max(10, min(w, 300))
        h = max(10, min(h, 300))

        system = platform.system()
        if system == "Darwin":
            self._resize_foreground_window_macos(w, h)
        else:
            print(f"窗口比例调整暂不支持当前平台: {system}")

    def _resize_foreground_window_macos(self, width_pct, height_pct):
        """在 macOS 上通过 AppleScript 调整前台窗口"""
        script = f"""
set targetWidth to {width_pct}
set targetHeight to {height_pct}

-- 获取屏幕大小
tell application "Finder"
    set desktopBounds to bounds of window of desktop
end tell
set screenWidth to item 3 of desktopBounds
set screenHeight to item 4 of desktopBounds

-- 计算目标尺寸
set newWidth to screenWidth * targetWidth / 100
set newHeight to screenHeight * targetHeight / 100
set newX to (screenWidth - newWidth) / 2

-- 调整前台窗口
tell application "System Events"
    set frontApp to first application process whose frontmost is true
    set appName to name of frontApp
    tell frontApp
        try
            if (count of windows) is 0 then
                return "ERR_NO_WIN:" & appName
            end if
            set appWindow to window 1
            set position of appWindow to {{newX, 0}}
            set size of appWindow to {{newWidth, newHeight}}
            return "OK:" & appName
        on error errMsg
            return "ERR:" & errMsg
        end try
    end tell
end tell
""".strip()

        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=5
            )

            output = (result.stdout or "").strip()
            
            # 处理结果
            if output.startswith("OK:"):
                pass
            elif output.startswith("ERR_NO_WIN:"):
                app_name = output.split(":", 1)[1]
                # 如果是 Python 且找不到窗口，说明可能是 Tkinter 自身
                # 尝试调整自身窗口
                if "Python" in app_name or "Shortcut" in app_name:
                     self._resize_self_window(width_pct, height_pct)
                else:
                    print(f"窗口调整失败: 找不到 {app_name} 的窗口")
            elif output.startswith("ERR:"):
                print(f"窗口调整失败: {output}")
            elif result.returncode != 0:
                 print(f"窗口调整失败: {(result.stderr or result.stdout or '').strip()}")
                 
        except Exception as e:
            print(f"窗口调整异常: {e}")

    def _resize_self_window(self, width_pct, height_pct):
        """调整自身窗口大小 (Tkinter)"""
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        
        new_width = int(screen_width * width_pct / 100)
        new_height = int(screen_height * height_pct / 100)
        new_x = int((screen_width - new_width) / 2)
        
        # 移动到中上位置 (x=居中, y=0) 并调整大小
        self.root.geometry(f"{new_width}x{new_height}+{new_x}+0")
        print(f"已调整自身窗口大小: {new_width}x{new_height}")

    def run_file(self, file_path):
        """运行文件/APP"""
        if not file_path: 
            return
            
        try:
            # 简单的 URL 检测
            if file_path.lower().startswith(('http://', 'https://', 'www.')):
                import webbrowser
                url = file_path
                if file_path.lower().startswith('www.'):
                    url = 'http://' + file_path
                webbrowser.open(url)
                return

            file_path = os.path.abspath(file_path)
            if platform.system() == "Darwin":
                subprocess.Popen(['open', file_path])
            elif platform.system() == "Windows":
                os.startfile(file_path)
            else:
                subprocess.Popen(['xdg-open', file_path])
        except Exception as e:
            print(f"运行失败: {e}")

    def on_closing(self):
        self._stop_all_helpers()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    app = MultiKeyboardMonitor()
    app.run()

if __name__ == "__main__":
    main()
