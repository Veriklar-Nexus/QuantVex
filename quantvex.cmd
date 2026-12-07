@echo off
setlocal
call "%~dp0application\control_center\quantvex.cmd" %*
exit /b %ERRORLEVEL%
