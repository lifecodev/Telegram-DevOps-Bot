import asyncio
import logging
import platform
import sys
import time

import docker
import os

import psutil
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command, CommandStart
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DOCKER_HOST = os.getenv("DOCKER_HOST")
docker_base_url = None
manual_actions = set() # Для пометки ручных действий, Ex: остановка контейнера в чате

if not BOT_TOKEN:
    raise ValueError("❌ BOT_TOKEN не найден в .env")
if DOCKER_HOST:
    docker_base_url = DOCKER_HOST
if not DOCKER_HOST:
    docker_base_url = "unix:///var/run/docker.sock"

# Инициализация
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
client = docker.DockerClient(base_url=docker_base_url)


@dp.message(CommandStart())
async def start(message: types.Message):
    await message.answer(
        "👋 Привет! Я DevOps-бот.\n\n"
        "Вот что я умею:\n"
        "🧩 /containers — список контейнеров\n"
        "🚀 /start_container <имя>\n"
        "🛑 /stop_container <имя>\n"
        "🔄 /restart_container <имя>\n"
        "📦 /images — список Docker-образов\n"
        "📊 /stats — системная нагрузка\n"
        "📜 /logs <имя> — последние логи контейнера\n"
        "🧠 /system — информация о системе\n"
    )


@dp.message(Command("containers"))
async def list_containers(message: types.Message):
    try:
        containers = client.containers.list(all=True)
        if not containers:
            await message.answer("🚫 Контейнеров не найдено.")
            return

        result = "\n".join(
            [f"🧩 {c.name} — {'✅ работает' if c.status == 'running' else '⏹ остановлен'}"
             for c in containers]
        )
        await message.answer(result)
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении контейнеров:\n{e}")


@dp.message(Command("start_container"))
async def start_container(message: types.Message):
    try:
        name = message.text.split(' ')[1]
        manual_actions.add(name)
        if not name:
            await message.answer("⚠ Укажи имя контейнера: /start_container <имя>")
            return

        container = client.containers.get(name)
        container.start()
        await message.answer(f"🚀 Контейнер {name} запущен.")
    except Exception as e:
        await message.answer(f"❌ Ошибка запуска контейнера:\n{e}")


@dp.message(Command("stop_container"))
async def stop_container(message: types.Message):
    try:
        name = message.text.split(' ')[1]
        manual_actions.add(name)
        if not name:
            await message.answer("⚠ Укажи имя контейнера: /stop_container <имя>")
            return

        container = client.containers.get(name)
        container.stop()
        await message.answer(f"🛑 Контейнер {name} остановлен.")
    except Exception as e:
        await message.answer(f"❌ Ошибка остановки контейнера:\n{e}")

@dp.message(Command("restart_container"))
async def restart_container(message: types.Message):
    try:
        name = message.text.split(' ')[1]
        manual_actions.add(name)
        if not name:
            await message.answer("⚠ Укажи имя контейнера: /restart_container <имя>")
            return
        container = client.containers.get(name)
        container.restart()
        await message.answer(f"🔄 Контейнер {name} перезапущен.")
    except Exception as e:
        await message.answer(f"❌ Ошибка перезапуска контейнера:\n{e}")

@dp.message(Command("images"))
async def list_images(message: types.Message):
    try:
        images = client.images.list()
        if not images:
            await message.answer("🚫 Образов не найдено.")
            return
        text = "\n".join([
            f"📦 {i.tags[0] if i.tags else '<none>'} — {round(i.attrs['Size'] / 1024 ** 2, 1)} MB"
            for i in images
        ])
        await message.answer(text)
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении образов:\n{e}")

@dp.message(Command("logs"))
async def get_logs(message: types.Message):
    try:
        name = message.text.split(' ')[1]
        if not name:
            await message.answer("⚠ Укажи имя контейнера: /logs <имя>")
            return
        container = client.containers.get(name)
        logs = container.logs(tail=15).decode("utf-8", errors="ignore")
        await message.answer(f"📜 Логи {name}:\n\n{logs[-4000:] or '(пусто)'}")
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении логов:\n{e}")

@dp.message(Command("stats"))
async def system_stats(message: types.Message):
    try:
        cpu = psutil.cpu_percent()
        ram = psutil.virtual_memory()
        disk = psutil.disk_usage('/')
        containers = client.containers.list(all=True)
        running = sum(1 for c in containers if c.status == "running")

        text = (
            f"📊 *Статус сервера:*\n"
            f"CPU: {cpu}%\n"
            f"RAM: {ram.used / 1024**3:.1f} / {ram.total / 1024**3:.1f} GB\n"
            f"Disk: {disk.percent}%\n"
            f"Containers: {running} / {len(containers)}"
        )
        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении статистики:\n{e}")

@dp.message(Command("system"))
async def system_info(message: types.Message):
    try:
        info = client.version()
        docker_ver = info.get("Version", "Неизвестно")
        os_name = platform.system()
        python_ver = platform.python_version()
        uptime = time.time() - psutil.boot_time()

        text = (
            f"🧠 *Системная информация:*\n"
            f"OS: {os_name}\n"
            f"Docker: {docker_ver}\n"
            f"Python: {python_ver}\n"
            f"Uptime: {uptime/3600:.1f} ч"
        )
        await message.answer(text, parse_mode="Markdown")
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении информации:\n{e}")

# ======= Мониторинг падений контейнеров =======

async def monitor_containers():
    container_states = {}
    while True:
        try:
            containers = client.containers.list(all=True)
            for c in containers:
                prev_state = container_states.get(c.name)
                if prev_state != c.status:
                    container_states[c.name] = c.status

                    # Игнорируем контейнеры, которые изменились вручную
                    if c.name in manual_actions:
                        manual_actions.remove(c.name)
                        continue

                    if c.status == "exited":
                        await bot.send_message(
                            chat_id=os.getenv("OWNER_ID", ""),  # укажи свой ID в .env
                            text=f"⚠️ Контейнер {c.name} остановился!"
                        )
        except Exception as e:
            logging.warning(f"Ошибка мониторинга: {e}")
        await asyncio.sleep(10)

async def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    print(f"✅ DevOps Bot запущен... Docker: {docker_base_url}")

    asyncio.create_task(monitor_containers())
    await dp.start_polling(bot)

if __name__ == "__main__":

    asyncio.run(main())