import telebot
import json
import os
import time
from telebot import types
import logging
from dotenv import load_dotenv

# Загружаем переменные из файла .env
load_dotenv()

# Настраиваем логгер
logging.basicConfig(
    filename='bot_logs.txt',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

bot = telebot.TeleBot(os.getenv('BOT_TOKEN'))

# --- НАСТРОЙКА АДМИНОВ ---

ADMIN_FILE = 'admins.json'

def load_admin_list():
    """Загружает список админов из файла и добавляет главного из .env"""
    try:
        root_id = int(os.getenv('ADMIN_ID'))
    except:
        root_id = 0 
    
    admins = [root_id]

    try:
        with open(ADMIN_FILE, 'r') as f:
            extra_admins = json.load(f)
            for uid in extra_admins:
                if uid not in admins:
                    admins.append(uid)
    except (FileNotFoundError, json.JSONDecodeError):
        with open(ADMIN_FILE, 'w') as f:
            json.dump(admins, f)
            
    return admins

ADMIN_ID = load_admin_list()

# Файлы данных
USERS_FILE = 'users.txt'
FILES_DB = 'files.json'
ACTIVITY_FILE = 'activity.json'

# --- НАСТРОЙКИ ЗАЩИТЫ ---
MAX_DOWNLOADS = 5 
TIME_WINDOW = 600 

# Временные переменные
temp_file_id = {} 

# --- СИСТЕМА ЗАЩИТЫ ---

def check_rate_limit(user_id):
    now = time.time()
    try:
        with open(ACTIVITY_FILE, 'r') as f:
            activity = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        activity = {}
    except Exception as e:
        logging.error(f"Ошибка чтения activity: {e}")
        activity = {}

    user_history = activity.get(str(user_id), [])
    recent_history = [t for t in user_history if now - t < TIME_WINDOW]
    
    if len(recent_history) >= MAX_DOWNLOADS:
        return False, len(recent_history)
    
    recent_history.append(now)
    activity[str(user_id)] = recent_history
    try:
        with open(ACTIVITY_FILE, 'w') as f:
            json.dump(activity, f)
    except Exception as e:
        logging.error(f"Ошибка записи activity: {e}")
        
    return True, len(recent_history)
    
# --- УПРАВЛЕНИЕ АДМИНАМИ ---

@bot.message_handler(commands=['addadmin'])
def add_new_admin(message):
    if message.chat.id not in ADMIN_ID: return
    
    try:
        args = message.text.split()[1:]
        if not args:
            bot.reply_to(message, "⚠️ Usage: /addadmin [ID or @username]\nПример: /addadmin 123456789 или /addadmin @username")
            return
        
        target = args[0]
        target_id = None

        if target.startswith('@'):
            try:
                chat = bot.get_chat(target)
                target_id = chat.id
            except Exception as e:
                bot.reply_to(message, f"❌ Не могу найти пользователя `{target}`.\n\nВозможно, бот не общался с ним. Попроси его написать /start боту или пришлите его ID числом.")
                return
        else:
            try:
                target_id = int(target)
            except ValueError:
                bot.reply_to(message, "❌ Неверный формат. Введите числовой ID или @username.")
                return

        if target_id in ADMIN_ID:
            bot.reply_to(message, "❌ Этот пользователь уже является администратором.")
            return

        ADMIN_ID.append(target_id)
        with open(ADMIN_FILE, 'w') as f:
            json.dump(ADMIN_ID, f)
            
        bot.reply_to(message, f"✅ Администратор добавлен!\nID: {target_id}")

    except IndexError:
        bot.reply_to(message, "⚠️ Укажите ID или @username после команды.")


@bot.message_handler(commands=['deladmin'])
def del_admin(message):
    if message.chat.id not in ADMIN_ID: return
    
    try:
        target_id = int(message.text.split()[1])
        
        if len(ADMIN_ID) <= 1:
            bot.reply_to(message, "❌ Нельзя удалить последнего администратора.")
            return
            
        if target_id in ADMIN_ID:
            ADMIN_ID.remove(target_id)
            with open(ADMIN_FILE, 'w') as f:
                json.dump(ADMIN_ID, f)
            bot.reply_to(message, f"✅ Администратор {target_id} удален.")
        else:
            bot.reply_to(message, "❌ Этого ID нет в списке администраторов.")
            
    except (IndexError, ValueError):
        bot.reply_to(message, "⚠️ Usage: /deladmin [ID]")


@bot.message_handler(commands=['admins'])
def list_admins(message):
    if message.chat.id not in ADMIN_ID: return
    
    msg = "👑 **Список администраторов:**\n\n"
    for uid in ADMIN_ID:
        msg += f"• `{uid}`\n"
    
    bot.reply_to(message, msg, parse_mode='Markdown')  

# --- РАБОТА С ФАЙЛАМИ ---

def load_library():
    """Загружает библиотеку с защитой от поломанного JSON"""
    if not os.path.exists(FILES_DB):
        return {}
    try:
        with open(FILES_DB, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError:
        # Если файл поврежден, логируем ошибку и возвращаем пустой словарь, чтобы бот не упал
        logging.error("Ошибка чтения files.json: файл поврежден (JSONDecodeError)")
        return {}

def save_library(data):
    with open(FILES_DB, 'w') as f:
        json.dump(data, f)

def add_user(user_id):
    with open(USERS_FILE, 'a+') as file:
        file.seek(0)
        if str(user_id) not in file.read():
            file.write(f"{user_id}\n")

# --- АДМИНКА ---

@bot.message_handler(commands=['addfile'])
def add_file_start(message):
    if message.chat.id not in ADMIN_ID: return
    msg = bot.reply_to(message, "👌 Пришли мне файл.")
    bot.register_next_step_handler(msg, process_file_step)

def process_file_step(message):
    if message.chat.id not in ADMIN_ID: return
    if not message.document:
        bot.reply_to(message, "Это не файл. Попробуй /addfile заново.")
        return
    
    temp_file_id[message.chat.id] = message.document.file_id
    msg = bot.reply_to(message, "Файл получен! Придумай кодовое имя (например, book1).")
    bot.register_next_step_handler(msg, process_name_step)

def process_name_step(message):
    if message.chat.id not in ADMIN_ID: return
    
    # 1. Проверка на живость сессии
    if message.chat.id not in temp_file_id:
        bot.send_message(message.chat.id, "⚠️ Сессия прервана (бот был перезапущен или слишком долгое ожидание).\n\nНачни заново: /addfile")
        return
    
    # 2. Проверка, что это текст
    if not message.text:
        bot.reply_to(message, "⚠️ Пришли текстовое сообщение с именем файла, а не стикер.")
        bot.register_next_step_handler(message, process_name_step) # Повторный ввод
        return

    file_key = message.text.strip()
    
    # 3. Проверка длины (максимум 20 символов)
    if len(file_key) > 20:
        bot.reply_to(message, "⚠️ <b>Слишком длинное имя!</b>\n\nЛимит: 20 символов. Попробуй еще раз.", parse_mode='HTML')
        bot.register_next_step_handler(message, process_name_step) # Повторный ввод
        return
    
    # 4. Проверка пробелов
    if ' ' in file_key:
        bot.reply_to(message, "⚠️ <b>Ошибка!</b>\nВ имени не должно быть пробелов. Используй `_`.\n\nПопробуй еще раз.", parse_mode='HTML')
        bot.register_next_step_handler(message, process_name_step) # Повторный ввод
        return

    # 5. Проверка на кириллицу
    try:
        file_key.encode('ascii')
    except UnicodeEncodeError:
        bot.reply_to(message, "⚠️ <b>Ошибка!</b>\nИмя должно быть только на английском.\n\nПопробуй еще раз.", parse_mode='HTML')
        bot.register_next_step_handler(message, process_name_step) # Повторный ввод
        return

    # 6. Отмена
    if file_key.lower() == 'отмена':
        bot.reply_to(message, "❌ Операция отменена.")
        if message.chat.id in temp_file_id:
            del temp_file_id[message.chat.id]
        return

    # --- ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ, СОХРАНЯЕМ ---
    
    try:
        library = load_library()
        file_id = temp_file_id.pop(message.chat.id, None)
        
        if file_id is None:
             bot.reply_to(message, "⚠️ Слишком долгое ожидание. Файл утерян. Попробуй /addfile заново.")
             return

        library[file_key] = file_id
        save_library(library)
        
        bot_info = bot.get_me()
        bot_username = bot_info.username
        deep_link = f"https://t.me/{bot_username}?start={file_key}"
        
        bot.reply_to(message, f"✅ <b>Готово!</b>\n\nФайл сохранен как: <code>{file_key}</code>\n\n🔗 Ссылка: {deep_link}", parse_mode='HTML')
        
    except json.JSONDecodeError:
        bot.reply_to(message, "❌ <b>Критическая ошибка базы данных!</b>\n\nФайл `files.json` поврежден. Исправь его вручную (убери лишние запятые) и перезапусти бота.", parse_mode='HTML')
        # Возвращаем ID обратно на всякий случай
        # temp_file_id[message.chat.id] = file_id 
    except Exception as e:
        logging.error(f"Ошибка сохранения файла: {e}")
        bot.reply_to(message, "❌ Произошла неизвестная ошибка при сохранении.")
    
# --- ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ДЛЯ ГЕНЕРАЦИИ СПИСКА ---
def get_files_keyboard():
    library = load_library()
    # row_width=2 экономит место, 2 кнопки в ряд
    markup = types.InlineKeyboardMarkup(row_width=2)
    sorted_keys = sorted(library.keys())
    
    for key in sorted_keys:
        # Ограничиваем длину текста на кнопке, чтобы не сломать интерфейс
        display_name = key if len(key) <= 20 else key[:17] + "..."
        btn = types.InlineKeyboardButton(f"📄 {display_name}", callback_data=f"menu_{key}")
        markup.add(btn)
        
    return markup, len(library)

# --- СПИСОК ФАЙЛОВ ---

@bot.message_handler(func=lambda message: message.text == "📂 Список файлов")
def admin_list_files(message):
    if message.chat.id not in ADMIN_ID: return
    
    try:
        markup, count = get_files_keyboard()
        
        if count == 0:
            bot.send_message(message.chat.id, "База файлов пуста.")
            return
        
        msg = f"📂 **Список файлов ({count}):**\n\nНажмите на файл для действий."
        bot.send_message(message.chat.id, msg, reply_markup=markup, parse_mode='Markdown')
    except Exception as e:
        logging.error(f"Ошибка при открытии списка: {e}")
        bot.send_message(message.chat.id, "Не удалось открыть список файлов. Проверьте логи.")

# --- ОБРАБОТЧИК: МЕНЮ ДЕЙСТВИЙ ---

@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith('menu_'))
def callback_show_menu(call):
    if call.message.chat.id not in ADMIN_ID: return
    
    file_key = call.data[5:] 
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn_view = types.InlineKeyboardButton("👁 Просмотр", callback_data=f"view_{file_key}")
    btn_del = types.InlineKeyboardButton("🗑 Удалить", callback_data=f"del_{file_key}")
    btn_back = types.InlineKeyboardButton("🔙 Назад к списку", callback_data="back_list")
    
    markup.add(btn_view, btn_del)
    markup.add(btn_back)
    
    try:
        bot.edit_message_text(
            f"Выберите действие для файла:\n<b><code>{file_key}</code></b>", 
            call.message.chat.id, 
            call.message.message_id, 
            reply_markup=markup,
            parse_mode='HTML'
        )
        bot.answer_callback_query(call.id)
    except Exception as e:
        logging.error(f"Ошибка меню файла: {e}")

# --- ОБРАБОТЧИК: ВОЗВРАТ К СПИСКУ ---

@bot.callback_query_handler(func=lambda call: call.data == "back_list")
def callback_back_list(call):
    if call.message.chat.id not in ADMIN_ID: return
    
    markup, count = get_files_keyboard()
    
    try:
        msg = f"📂 **Список файлов ({count}):**\n\nНажмите на файл для действий."
        bot.edit_message_text(
            msg,
            call.message.chat.id, 
            call.message.message_id,
            reply_markup=markup,
            parse_mode='Markdown'
        )
        bot.answer_callback_query(call.id)
    except:
        pass

# --- ОБРАБОТЧИК ПРОСМОТРА ---

@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith('view_'))
def callback_view(call):
    if call.message.chat.id not in ADMIN_ID: return
    
    file_key = call.data[5:] 
    
    library = load_library()
    
    if file_key in library:
        file_id = library[file_key]
        try:
            bot.send_document(call.message.chat.id, file_id, caption=f"👁 Просмотр файла: {file_key}")
            bot.answer_callback_query(call.id, "Файл отправлен")
        except Exception as e:
            bot.answer_callback_query(call.id, "Ошибка при отправке файла", show_alert=True)
    else:
        bot.answer_callback_query(call.id, "Файл не найден", show_alert=True)

