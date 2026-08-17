"""Server lokal penerbit lisensi yang dibuka melalui browser."""
import ctypes
import logging
import sys
import threading
import webbrowser
from waitress.server import create_server

from issuer_web import create_web_app, default_data_dir, load_runtime_config, run_license_check


CHECK_INTERVAL_SECONDS = 24 * 60 * 60
MUTEX_NAME = "Local\\AccountingSoftLicenseIssuer"


def _single_instance(url):
    if sys.platform != "win32":
        return None, True
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    if kernel32.GetLastError() == 183:
        webbrowser.open(url)
        return handle, False
    return handle, True


def main():
    runtime = load_runtime_config()
    host, port = runtime["host"], runtime["port"]
    url = f"http://{host}:{port}"
    mutex, first = _single_instance(url)
    if not first:
        return
    data_dir = default_data_dir()
    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(log_dir / "server.log", encoding="utf-8"), logging.StreamHandler(sys.stdout)],
        force=True,
    )
    logging.info("License Soft mulai pada %s (mode=%s, data=%s)", url, runtime["mode"], data_dir)
    app = create_web_app(data_dir)
    server = create_server(app, host=host, port=port, threads=4)

    stop_event = threading.Event()

    def scheduler():
        while not stop_event.is_set():
            try:
                run_license_check(data_dir)
                logging.info("Pemeriksaan lisensi harian selesai")
            except Exception:
                logging.exception("Pemeriksaan lisensi gagal")
            stop_event.wait(CHECK_INTERVAL_SECONDS)

    threading.Thread(target=scheduler, name="issuer-scheduler", daemon=True).start()

    webbrowser.open(url)

    try:
        # Jalankan Waitress di thread utama agar Ctrl+C dari CMD/PowerShell diterima
        # secara andal pada Windows. Scheduler tetap daemon di latar belakang.
        logging.info("Server siap. Tekan Ctrl+C pada terminal ini untuk menghentikan.")
        server.run()
    except KeyboardInterrupt:
        logging.info("Server dihentikan dari terminal (Ctrl+C).")
    finally:
        stop_event.set()
        server.close()
        if mutex and sys.platform == "win32":
            ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    main()
