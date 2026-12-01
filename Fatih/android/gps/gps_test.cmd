@echo off
setlocal
set "PKG=com.fmweather.grandneo.gpstime.v10"
echo [1] Connected devices
adb devices
echo.
echo [2] Starting GPS Time Bridge v10
adb shell am startservice --user 0 -n %PKG%/.GpsTimeService --es action start --es request_id v10_win_start --ei sequence 1
echo.
echo [3] Reading FMGPS_JSON
adb shell dumpsys activity service %PKG%/.GpsTimeService | findstr FMGPS_JSON
echo.
pause