# --- ЭТАП 1: НАЖАЛИ КОРЗИНУ ---

@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith('del_'))
def callback_ask_delete(call):
    if call.message.chat.id not in ADMIN_ID: return
    
    file_key = call.data[4:] 
    
    confirm_markup = types.InlineKeyboardMarkup(row_width=2)
    btn_yes = types.InlineKeyboardButton("✅ Да, удалить", callback_data=f"confirm_{file_key}")
    btn_no = types.InlineKeyboardButton("❌ Отмена", callback_data=f"cancel_menu_{file_key}")
    confirm_markup.add(btn_yes, btn_no)
    
    try:
        bot.edit_message_text(
            f"⚠️ <b>Вы уверены, что хотите удалить файл</b> <code>{file_key}</code>?",
            call.message.chat.id, 
            call.message.message_id,
            reply_markup=confirm_markup,
            parse_mode='HTML'
        )
    except Exception as e:
        logging.error(f"Ошибка диалога удаления: {e}")

# --- ЭТАП 2: ПОДТВЕРДИЛИ УДАЛЕНИЕ ---

@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith('confirm_'))
def callback_do_delete(call):
    if call.message.chat.id not in ADMIN_ID: return
    
    file_key = call.data[8:] 
    
    library = load_library()
    
    if file_key in library:
        del library[file_key]
        save_library(library)
        
        bot.answer_callback_query(call.id, "✅ Файл удален!")
        
        markup, count = get_files_keyboard()
        try:
            bot.edit_message_text(
                f"✅ Файл удален.\n\n📂 **Список файлов ({count}):**\n\nНажмите на файл для действий.", 
                call.message.chat.id, 
                call.message.message_id,
                reply_markup=markup,
                parse_mode='Markdown'
            )
        except:
            pass
    else:
        bot.answer_callback_query(call.id, "Файл уже удален", show_alert=True)

