#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
独立热键助手进程：确保pynput的实例化与运行在该进程的主线程中（Listener.run）。
通过stdout输出事件行给父进程，避免在GUI主进程中触发macOS 15下的非法指令问题。
"""

import sys
import os
import time
import argparse
import platform

try:
    from pynput import keyboard
except Exception as e:
    print(f"ERR: failed to import pynput: {e}", flush=True)
    sys.exit(2)


def parse_hotkey_to_set(hotkey_str):
    tokens = [t.strip().lower() for t in hotkey_str.split('+') if t.strip()]
    result = set()
    special_keys = {
        "space", "enter", "tab", "esc", "backspace", "delete", "insert",
        "up", "down", "left", "right", "home", "end",
        "page_up", "page_down", "pageup", "pagedown",
    }
    fn_keys = {f"f{i}" for i in range(1, 13)}
    for t in tokens:
        if t in ("ctrl", "control"):
            result.add("ctrl")
        elif t in ("alt", "option"):
            result.add("alt")
        elif t in ("shift",):
            result.add("shift")
        elif t in ("cmd", "command", "meta", "super"):
            result.add("cmd")
        elif t in special_keys:
            if t == "pageup":
                t = "page_up"
            elif t == "pagedown":
                t = "page_down"
            result.add(t)
        elif t in fn_keys:
            result.add(t)
        elif len(t) == 1 and t.isalnum():
            result.add(t)
        else:
            raise ValueError(f"unsupported key: {t}")
    if not result:
        raise ValueError("hotkey set is empty")
    return result


def canonicalize_key(key):
    from pynput.keyboard import Key, KeyCode
    if isinstance(key, Key):
        mapping = {
            Key.ctrl: "ctrl", getattr(Key, "ctrl_l", Key.ctrl): "ctrl", getattr(Key, "ctrl_r", Key.ctrl): "ctrl",
            Key.alt: "alt", getattr(Key, "alt_l", Key.alt): "alt", getattr(Key, "alt_r", Key.alt): "alt",
            Key.shift: "shift", getattr(Key, "shift_l", Key.shift): "shift", getattr(Key, "shift_r", Key.shift): "shift",
            getattr(Key, "cmd", None) or getattr(Key, "cmd_l", None) or getattr(Key, "cmd_r", None): "cmd",
            Key.space: "space",
            Key.enter: "enter",
            Key.tab: "tab",
            Key.esc: "esc",
            Key.f1: "f1", Key.f2: "f2", Key.f3: "f3", Key.f4: "f4",
            Key.f5: "f5", Key.f6: "f6", Key.f7: "f7", Key.f8: "f8",
            Key.f9: "f9", Key.f10: "f10", Key.f11: "f11", Key.f12: "f12",
            # extended special keys
            getattr(Key, "up", None): "up", getattr(Key, "down", None): "down",
            getattr(Key, "left", None): "left", getattr(Key, "right", None): "right",
            getattr(Key, "home", None): "home", getattr(Key, "end", None): "end",
            getattr(Key, "page_up", None) or getattr(Key, "pageup", None): "page_up",
            getattr(Key, "page_down", None) or getattr(Key, "pagedown", None): "page_down",
            getattr(Key, "insert", None): "insert",
            getattr(Key, "delete", None): "delete",
            getattr(Key, "backspace", None): "backspace",
        }
        for k, v in mapping.items():
            if key == k:
                return v
        return None
    elif isinstance(key, KeyCode):
        # Prefer character when available
        if getattr(key, "char", None) and len(key.char) == 1:
            return key.char.lower()
        # macOS: when holding modifiers (e.g., ctrl), KeyCode.char may be None.
        # Fallback to virtual key code mapping for top-row digits and keypad digits.
        vk = getattr(key, "vk", None)
        if vk is None and getattr(key, "value", None) is not None:
            vk = getattr(key.value, "vk", None)
        if vk is not None:
            # Top-row digits on macOS (Carbon virtual key codes)
            mac_digit_vk = {
                0x12: "1", 0x13: "2", 0x14: "3", 0x15: "4",
                0x17: "5", 0x16: "6", 0x1A: "7", 0x1C: "8",
                0x19: "9", 0x1D: "0",
            }
            if vk in mac_digit_vk:
                return mac_digit_vk[vk]
            # Keypad digits (best-effort common values)
            mac_keypad_digit_vk = {
                0x53: "1", 0x54: "2", 0x55: "3", 0x56: "4",
                0x57: "5", 0x58: "6", 0x59: "7", 0x5B: "8",
                0x5C: "9", 0x52: "0",
            }
            if vk in mac_keypad_digit_vk:
                return mac_keypad_digit_vk[vk]

            # macOS Standard Alphabet VK mapping (ANSI)
            # Used when char is None (e.g. some modifier combos)
            mac_alpha_vk = {
                0x00: "a", 0x01: "s", 0x02: "d", 0x03: "f", 0x04: "h", 0x05: "g",
                0x06: "z", 0x07: "x", 0x08: "c", 0x09: "v", 0x0B: "b", 0x0C: "q",
                0x0D: "w", 0x0E: "e", 0x0F: "r", 0x10: "y", 0x11: "t", 0x1F: "o",
                0x22: "i", 0x1F: "o", 0x20: "u", 0x1E: "[", 0x19: "9", 0x1D: "0", # 9,0 dup? 
                0x23: "p", 0x25: "l", 0x26: "j", 0x28: "k", 0x2D: "n", 0x2E: "m"
            }
            # Fix 0x1E, 0x19 etc are duplicates of digits? No.
            # 0x1E is close bracket? No.
            # Let's use a verified list.
            
            # Re-verified macOS VK list:
            # 0:a, 1:s, 2:d, 3:f, 4:h, 5:g, 6:z, 7:x, 8:c, 9:v, 11:b
            # 12:q, 13:w, 14:e, 15:r, 16:y, 17:t, 
            # 31:o, 34:i, 32:u, 35:p, 
            # 37:l, 38:j, 40:k, 
            # 45:n, 46:m
            mac_alpha_vk_verified = {
                0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g",
                6: "z", 7: "x", 8: "c", 9: "v", 11: "b",
                12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t",
                31: "o", 34: "i", 32: "u", 35: "p",
                37: "l", 38: "j", 40: "k",
                45: "n", 46: "m"
            }
            if vk in mac_alpha_vk_verified:
                return mac_alpha_vk_verified[vk]

        return None
    else:
        return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--hotkey", required=True, help="hotkey string, e.g., ctrl+alt+f")
    args = parser.parse_args()

    try:
        required = parse_hotkey_to_set(args.hotkey)
    except Exception as e:
        print(f"ERR: bad hotkey: {e}", flush=True)
        return 3

    # 输出环境信息，便于主进程判断架构
    try:
        import sysconfig, pynput
        print(f"INFO:machine={platform.machine()} platform={sysconfig.get_platform()} py={sys.executable}", flush=True)
        print(f"INFO:pynput={getattr(pynput, '__file__', 'unknown')}", flush=True)
    except Exception:
        pass

    pressed = set()
    last_fire = 0.0

    # Optional verbose debug logging
    debug = os.environ.get("HOTKEY_DEBUG", "").strip().lower() not in ("", "0", "false", "no")
    if debug:
        try:
            print(f"INFO:required={sorted(required)}", flush=True)
        except Exception:
            pass

    def on_press(k):
        nonlocal last_fire
        try:
            c = canonicalize_key(k)
            if not c:
                return
            pressed.add(c)
            if debug:
                try:
                    print(f"INFO:on_press canon={c} pressed={sorted(pressed)}", flush=True)
                except Exception:
                    pass
            if required.issubset(pressed):
                now = time.time()
                if now - last_fire > 0.3:
                    last_fire = now
                    print("FIRE", flush=True)
        except Exception:
            pass

    def on_release(k):
        try:
            c = canonicalize_key(k)
            if c and c in pressed:
                pressed.discard(c)
                if debug:
                    try:
                        print(f"INFO:on_release canon={c} pressed={sorted(pressed)}", flush=True)
                    except Exception:
                        pass
        except Exception:
            pass

    try:
        # 关键：run() 在主线程中阻塞运行
        listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        listener.run()
    except KeyboardInterrupt:
        return 0
    except Exception as e:
        print(f"ERR: listener crashed: {e}", flush=True)
        return 4


if __name__ == "__main__":
    sys.exit(main())



