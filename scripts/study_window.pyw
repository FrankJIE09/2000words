import ctypes
import os
import sys
import threading
import tkinter as tk
import webbrowser

from serve import ROOT, main

# pythonw has no console streams for the HTTP request log.
with open(os.devnull, "w") as log:
    sys.stdout = sys.stderr = log
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Frank.EnglishStudy.Paw")
    user32 = ctypes.windll.user32
    user32.SetProcessDPIAware()
    window = tk.Tk()
    window.title("英语学习")
    window.iconbitmap(str(ROOT / "web" / "paw-hd.ico"))
    window.resizable(False, False)
    # Supply both native sizes so Windows needn't enlarge the title-bar icon.
    window.update_idletasks()
    hwnd = ctypes.c_void_p(int(window.wm_frame(), 16))
    user32.LoadImageW.restype = ctypes.c_void_p
    for kind, metric in ((0, 49), (1, 11)):  # SM_CXSMICON, SM_CXICON
        size = user32.GetSystemMetrics(metric)
        icon = user32.LoadImageW(None, str(ROOT / "web" / "paw-hd.ico"),
                                 1, size, size, 0x10)
        if icon:
            user32.SendMessageW(hwnd, 0x80, kind, ctypes.c_void_p(icon))
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8765
    tk.Label(window, text="关闭此窗口将停止学习服务", padx=26, pady=14).pack()
    tk.Button(window, text="打开学习页面", command=lambda: webbrowser.open(
        f"http://127.0.0.1:{port}/web/start.html")).pack(pady=(0, 14))
    server = threading.Thread(target=main, daemon=True)
    server.start()

    def monitor():
        if server.is_alive():
            window.after(500, monitor)
        else:
            window.destroy()

    window.iconify()
    monitor()
    window.mainloop()
