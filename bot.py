import json
import websocket
import uuid
import time
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import logging

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.types import Message
from aiogram.filters import Command
import aiohttp

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)






# Конфигурация
WS_URL = "wss://ws-api.oneme.ru/websocket"
TOKEN = "<ВСТАВЬТЕ ТОКЕН ИЗ MAX>"
CHAT_ID = "<ВСТАВЬТЕ ID ЧАТА ИЗ MAX>"
TG_BOT_TOKEN = "<ВСТАВЬТЕ ТОКЕН БОТА ИЗ TELEGRAM>"
TG_CHAT_ID = "<ВСТАВЬТЕ ID ЧАТА В TELEGRAM>"







# Глобальные переменные
bot = Bot(token=TG_BOT_TOKEN)
dp = Dispatcher()

class MessageFormatter:
    """Класс для форматирования сообщений с учетом всех стилей и вложений"""
    
    @staticmethod
    def format_text_with_elements(text: str, elements: List[Dict]) -> str:
        """Форматирует текст с учетом элементов форматирования"""
        if not elements:
            return text
        
        # Создаем список символов для упрощения вставки тегов
        chars = list(text)
        # Список для хранения тегов, которые нужно вставить в позиции
        tags = [[] for _ in range(len(chars) + 1)]
        
        for element in elements:
            element_type = element.get("type")
            start = element.get("from", 0)
            length = element.get("length", 0)
            end = start + length
            
            if not start:
                start=0
            
            if element_type == "LINK":
                url = element.get("attributes", {}).get("url", "#")
                tags[start].append(f'<a href="{url}">')
                tags[end].insert(0, '</a>')
            
            elif element_type == "UNDERLINE":
                tags[start].append('<u>')
                tags[end].insert(0, '</u>')
            
            elif element_type == "USER_MENTION":
                entity_name = element.get("entityName", "")
                tags[start].append(f'@{entity_name}')
                tags[end].insert(0, '')
            
            elif element_type == "STRONG":
                tags[start].append('<b>')
                tags[end].insert(0, '</b>')
            
            elif element_type == "ITALIC":
                tags[start].append('<i>')
                tags[end].insert(0, '</i>')
        
        # Собираем итоговый текст
        result = []
        for i in range(len(chars) + 1):
            if i < len(chars):
                # Добавляем теги для текущей позиции
                result.extend(tags[i])
                result.append(chars[i])
            else:
                # Добавляем оставшиеся закрывающие теги
                result.extend(tags[i])
        
        return ''.join(result)
    
    @staticmethod
    def process_attachments(attaches: List[Dict], message_id: str) -> str:
        """Обрабатывает вложения и возвращает HTML для них"""
        if not attaches:
            return ""
        
        attachments_text = []
        for attach in attaches:
            attach_type = attach.get("_type")
            
            if attach_type == "PHOTO":
                url = attach.get("baseUrl", {})
                if url:
                    attachments_text.append(f'\n🖼️ <a href="{url}">Фото</a>')
            
            elif attach_type == "FILE":
                m = MaxWebSocketClient()
                url = m.get_file(
                    attach.get('fileId'),
                    message_id
                )
                title = attach.get("name", "Документ")
                if url:
                    attachments_text.append(f'\n📄 <a href="{url}">{title}</a>')
            
            elif attach_type == "CONTROL":
                # Пропускаем служебные сообщения
                continue
        
        return '\n'.join(attachments_text)
    
    @staticmethod
    def format_message(message: Dict) -> str:
        """Форматирует полное сообщение"""
        # Базовый текст
        text = message.get("text", "")
        message_id = message.get('id')
        elements = message.get("elements", [])
        attaches = message.get("attaches", [])
        
        # Форматируем текст с элементами
        formatted_text = MessageFormatter.format_text_with_elements(text, elements)
        
        # Обрабатываем вложения
        attachments_html = MessageFormatter.process_attachments(attaches, message_id)
        
        # Собираем итоговое сообщение
        result = f"✉️ <b>Новое сообщение из Max</b>\n"
        
        if formatted_text:
            result += f"\n{formatted_text}\n"
        
        if attachments_html:
            result += f"\n{attachments_html}"
        
        return result

