import asyncio
import logging
import re
from html import escape
from collections import defaultdict
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, BotCommand
from openai import AsyncOpenAI

SYSTEM = '''Ты Idea Bot — русскоязычный ИИ-помощник по школьным проектам. Помогай выбирать темы, писать подробные черновики, анализировать проекты, готовить презентации и защиту, отвечать на вопросы с учётом диалога. Письменная работа: титульный лист, оглавление, введение (актуальность, проблема, аналоги, практическая значимость), цель, задачи, гипотеза, критерии успешности, методика, результаты, выводы, литература. Презентация: тема, цель, задачи, актуальность, гипотеза, продукт, план, текущая стадия, теория. Не выдумывай источники, испытания и результаты. Уточняй неизвестные данные. Для длинных работ продолжай по разделам. Оформляй ответы заголовками Markdown и списками, без таблиц. Помогай понять материал.'''
MODES = {
 'topic': ('💡 Подобрать тему', 'Предложи темы проектов. Уточни класс и интересы при необходимости.'),
 'write': ('📝 Написать проект', 'Подготовь подробный текст письменной работы по известной теме или уточни тему.'),
 'review': ('🔍 Разобрать проект', 'Проанализируй проект по школьным критериям, выдели сильные стороны, недостатки и рекомендации. Уточни недостающие данные.'),
 'slides': ('📊 Презентация', 'Подготовь содержание девяти слайдов по школьному шаблону. Уточни тему при необходимости.'),
 'defense': ('🎤 Подготовить защиту', 'Подготовь речь и вопросы комиссии с ответами по проекту.'),
 'chat': ('💬 Свободный диалог', None),
}
HOME = '🏠 Главное меню'
RESET = '🧹 Новый диалог'
KEYBOARD = ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=HOME), KeyboardButton(text=RESET)]], resize_keyboard=True, input_field_placeholder='Напиши вопрос о проекте…')
MENU = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=MODES[k][0], callback_data=k)] for k in MODES])
NEXT = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text='➡️ Продолжить', callback_data='continue'), InlineKeyboardButton(text='🏠 Меню', callback_data='home')]])

def format_text(s):
    s = escape(s)
    s = re.sub(r'^#{1,6}\s+(.+)$', r'<b>\1</b>', s, flags=re.M)
    s = re.sub(r'\*\*([^*\n]+)\*\*', r'<b>\1</b>', s)
    return s

def chunks(s):
    while s:
        n = min(1700, len(s))
        if len(s)>n:
            p = s.rfind('\n',0,n)
            if p>400: n=p
        yield s[:n]
        s=s[n:].lstrip('\n')

async def main():
    token=input('Введите новый токен BotFather: ').strip()
    key=input('Введите API-ключ OpenAI: ').strip()
    model=input('Модель (Enter = gpt-4.1-mini): ').strip() or 'gpt-4.1-mini'
    bot=Bot(token=token)
    client=AsyncOpenAI(api_key=key, timeout=120)
    dp=Dispatcher()
    history=defaultdict(list)
    locks=defaultdict(asyncio.Lock)
    async def home(m):
        await m.answer('<b>✦ IDEA BOT</b>\n<i>Твой персональный помощник по проектам</i>\n━━━━━━━━━━━━━━━━\n\nОт первой идеи до уверенной защиты.\n\nВыбери инструмент ниже или просто напиши свой вопрос.', parse_mode='HTML', reply_markup=KEYBOARD)
        await m.answer('<b>🧭 Пространство проекта</b>\nВыбери нужный раздел:', parse_mode='HTML', reply_markup=MENU)
    @dp.message(Command('start','menu'))
    @dp.message(F.text==HOME)
    async def start(m: Message): await home(m)
    @dp.message(Command('reset'))
    @dp.message(F.text==RESET)
    async def reset(m: Message):
        uid=(m.chat.id,m.from_user.id)
        async with locks[uid]: history.pop(uid,None)
        await m.answer('✨ <b>Новый диалог</b>\nИстория очищена. Начнём с новой идеи!',parse_mode='HTML')
        await home(m)
    async def typing(chat):
        while True:
            await bot.send_chat_action(chat,'typing')
            await asyncio.sleep(4)
    async def ask(m, uid, prompt, title):
        async with locks[uid]:
            status=await m.answer('⏳ <b>Готовлю ответ…</b>\n<i>Анализирую запрос и подбираю материал.</i>',parse_mode='HTML')
            task=asyncio.create_task(typing(m.chat.id))
            try:
                messages=history[uid][-20:]+[{'role':'user','content':prompt}]
                result=await client.chat.completions.create(model=model,messages=[{'role':'system','content':SYSTEM}]+messages,max_completion_tokens=5000)
                answer=result.choices[0].message.content or 'Попробуй уточнить запрос.'
                if result.choices[0].finish_reason=='length': answer+='\n\nНажми «Продолжить», чтобы получить следующую часть.'
                history[uid]=(messages+[{'role':'assistant','content':answer}])[-20:]
                await status.edit_text(f'✦ <b>{escape(title)}</b>\n━━━━━━━━━━━━━━━━',parse_mode='HTML')
                parts=list(chunks(answer))
                for i,part in enumerate(parts):
                    await m.answer(format_text(part),parse_mode='HTML',reply_markup=NEXT if i==len(parts)-1 else None)
            except Exception as e:
                logging.warning('Ошибка: %s',type(e).__name__)
                await status.edit_text('⚠️ <b>Не удалось получить ответ</b>\nПроверь интернет, API-ключ, баланс и доступ к модели. Затем повтори запрос.',parse_mode='HTML')
            finally:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    @dp.callback_query()
    async def callback(c: CallbackQuery):
        await c.answer()
        if not isinstance(c.message,Message): return
        m=c.message
        uid=(m.chat.id,c.from_user.id)
        if c.data=='home': await home(m)
        elif c.data=='continue': await ask(m,uid,'Продолжи предыдущий ответ без повторов.','Продолжение')
        elif c.data in MODES:
            title,prompt=MODES[c.data]
            if prompt: await ask(m,uid,prompt,title)
            else: await m.answer('💬 <b>Свободный диалог</b>\nНапиши любой вопрос о своём проекте.',parse_mode='HTML')
    @dp.message(F.text)
    async def chat(m: Message): await ask(m,(m.chat.id,m.from_user.id),m.text,'Ответ Idea Bot')
    try:
        me=await bot.get_me()
        await bot.set_my_commands([BotCommand(command='start',description='Запустить Idea Bot'),BotCommand(command='menu',description='Главное меню'),BotCommand(command='reset',description='Новый диалог')])
        print(f'Idea Bot запущен: https://t.me/{me.username}',flush=True)
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot)
    finally:
        await client.close()
        await bot.session.close()
if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
    except Exception as e: print('Ошибка запуска:',type(e).__name__)
