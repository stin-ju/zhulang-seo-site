#!/bin/bash
# start-all.sh - 单进程统一启动（unified.js），前台 exec 运行，生命周期绑定 FaaS 函数实例
# rebuild: 20261225-faas-foreground-bind
# 修复背景：2026-12-25 生产 reached_max_replica_limit 风暴——nohup 后台进程脱离函数生命周期，
# 原地重启时陈旧进程占住 5000，新实例"跳过启动"后 exit 0，平台反复重启直至 Max restarts。
# 原则：本脚本任何路径都不允许"成功退出"；最终动作必须是前台运行 Node。
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "=== 单进程启动检查 ==="
echo "时间: $(date)"

# ========== Python 依赖保护（保留原逻辑）==========
if [ -f "$SCRIPT_DIR/JC/requirements.txt" ]; then
    echo "=== 检查 Python 依赖 ==="
    PIP_TARGET=""
    if [ -d "/opt/bytefaas" ]; then
        PIP_TARGET="/opt/bytefaas/site-packages"
        mkdir -p "$PIP_TARGET" 2>/dev/null || true
        export PYTHONPATH="$PIP_TARGET:${PYTHONPATH:-}"
    fi
    if python3 -c "import psycopg2._psycopg" 2>/dev/null; then
        echo "  psycopg2._psycopg ✓ C扩展正常"
    else
        echo "  psycopg2._psycopg ✗ 缺失，开始修复..."
        set +e
        echo "  [1/4] 清理旧版 psycopg2..."
        if [ -n "$PIP_TARGET" ]; then
            rm -rf "$PIP_TARGET"/psycopg2 "$PIP_TARGET"/psycopgr_binary* 2>/dev/null
            rm -rf "$PIP_TARGET"/psycopg2-*.dist-info "$PIP_TARGET"/psycopg2_binary-*.dist-info 2>/dev/null
            pip3 uninstall psycopg2 psycopg2-binary -y 2>/dev/null || true
        else
            pip3 uninstall psycopg2 psycopg2-binary -y 2>/dev/null || true
        fi
        echo "  清理完成"
        echo "  [2/4] 安装 psycopg2-binary..."
        if [ -n "$PIP_TARGET" ]; then
            pip3 install --no-cache-dir --force-reinstall 'psycopg2-binary>=2.9.0' --target "$PIP_TARGET" 2>&1
        else
            pip3 install --no-cache-dir --force-reinstall 'psycopg2-binary>=2.9.0' 2>&1
        fi
        echo "  [3/4] 安装其他依赖..."
        if [ -n "$PIP_TARGET" ]; then
            pip3 install --no-cache-dir 'requests>=2.31.0' 'aiohttp>=3.9.0' --target "$PIP_TARGET" --quiet 2>&1 || true
        else
            pip3 install --no-cache-dir 'requests>=2.31.0' 'aiohttp>=3.9.0' --quiet 2>&1 || true
        fi
        echo "  [4/4] 验证安装..."
        python3 -c "import psycopg2; import psycopg2._psycopg; print('PSYCOPG2_OK', psycopgr.__version__)" 2>&1
        VERIFY_RC=$?
        set -e
        if [ $VERIFY_RC -eq 0 ]; then echo "  ✓ psycopgr 修复成功"; else echo "  ✗ psycopg2 修复失败"; fi
    fi
    if [ -n "$PIP_TARGET" ]; then
        export PYTHONPATH="$PIP_TARGET:${PYTHONPATH:-}"
        echo "  最终 PYTHONPATH=$PYTHONPATH"
    fi
fi

# ========== 单进程启动（端口5000，前台运行）==========
export DEPLOY_RUN_PORT=5000

# 情形A：本容器已有 unified 且 /health 健康（FaaS 对已初始化实例的重复 run command / 暖机调用）
# —— 不杀不重启、不退出：前台等待既有进程，脚本生命周期与其绑定，绝不 exit 0
EXISTING_PID="$(ps aux | grep -E 'node unified\.js' | grep -v grep | grep -v codegraph | awk '{print $2}' | head -1)"
if [ -n "$EXISTING_PID" ] && curl -s -m 3 http://127.0.0.1:5000/health >/dev/null 2>&1; then
    echo "  unified(PID=$EXISTING_PID) 已在本容器健康运行：前台等待其生命周期，不退出、不重复监听"
    while kill -0 "$EXISTING_PID" 2>/dev/null; do
        sleep 10
        if ! curl -s -m 3 http://127.0.0.1:5000/health >/dev/null 2>&1; then
            echo "  [SelfHeal] PID=$EXISTING_PID 存活但 /health 无响应，转入清理重启"
            break
        fi
    done
fi

# 情形B：无健康实例（全新容器 / 既有实例已退出或失活）——一次性清理后前台拉起
echo "=== 清理旧的多进程/旧端口残留 ==="
for pid in $(ps aux | grep -E "node (server\.js|unified\.js)|node.*server_traditional" | grep -v grep | grep -v codegraph | awk '{print $2}'); do
    echo "  结束旧进程 $pid"
    kill "$pid" 2>/dev/null || true
done
sleep 2
if ss -tuln 2>/dev/null | grep -qE "LISTEN.*:5000([[:space:]]|\$)"; then
    fuser -k 5000/tcp 2>/dev/null || true
    sleep 1
fi

echo "=== 前台启动 unified 单进程 (5000) ==="
# exec 前台运行：Node 替换本 shell 成为函数主进程，生命周期与 FaaS 函数实例绑定；
# 平台终止/重启函数实例时 Node 随之终止，杜绝 nohup 脱离监督
# 日志直出 stdout/stderr（由平台采集），不再只落盘
exec node unified.js