# --- ЭТАП 3: ОТМЕНИЛИ УДАЛЕНИЕ ---

@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith('cancel_menu_'))
def callback_cancel_delete(call):
    if call.message.chat.id not in ADMIN_ID: return
    
    file_key = call.data[12:] 
    
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn_view = types.InlineKeyboardButton("👁 Просмотр", callback_data=f"view_{file_key}")
    btn_del = types.InlineKeyboardButton("🗑 Удалить", callback_data=f"del_{file_key}")
    btn_back = types.InlineKeyboardButton("🔙 Назад к списку", callback_data="back_list")
    
    markup.add(btn_view, btn_del)
    markup.add(btn_back)
    
    bot.answer_callback_query(call.id, "Удаление отменено")
    
    try:
        bot.edit_message_text(
            f"Удаление отменено.\n\nВыберите действие для файла:\n<b><code>{file_key}</code></b>", 
            call.message.chat.id, 
            call.message.message_id,
            reply_markup=markup,
            parse_mode='HTML'
        )
    except:
        pass

# --- ЛОГИКА ПОЛЬЗОВАТЕЛЯ ---

@bot.message_handler(commands=['start'])
def send_welcome(message):
    user_id = message.chat.id
    params = message.text.split()
    file_key = params[1] if len(params) > 1 else None
    
    if user_id in ADMIN_ID and not file_key:
        # row_width=2 делает 2 кнопки в ряд
        markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
        btn_add = types.KeyboardButton("➕ Добавить файл")
        btn_send = types.KeyboardButton("📢 Сделать рассылку")
        btn_stats = types.KeyboardButton("👥 Подписчиков")
        btn_list = types.KeyboardButton("📂 Список файлов")
        
        markup.add(btn_add, btn_send, btn_stats, btn_list)
        
        bot.send_message(user_id, 
                         "👋 Привет, Администратор!\n\nВыбери действие в меню ниже:", 
                         reply_markup=markup)
        return

    add_user(user_id)

    if file_key:
        library = load_library()
        
        if file_key in library:
            allowed, count = check_rate_limit(user_id)
            
            if not allowed:
                bot.send_message(user_id, 
                                 f"⚠️ <b>Обнаружена подозрительная активность.</b>\n\n"
                                 f"Вы пытались скачать слишком много файлов за короткое время. "
                                 f"Пожалуйста, подождите {TIME_WINDOW // 60} минут.", 
                                 parse_mode='HTML')
                return

            file_to_send = library[file_key]
            try:
                bot.send_document(user_id, file_to_send, caption=f"Вот ваш файл ({file_key}).")
            except Exception as e:
                logging.error(f"Ошибка отправки файла {file_key} юзеру {user_id}: {e}")
                bot.send_message(user_id, "Ошибка при отправке файла.")
            return
        else:
            bot.send_message(user_id, "Ссылка некорректна или файл удален.")
            return

    bot.send_message(user_id, "Привет! Я бот для раздачи файлов.\nЧтобы получить файл, перейдите по специальной ссылке.")

