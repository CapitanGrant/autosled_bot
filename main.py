# Запуск
import threading
from datetime import time

from autosled_bot.send_message import SimpleTelegramMonitor, AutofollowTracker, TelegramNotifier
from autosled_bot.settings import settings


def main():
    # Инициализируем Telegram нотификатор
    telegram = TelegramNotifier(settings.TELEGRAM_BOT_TOKEN, settings.TELEGRAM_CHAT_ID)

    # Проверяем подключение к Telegram
    if telegram.send_alert("ТЕСТ", "Бот запущен и готов к работе!", "✅"):
        print("✅ Telegram подключен успешно")
    else:
        print("❌ Ошибка подключения к Telegram")
        return

    # Пробуем запустить streaming версию
    try:
        tracker = AutofollowTracker(settings.TINKOFF_TOKEN, telegram)

        stream_thread = threading.Thread(target=tracker.start_stream_monitor)
        stream_thread.daemon = True
        stream_thread.start()

        backup_thread = threading.Thread(target=tracker.start_backup_polling)
        backup_thread.daemon = True
        backup_thread.start()

        print("🎯 Мониторинг с Telegram уведомлениями запущен!")

        # Бесконечный цикл главного потока
        while True:
            time.sleep(1)

    except Exception as e:
        print(f"❌ Ошибка streaming: {e}")
        print("🔄 Запускаем упрощенную версию...")

        # Запускаем упрощенную версию
        simple_monitor = SimpleTelegramMonitor(settings.TINKOFF_TOKEN, telegram)
        simple_monitor.monitor_autofollow()


if __name__ == "__main__":
    main()
