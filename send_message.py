import time
import requests
from tinkoff.invest import Client
from tinkoff.invest.schemas import InstrumentIdType



class TelegramNotifier:
    def __init__(self, bot_token, chat_id):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{bot_token}"

    def send_message(self, message):
        """Отправка сообщения в Telegram"""
        try:
            url = f"{self.base_url}/sendMessage"
            data = {
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": "HTML"
            }
            response = requests.post(url, data=data, timeout=10)
            return response.status_code == 200
        except Exception as e:
            print(f"❌ Ошибка отправки в Telegram: {e}")
            return False

    def send_alert(self, title, message, emoji="🔔"):
        """Отправка форматированного уведомления"""
        full_message = f"{emoji} <b>{title}</b>\n{message}"
        return self.send_message(full_message)


class AutofollowTracker:
    def __init__(self, token, telegram_notifier):
        self.token = token
        self.telegram = telegram_notifier
        self.is_stream_active = False
        self.last_positions = {}
        self.processed_transactions = set()  # Чтобы избежать дублей

    def get_account_ids(self):
        """Получить ID всех счетов"""
        with Client(self.token) as client:
            accounts = client.users.get_accounts()
            return [acc.id for acc in accounts.accounts]

    def get_instrument_info(self, figi):
        """Получить информацию об инструменте"""
        try:
            with Client(self.token) as client:
                instrument = client.instruments.get_instrument_by(
                    id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_FIGI,
                    id=figi
                ).instrument
                return instrument
        except Exception as e:
            print(f"Ошибка получения информации об инструменте: {e}")
            return None

    def get_current_price(self, figi):
        """Получить текущую цену"""
        try:
            with Client(self.token) as client:
                last_price = client.market_data.get_last_prices(figi=[figi])
                if last_price.last_prices:
                    price_obj = last_price.last_prices[0].price
                    # Возвращаем кортеж (units, nano, currency)
                    return price_obj.units, price_obj.nano, "rub"  # Tinkoff использует rub для российских акций
            return None, None, None
        except Exception as e:
            print(f"Ошибка получения цены: {e}")
            return None, None, None

    def handle_autofollow_changes(self, portfolio):
        """Обработка изменений в портфеле"""
        current_positions = {}

        for position in portfolio.positions:
            if position.instrument_type == "share":
                figi = position.figi
                quantity = position.quantity.units
                current_positions[figi] = quantity

                # Создаем уникальный идентификатор транзакции
                transaction_id = f"{figi}_{quantity}_{int(time.time())}"

                # Проверяем изменения
                if figi not in self.last_positions:
                    if transaction_id not in self.processed_transactions:
                        self.send_new_position_alert(figi, quantity)
                        self.processed_transactions.add(transaction_id)

                elif quantity > self.last_positions[figi]:
                    diff = quantity - self.last_positions[figi]
                    if transaction_id not in self.processed_transactions:
                        self.send_addition_alert(figi, diff, quantity)
                        self.processed_transactions.add(transaction_id)

                elif quantity < self.last_positions[figi]:
                    diff = self.last_positions[figi] - quantity
                    if transaction_id not in self.processed_transactions:
                        self.send_sale_alert(figi, diff, quantity)
                        self.processed_transactions.add(transaction_id)

        self.last_positions = current_positions

    def send_new_position_alert(self, figi, quantity):
        """Уведомление о новой позиции"""
        instrument = self.get_instrument_info(figi)
        if not instrument:
            return

        units, nano, currency = self.get_current_price(figi)

        message = f"""
    🆕 <b>НОВАЯ ПОКУПКА В БРОКЕРСКОМ СЧЕТЕ 1</b>

    📈 <b>{instrument.ticker}</b> - {instrument.name}
    💰 <b>Количество:</b> {quantity} шт

    """
        if units is not None:
            price = units + nano / 1e9
            total_cost = price * quantity
            message += f"💵 <b>Примерная стоимость:</b> {total_cost:,.2f} {currency.upper()}\n"

        message += f"🆔 FIGI: <code>{figi}</code>"

        self.telegram.send_alert("НОВАЯ ПОКУПКА", message, "🆕")

    def send_addition_alert(self, figi, diff, total_quantity):
        """Уведомление о докупке"""
        instrument = self.get_instrument_info(figi)
        if not instrument:
            return

        units, nano, currency = self.get_current_price(figi)

        message = f"""
    📈 <b>ДОКУПКА В БРОКЕРСКОМ СЧЕТЕ 1</b>

    📊 <b>{instrument.ticker}</b> - {instrument.name}
    ➕ <b>Докуплено:</b> +{diff} шт
    📦 <b>Теперь всего:</b> {total_quantity} шт

    """
        if units is not None:
            price = units + nano / 1e9
            addition_cost = price * diff
            message += f"💵 <b>Стоимость докупки:</b> {addition_cost:,.2f} {currency.upper()}\n"

        message += f"🆔 FIGI: <code>{figi}</code>"

        self.telegram.send_alert("ДОКУПКА", message, "📈")

    def send_sale_alert(self, figi, diff, remaining_quantity):
        """Уведомление о продаже"""
        instrument = self.get_instrument_info(figi)
        if not instrument:
            return

        units, nano, currency = self.get_current_price(figi)

        message = f"""
    📉 <b>ПРОДАЖА ИЗ АВТОСЛЕДА</b>

    📊 <b>{instrument.ticker}</b> - {instrument.name}
    ➖ <b>Продано:</b> -{diff} шт
    📦 <b>Осталось:</b> {remaining_quantity} шт

    """
        if units is not None:
            price = units + nano / 1e9
            sale_amount = price * diff
            message += f"💵 <b>Сумма продажи:</b> {sale_amount:,.2f} {currency.upper()}\n"

        message += f"🆔 FIGI: <code>{figi}</code>"

        self.telegram.send_alert("ПРОДАЖА", message, "📉")

    def start_stream_monitor(self):
        """Основной поток для мгновенных уведомлений"""
        print("🚀 Запуск потокового мониторинга автоследования...")
        self.telegram.send_alert("МОНИТОРИНГ ЗАПУЩЕН", "Автоследствие активно отслеживается", "🚀")

        while True:
            try:
                account_ids = self.get_account_ids()
                if not account_ids:
                    print("❌ Не найдены счета для мониторинга")
                    time.sleep(60)
                    continue

                print(f"📊 Мониторинг счетов: {len(account_ids)} шт")

                with Client(self.token) as client:
                    # Инициализируем начальное состояние
                    self.initialize_starting_positions(account_ids)

                    # Проверяем доступные streaming методы
                    if hasattr(client, 'operations_stream'):
                        print("✅ Используем operations_stream...")
                        stream = client.operations_stream.portfolio_stream(accounts=account_ids)
                    else:
                        print("❌ Streaming недоступен, используем polling")
                        self.is_stream_active = False
                        time.sleep(60)
                        continue

                    self.is_stream_active = True
                    self.telegram.send_alert("ПОТОК АКТИВЕН", "Получаем обновления в реальном времени", "🔔")

                    # Обрабатываем потоковые сообщения
                    for response in stream:
                        if hasattr(response, 'portfolio') and response.portfolio:
                            self.handle_autofollow_changes(response.portfolio)
                        elif hasattr(response, 'ping') and response.ping:
                            # Тихий пинг, не спамим в Telegram
                            pass

            except Exception as e:
                self.is_stream_active = False
                print(f"❌ Stream упал: {e}")
                self.telegram.send_alert("ОШИБКА", f"Поток прерван: {e}", "❌")
                time.sleep(10)

    def initialize_starting_positions(self, account_ids):
        """Инициализация начального состояния портфелей"""
        print("📋 Инициализация текущих позиций...")

        with Client(self.token) as client:
            for account_id in account_ids:
                try:
                    portfolio = client.operations.get_portfolio(account_id=account_id)
                    for position in portfolio.positions:
                        if position.instrument_type == "share":
                            self.last_positions[position.figi] = position.quantity.units
                except Exception as e:
                    print(f"Ошибка инициализации счета {account_id}: {e}")

        print(f"📊 Найдено позиций: {len(self.last_positions)}")

    def check_portfolio_via_rest(self):
        """Резервная проверка через REST API"""
        try:
            account_ids = self.get_account_ids()

            with Client(self.token) as client:
                for account_id in account_ids:
                    portfolio = client.operations.get_portfolio(account_id=account_id)

                    # Создаем mock-объект для совместимости
                    class MockPortfolio:
                        def __init__(self, positions):
                            self.positions = positions

                    mock_portfolio = MockPortfolio(portfolio.positions)
                    self.handle_autofollow_changes(mock_portfolio)

        except Exception as e:
            print(f"❌ Ошибка резервной проверки: {e}")

    def start_backup_polling(self):
        """Резервный опрос на случай падения stream"""
        print("🛡️ Запуск резервного мониторинга...")

        while True:
            if not self.is_stream_active:
                self.check_portfolio_via_rest()
                time.sleep(120)  # Проверка каждые 2 минуты
            else:
                time.sleep(30)


