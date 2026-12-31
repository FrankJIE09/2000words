@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "PORT=8765"
set "URL=http://127.0.0.1:%PORT%/web/"

python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:%PORT%/web/start.html', timeout=2).status==200 else 1)" >nul 2>nul
if %errorlevel%==0 (
  echo 服务已在运行：%URL%
  start "" "%URL%start.html"
  exit /b 0
)

where python >nul 2>nul
if errorlevel 1 (
  echo 找不到 python，请先安装 Python 并加入 PATH。
  pause
  exit /b 1
)

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT%" ^| findstr "LISTENING"') do (
  echo 清理无响应的旧服务 PID %%a...
  taskkill /PID %%a /F >nul 2>nul
)

echo 正在后台启动服务...
python -c "import tkinter" >nul 2>nul
if errorlevel 1 (
  start "2000 Core Server" /MIN python scripts\serve.py --port %PORT%
) else (
  start "" pythonw scripts\study_window.pyw --port %PORT%
)

set /a n=0
:wait
ping 127.0.0.1 -n 2 >nul
netstat -ano | findstr ":%PORT%" | findstr "LISTENING" >nul
if %errorlevel%==0 goto ready
set /a n+=1
if %n% lss 8 goto wait

echo 启动失败：端口 %PORT% 没有起来。
pause
exit /b 1

:ready
echo 已启动：%URL%
echo 听读    %URL%
echo 单词表  %URL%words.html
echo 生词本  %URL%notebook.html
start "" "%URL%start.html"
