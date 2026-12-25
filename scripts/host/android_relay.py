"""USB-only Android to bootloader handoff for an enrolled OPD2513."""
import hashlib
import os
import re
import subprocess
import time


def temperatures(report):
    # The Android event cache may still show temperatures from early boot.
    section = report.partition("Current temperatures from HAL:")[2]
    if not section or not re.search(r"^Thermal Status: 0\s*$", report, re.M):
        raise RuntimeError("缺少实时温度或系统正在温控。")
    records = re.findall(
        r"Temperature\{mValue=([\d.]+), mType=\d+, mName=(CPU\d+|GPU\d+|battery), mStatus=(\d+)\}",
        section)
    values = {key: float(value) for value, key, status in records if status == "0"}
    needed = {f"CPU{i}" for i in range(8)} | {f"GPU{i}" for i in range(11)} | {"battery"}
    if not needed.issubset(values) or any(values[k] <= 0 for k in needed):
        raise RuntimeError("温度传感器缺失或有限频事件。")
    return (max(values[f"CPU{i}"] for i in range(8)),
            max(values[f"GPU{i}"] for i in range(11)), values["battery"])


def request_bootloader(adb, serial_digest, timeout=180, check=False):
    if not re.fullmatch("[0-9a-f]{64}", serial_digest):
        raise RuntimeError("未登记安卓设备。")
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in {"ANDROID_SERIAL", "ANDROID_ADB_SERVER_PORT", "ADB_SERVER_SOCKET",
                                "ANDROID_ADB_SERVER_ADDRESS"}}

    def call(*args):
        result = subprocess.run([str(adb), *args], stdin=subprocess.DEVNULL, env=env,
                                capture_output=True, timeout=12)
        if result.returncode:
            raise RuntimeError("ADB 命令失败，请检查 USB 和电脑授权。")
        return result.stdout.decode("utf-8", "replace").strip()

    deadline = time.monotonic() + timeout
    while True:
        if time.monotonic() >= deadline:
            raise RuntimeError("等待安卓 USB 授权或启动超时，未请求重启。")
        devices = [line.split() for line in call("devices", "-l").splitlines()
                   if line.strip() and not line.startswith("List of devices attached")]
        if not devices:
            time.sleep(1)
            continue
        if len(devices) != 1 or len(devices[0]) < 2:
            raise RuntimeError("需要且仅能连接已登记的平板。")
        serial, state, *props = devices[0]
        if hashlib.sha256(serial.encode()).hexdigest() != serial_digest:
            raise RuntimeError("安卓设备身份不符。")
        if state in ("offline", "unauthorized"):
            time.sleep(1)
            continue
        transport = [p.split(":")[1] for p in props if re.fullmatch(r"transport_id:\d+", p)]
        if state != "device" or len(transport) != 1 or call("-d", "get-serialno") != serial:
            raise RuntimeError("无法确认有线 USB 连接。")
        target = ("-t", transport[0])
        if call(*target, "shell", "getprop", "sys.boot_completed") != "1":
            time.sleep(2)
            continue
        for key, expected in (("ro.product.model", "OPD2513"), ("ro.product.device", "OP6547L1"),
                              ("ro.board.platform", "canoe"), ("ro.boot.slot_suffix", "_b")):
            if call(*target, "shell", "getprop", key) != expected:
                raise RuntimeError(f"设备型号或启动槽不符 ({key})。")
        cpu, gpu, battery = temperatures(call(*target, "shell", "dumpsys", "thermalservice"))
        print(f"ColorOS   CPU {cpu:.1f} °C   GPU {gpu:.1f} °C   电池 {battery:.1f} °C", flush=True)
        if battery >= 39 or max(cpu, gpu) >= 80:
            raise RuntimeError("已达停测温度，不执行重启。")
        if max(cpu, gpu) >= 70:
            if check:
                raise RuntimeError("高于测试起始温度。")
            time.sleep(3)
            continue
        if not check:
            if call(*target, "get-serialno") != serial or time.monotonic() >= deadline:
                raise RuntimeError("安卓设备已变化或超时。")
            call(*target, "reboot", "bootloader")
        return