# Упрощенная версия через polling (если streaming не работает)
class SimpleTelegramMonitor:
    def __init__(self, token, telegram_notifier):
        self.token = token
        self.telegram = telegram_notifier
        self.last_positions = {}
        self.processed_transactions = set()

    def monitor_autofollow(self):
        """Мониторинг через периодический опрос"""
        self.telegram.send_alert("МОНИТОРИНГ ЗАПУЩЕН", "Автоследствие отслеживается (режим опроса)", "🔄")

        while True:
            try:
                with Client(self.token) as client:
                    accounts = client.users.get_accounts()

                    for account in accounts.accounts:
                        portfolio = client.operations.get_portfolio(account_id=account.id)
                        current_positions = {}

                        for position in portfolio.positions:
                            if position.instrument_type == "share":
                                figi = position.figi
                                quantity = position.quantity.units
                                current_positions[figi] = quantity

                                transaction_id = f"{figi}_{quantity}_{int(time.time() // 60)}"  # Минутная гранулярность

                                # Проверяем изменения
                                if figi not in self.last_positions:
                                    if transaction_id not in self.processed_transactions:
                                        self.send_new_position_alert(figi, quantity)
                                        self.processed_transactions.add(transaction_id)

                                elif quantity != self.last_positions[figi]:
                                    if transaction_id not in self.processed_transactions:
                                        diff = quantity - self.last_positions[figi]
                                        if diff > 0:
                                            self.send_addition_alert(figi, diff, quantity)
                                        else:
                                            self.send_sale_alert(figi, abs(diff), quantity)
                                        self.processed_transactions.add(transaction_id)

                        self.last_positions.update(current_positions)

                time.sleep(120)  # Проверка каждые 2 минуты

            except Exception as e:
                print(f"❌ Ошибка: {e}")
                self.telegram.send_alert("ОШИБКА", f"Ошибка мониторинга: {e}", "❌")
                time.sleep(60)

    def send_new_position_alert(self, figi, quantity):
        instrument = self.get_instrument_info(figi)
        if not instrument:
            return

        message = f"""
🆕 <b>НОВАЯ ПОКУПКА В БРОКЕРСКОМ СЧЕТЕ 1</b>

📈 <b>{instrument.ticker}</b> - {instrument.name}
💰 <b>Количество:</b> {quantity} шт
🆔 FIGI: <code>{figi}</code>
"""
        self.telegram.send_alert("НОВАЯ ПОКУПКА", message, "🆕")

    def send_addition_alert(self, figi, diff, total_quantity):
        instrument = self.get_instrument_info(figi)
        if not instrument:
            return

        message = f"""
📈 <b>ДОКУПКА В БРОКЕРСКОМ СЧЕТЕ 1</b>

📊 <b>{instrument.ticker}</b> - {instrument.name}
➕ <b>Докуплено:</b> +{diff} шт
📦 <b>Теперь всего:</b> {total_quantity} шт
🆔 FIGI: <code>{figi}</code>
"""
        self.telegram.send_alert("ДОКУПКА", message, "📈")

    def send_sale_alert(self, figi, diff, remaining_quantity):
        instrument = self.get_instrument_info(figi)
        if not instrument:
            return

        message = f"""
📉 <b>ПРОДАЖА ИЗ АВТОСЛЕДА</b>

📊 <b>{instrument.ticker}</b> - {instrument.name}
➖ <b>Продано:</b> -{diff} шт
📦 <b>Осталось:</b> {remaining_quantity} шт
🆔 FIGI: <code>{figi}</code>
"""
        self.telegram.send_alert("ПРОДАЖА", message, "📉")

    def get_instrument_info(self, figi):
        try:
            with Client(self.token) as client:
                instrument = client.instruments.get_instrument_by(
                    id_type=InstrumentIdType.INSTRUMENT_ID_TYPE_FIGI,
                    id=figi
                ).instrument
                return instrument
        except:
            return None