class MaxWebSocketClient:
    """Клиент для работы с WebSocket Max"""
    
    def __init__(self):
        self.device_id = str(uuid.uuid4())
        self.last_check_time = int(time.time() * 1000) - 300000  # 5 минут назад
        self.processed_messages = set()  # Для избежания дублирования
        
    def send(self, ws, obj: Dict):
        """Отправляет сообщение через WebSocket"""
        ws.send(json.dumps(obj))
        logger.debug(f"→ {obj['opcode']}")
    
    def receive(self, ws) -> Optional[Dict]:
        """Получает и парсит сообщение из WebSocket"""
        try:
            msg = ws.recv()
            if msg:
                return json.loads(msg)
        except json.JSONDecodeError:
            logger.warning(f"Не удалось декодировать JSON: {msg[:100]}...")
        except Exception as e:
            logger.error(f"Ошибка при получении сообщения: {e}")
        return None
    
    def get_messages(self) -> List[Dict]:
        """Получает новые сообщения из чата"""
        messages = []
        
        try:
            logger.info("Открываю WebSocket соединение...")
            ws = websocket.WebSocket()
            ws.settimeout(10)  # Таймаут 10 секунд
            
            ws.connect(
                WS_URL,
                origin="https://web.max.ru",
                header=[
                    "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                ],
            )
            
            # 1️⃣ HELLO
            self.send(ws, {
                "ver": 11,
                "cmd": 0,
                "seq": 0,
                "opcode": 6,
                "payload": {
                    "userAgent": {
                        "deviceType": "WEB",
                        "locale": "ru",
                        "deviceLocale": "ru",
                        "osVersion": "macOS",
                        "deviceName": "Chrome",
                        "headerUserAgent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                        "appVersion": "25.12.14",
                        "screen": "982x1512 2.0x",
                        "timezone": "Europe/Moscow"
                    },
                    "deviceId": self.device_id
                }
            })
            
            # Получаем ответ на HELLO
            response = self.receive(ws)
            if response:
                logger.debug(f"HELLO ответ: {response.get('opcode')}")
            
            # 2️⃣ AUTH
            self.send(ws, {
                "ver": 11,
                "cmd": 0,
                "seq": 1,
                "opcode": 19,
                "payload": {
                    "interactive": False,
                    "token": TOKEN
                }
            })
            
            # Получаем ответ на AUTH
            response = self.receive(ws)
            if response:
                logger.debug(f"AUTH ответ: {response.get('opcode')}")
            
            # 3️⃣ GET MESSAGES
            current_time = int(time.time() * 1000)
            from_time = current_time - 300000  # 5 минут назад
            
            logger.info(f"Запрашиваю сообщения с {from_time} ({datetime.fromtimestamp(from_time/1000)})")
            
            self.send(ws, {
                "ver": 11,
                "cmd": 0,
                "seq": 2,
                "opcode": 49,
                "payload": {
                    "chatId": CHAT_ID,
                    "from": from_time,
                    "forward": 100,
                    "backward": 0,
                    "getMessages": True
                }
            })
            
            # Получаем сообщения
            response = self.receive(ws)
            
            while not (response and response.get("opcode") == 49):
                print(response.get('opcode'))
                response = self.receive(ws)
            
            print(response)
            
            messages_data = response.get("payload", {}).get("messages", [])
            messages.extend(messages_data)
            logger.info(f"Получено {len(messages_data)} сообщений")
            
            ws.close()
            logger.info("WebSocket соединение закрыто")
            
        except websocket.WebSocketTimeoutException:
            logger.error("Таймаут WebSocket соединения")
        except Exception as e:
            logger.error(f"Ошибка WebSocket: {e}")
        
        return messages
    
    def get_file(self, fileId, messageId):
        logger.info("Открываю WebSocket соединение...")
        ws = websocket.WebSocket()
        ws.settimeout(10)  # Таймаут 10 секунд
        
        ws.connect(
            WS_URL,
            origin="https://web.max.ru",
            header=[
                "User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            ],
        )
        
        # 1️⃣ HELLO
        self.send(ws, {
            "ver": 11,
            "cmd": 0,
            "seq": 0,
            "opcode": 6,
            "payload": {
                "userAgent": {
                    "deviceType": "WEB",
                    "locale": "ru",
                    "deviceLocale": "ru",
                    "osVersion": "macOS",
                    "deviceName": "Chrome",
                    "headerUserAgent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                    "appVersion": "25.12.14",
                    "screen": "982x1512 2.0x",
                    "timezone": "Europe/Moscow"
                },
                "deviceId": self.device_id
            }
        })
        
        # Получаем ответ на HELLO
        response = self.receive(ws)
        if response:
            logger.debug(f"HELLO ответ: {response.get('opcode')}")
        
        # 2️⃣ AUTH
        self.send(ws, {
            "ver": 11,
            "cmd": 0,
            "seq": 1,
            "opcode": 19,
            "payload": {
                "interactive": False,
                "token": TOKEN
            }
        })
        
        # Получаем ответ на AUTH
        response = self.receive(ws)
        if response:
            logger.debug(f"AUTH ответ: {response.get('opcode')}")
        
        self.send(ws, {
            "ver":11,
            "cmd":0,
            "seq":21,
            "opcode":88,
            "payload":{
                "fileId":fileId,
                "chatId":CHAT_ID,
                "messageId":messageId
        }})

        response = self.receive(ws)
        while 'banners' in response.get('payload').keys():
            response = self.receive(ws)
        ws.close()
        print(response)
        logger.info("WebSocket соединение закрыто")
        logger.info('Ссылка на скачивание файла: ' + response.get('payload').get('url', 'no_url'))
        return response.get('payload').get('url')


    
    def filter_new_messages(self, messages: List[Dict]) -> List[Dict]:
        """Фильтрует сообщения, полученные за последние 5 минут"""
        new_messages = []
        current_time = int(time.time() * 1000)
        five_minutes_ago = current_time - 300000
        
        logger.info(f"Фильтрую сообщения от {five_minutes_ago} до {current_time}")
        
        for msg in messages:
            msg_id = msg.get("id")
            msg_time = msg.get("time", 0)
            
            # Проверяем, что сообщение новое и за последние 5 минут
            if (msg_id not in self.processed_messages and 
                five_minutes_ago <= msg_time <= current_time):
                
                # Пропускаем служебные сообщения
                msg_type = msg.get("type", "")
                text = msg.get("text", "").strip()
                attaches = msg.get("attaches", [])
                
                # Проверяем, есть ли полезное содержимое
                has_content = bool(text and text.strip())
                has_attachments = bool(attaches)
                
                if msg_type == "USER" and (has_content or has_attachments):
                    # Пропускаем пустые сообщения
                    if not has_content and not has_attachments:
                        continue
                    
                    new_messages.append(msg)
                    self.processed_messages.add(msg_id)
                    logger.debug(f"Новое сообщение: {msg_id} в {datetime.fromtimestamp(msg_time/1000)}")
        
        # Обновляем время последней проверки
        self.last_check_time = current_time
        
        # Сортируем по времени (от старых к новым)
        new_messages.sort(key=lambda x: x.get("time", 0))
        
        logger.info(f"Найдено {len(new_messages)} новых сообщений")
        return new_messages

class TelegramBot:
    """Основной класс бота"""
    
    def __init__(self):
        self.max_client = MaxWebSocketClient()
        self.is_running = False
        self.task = None
    
    async def check_new_messages(self):
        """Проверяет новые сообщения и отправляет в Telegram"""
        try:
            # Получаем сообщения из Max
            all_messages = self.max_client.get_messages()
            
            # Фильтруем новые сообщения
            new_messages = self.max_client.filter_new_messages(all_messages)
            
            if new_messages:
                logger.info(f"Начинаю отправку {len(new_messages)} сообщений в Telegram...")
                
                # Отправляем каждое сообщение в Telegram
                for msg in new_messages:
                    try:
                        # Форматируем сообщение
                        formatted_message = MessageFormatter.format_message(msg)
                        
                        # Разбиваем длинные сообщения (Telegram имеет лимит 4096 символов)
                        if len(formatted_message) > 4000:
                            parts = []
                            current_part = ""
                            lines = formatted_message.split('\n')
                            
                            for line in lines:
                                if len(current_part) + len(line) + 1 < 4000:
                                    current_part += line + '\n'
                                else:
                                    parts.append(current_part)
                                    current_part = line + '\n'
                            
                            if current_part:
                                parts.append(current_part)
                        else:
                            parts = [formatted_message]
                        
                        # Отправляем все части
                        for i, part in enumerate(parts):
                            if i > 0:
                                part = f"(часть {i+1})\n{part}"
                            
                            await bot.send_message(
                                chat_id=TG_CHAT_ID,
                                text=part,
                                parse_mode=ParseMode.HTML,
                                disable_web_page_preview=False
                            )
                            
                            # Небольшая задержка между сообщениями
                            await asyncio.sleep(0.5)
                        
                        logger.info(f"Сообщение {msg.get('id')} отправлено в Telegram")
                        
                    except Exception as e:
                        logger.error(f"Ошибка при отправке сообщения {msg.get('id')}: {e}")
                
                logger.info("Все сообщения отправлены")
            else:
                logger.debug("Новых сообщений не найдено")
                
        except Exception as e:
            logger.error(f"Ошибка при проверке сообщений: {e}", exc_info=True)
    
    async def start_periodic_check(self):
        """Запускает периодическую проверку сообщений"""
        self.is_running = True
        
        while self.is_running:
            try:
                await self.check_new_messages()
            except Exception as e:
                logger.error(f"Ошибка в периодической проверке: {e}")
            
            # Ждем 5 минут до следующей проверки
            logger.info("Ожидаю 5 минут до следующей проверки...")
            for i in range(60):  # 300 секунд = 5 минут
                if not self.is_running:
                    break
                await asyncio.sleep(1)
    
    async def stop(self):
        """Останавливает бота"""
        self.is_running = False
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        logger.info("Бот остановлен")

# Создаем экземпляр бота
telegram_bot = TelegramBot()

@dp.message(Command("start"))
async def start_command(message: Message):
    """Обработчик команды /start"""
    await message.reply(
        "🤖 Бот запущен!\n"
        "Я буду проверять новые сообщения из Max каждые 5 минут "
        "и отправлять их в этот чат.\n\n"
        "Доступные команды:\n"
        "/check - проверить сообщения сейчас\n"
        "/stop - остановить бота\n"
        "/status - статус бота"
    )
    
    # Запускаем периодическую проверку, если она еще не запущена
    if not telegram_bot.is_running:
        telegram_bot.task = asyncio.create_task(telegram_bot.start_periodic_check())
        await message.reply("✅ Периодическая проверка запущена!")

@dp.message(Command("check"))
async def check_now_command(message: Message):
    """Проверить сообщения сейчас"""
    await message.reply("🔍 Проверяю новые сообщения...")
    try:
        await telegram_bot.check_new_messages()
        await message.reply("✅ Проверка завершена!")
    except Exception as e:
        await message.reply(f"❌ Ошибка при проверке: {e}")

@dp.message(Command("stop"))
async def stop_command(message: Message):
    """Остановить бота"""
    await telegram_bot.stop()
    await message.reply("🛑 Бот остановлен")

@dp.message(Command("status"))
async def status_command(message: Message):
    """Показать статус бота"""
    status = "✅ Работает" if telegram_bot.is_running else "🛑 Остановлен"
    await message.reply(f"Статус бота: {status}")

async def on_startup():
    """Действия при запуске бота"""
    logger.info("Бот запущен")
    # Запускаем периодическую проверку
    if not telegram_bot.is_running:
        telegram_bot.task = asyncio.create_task(telegram_bot.start_periodic_check())

async def on_shutdown():
    """Действия при остановке бота"""
    await telegram_bot.stop()
    await bot.session.close()
    logger.info("Бот остановлен")

async def main():
    """Основная функция"""
    # Регистрируем обработчики команд
    dp.message.register(start_command, Command("start"))
    dp.message.register(check_now_command, Command("check"))
    dp.message.register(stop_command, Command("stop"))
    dp.message.register(status_command, Command("status"))
    
    # Запускаем бота
    logger.info("Запускаю бота...")
    await on_startup()
    await dp.start_polling(bot)

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
    finally:
        # Гарантируем закрытие сессии при выходе
        try:
            asyncio.run(bot.session.close())
        except:
            pass
