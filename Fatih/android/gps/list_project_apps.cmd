@echo off
setlocal EnableExtensions
adb devices
echo.
echo ===== INSTALLED FM WEATHER PACKAGES =====
adb shell pm list packages | findstr /B /L /C:"package:com.fmweather."
echo.
echo ===== RUNNING FM WEATHER SERVICES =====
adb shell dumpsys activity services | findstr /i /c:"fmweather"
echo.
pause