# --- КОМАНДА РАССЫЛКИ ---

@bot.message_handler(commands=['sendall'])
def send_broadcast(message):
    if message.chat.id not in ADMIN_ID: return
    text = message.text[8:]
    if not text: return
    
    try:
        with open(USERS_FILE, 'r') as file:
            users = file.read().splitlines()
        
        bot.send_message(message.chat.id, f"Рассылка {len(users)}...")
        count = 0
        for uid in users:
            try:
                bot.send_message(uid, text)
                count += 1
            except: pass
        bot.send_message(message.chat.id, f"Готово: {count}")
    except: pass

# --- ОБРАБОТЧИКИ КНОПОК ГЛАВНОГО МЕНЮ ---

@bot.message_handler(func=lambda message: message.text == "➕ Добавить файл")
def admin_add_file(message):
    if message.chat.id not in ADMIN_ID: return
    add_file_start(message)

@bot.message_handler(func=lambda message: message.text == "📢 Сделать рассылку")
def admin_broadcast(message):
    if message.chat.id not in ADMIN_ID: return
    bot.send_message(message.chat.id, "Напиши текст рассылки следующим сообщением.")
    bot.register_next_step_handler(message, process_broadcast_text)

def process_broadcast_text(message):
    if message.chat.id not in ADMIN_ID: return
    text = message.text
    
    if not text:
        bot.send_message(message.chat.id, "Текст не может быть пустым.")
        return

    try:
        with open(USERS_FILE, 'r') as file:
            users = file.read().splitlines()
        
        bot.send_message(message.chat.id, f"Рассылаю сообщение {len(users)} людям...")
        count = 0
        for uid in users:
            try:
                bot.send_message(uid, text)
                count += 1
            except:
                pass
        bot.send_message(message.chat.id, f"✅ Готово! Отправлено: {count}")
    except FileNotFoundError:
        bot.send_message(message.chat.id, "Список подписчиков пока пуст.")

@bot.message_handler(func=lambda message: message.text == "👥 Подписчиков")
def admin_stats(message):
    if message.chat.id not in ADMIN_ID: return
    try:
        with open(USERS_FILE, 'r') as file:
            users = file.read().splitlines()
        bot.send_message(message.chat.id, f"👥 Всего подписчиков: {len(users)}")
    except FileNotFoundError:
        bot.send_message(message.chat.id, "Подписчиков пока нет.")

print("Бот с защитой запущен...")
bot.infinity_polling()