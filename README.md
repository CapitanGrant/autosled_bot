1. Клонируйте репозиторий:

```bash
git clone https://github.com/CapitanGrant/autosled_bot
cd /autosled_bot
```

2. Установите зависимости:
```bash
poetry install
```
3. Создайте env файл в корне проекте:
```bash
TELEGRAM_BOT_TOKEN = str
TELEGRAM_CHAT_ID = str
TINKOFF_TOKEN = str
```
4. Запустите приложение:
```bash
python main.py
```
