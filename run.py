"""Локальный запуск. Сетевой интерфейс ограничен адресом 127.0.0.1."""
import argparse
import os
from pathlib import Path
import webbrowser


def main():
    parser = argparse.ArgumentParser(description="Резерв")
    parser.add_argument("--demo", action="store_true", help="отдельная учебная база и быстрый вход")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=int(os.environ.get("RESERVE_PORT", "8765")))
    args = parser.parse_args()
    base = Path(__file__).resolve().parent
    os.chdir(base)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "reserve.settings")
    if args.demo:
        os.environ["RESERVE_DEMO"] = "1"

    import django
    from django.conf import settings
    from django.core.management import call_command
    from waitress import create_server

    django.setup()
    from reserve.wsgi import application

    call_command("migrate", interactive=False, verbosity=0)
    if settings.DEMO:
        call_command("seed_demo")
    try:
        server = create_server(application, host="127.0.0.1", port=args.port, threads=4,
                               max_request_body_size=65536, clear_untrusted_proxy_headers=True)
    except OSError as exc:
        raise SystemExit("Порт занят. Закройте предыдущее окно или выберите другой порт через --port.") from exc
    url = f"http://127.0.0.1:{server.effective_port}/"
    print(f"Резерв · {url}\nДля остановки нажмите Ctrl+C.", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    main()
