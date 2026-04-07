@echo off
:: 修復因為環境變數遺失導致抓不到 ssh, scp, chcp 的問題
set PATH=C:\Windows\System32;C:\Windows\System32\OpenSSH;C:\Windows;%PATH%
chcp 65001 >nul

:: === [設定區] 讓使用者輸入本地影片與輸出檔名 ===
set LOCAL_VIDEO=
set /p LOCAL_VIDEO="請輸入本地影片名稱 (需在當前目錄下，直接按 Enter 代表不上傳，並使用既有的 test.mp4): "
if "%LOCAL_VIDEO%"=="" (
    set LOCAL_VIDEO=test.mp4
    set UPLOAD_VIDEO=0
) else (
    set UPLOAD_VIDEO=1
)

:: ================================================

echo ========================================================
echo [INFO] 開始自動化部署與執行 DeepStream MCT 專案
echo ========================================================

echo.
echo [1/3] 準備目錄並上傳檔案...
ssh omniverse@10.28.203.47 "mkdir -p /tmp/bon"
if "%UPLOAD_VIDEO%"=="1" (
    scp cross_camera_reid.py pgie_config.yml tracker_config.yml sgie_reid_config.yml "%LOCAL_VIDEO%" omniverse@10.28.203.47:/tmp/bon/
) else (
    scp cross_camera_reid.py pgie_config.yml tracker_config.yml sgie_reid_config.yml omniverse@10.28.203.47:/tmp/bon/
)
if %ERRORLEVEL% neq 0 goto :error

echo.
echo [2/3] 在遠端 VM 執行一連串作業 (複製進容器 -^> 執行腳本程式)...
echo (提示: 執行結束後請等待它跑完)
if "%UPLOAD_VIDEO%"=="1" (
    ssh -t omniverse@10.28.203.47 "docker cp /tmp/bon/cross_camera_reid.py bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/pgie_config.yml bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/tracker_config.yml bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/sgie_reid_config.yml bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/%LOCAL_VIDEO% bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/%LOCAL_VIDEO% && docker exec -it bon-test bash -c 'cd /opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app && source venv/bin/activate && pip install /opt/nvidia/deepstream/deepstream/service-maker/python/pyservicemaker*.whl pyyaml kafka-python 2>/dev/null && python3 cross_camera_reid.py file://$(pwd)/%LOCAL_VIDEO%'"
) else (
    ssh -t omniverse@10.28.203.47 "docker cp /tmp/bon/cross_camera_reid.py bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/pgie_config.yml bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/tracker_config.yml bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker cp /tmp/bon/sgie_reid_config.yml bon-test:/opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app/ && docker exec -it bon-test bash -c 'cd /opt/nvidia/deepstream/deepstream-9.0/deepstream_mct_app && source venv/bin/activate && pip install /opt/nvidia/deepstream/deepstream/service-maker/python/pyservicemaker*.whl pyyaml kafka-python 2>/dev/null && python3 cross_camera_reid.py file://$(pwd)/%LOCAL_VIDEO%'"
)
if %ERRORLEVEL% neq 0 goto :error

echo.
echo ========================================================
echo [完成] 部署與執行流程順利完成！資料已推播至 Kafka。
echo ========================================================
goto :end

:error
echo.
echo [ERROR] 過程中發生錯誤，部署中斷！
pause
exit /b 1

:end
pause


