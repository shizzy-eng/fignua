from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackContext, MessageHandler, filters, CallbackQueryHandler
import logging
from datetime import datetime

# Настройка логирования
logging.basicConfig(level=logging.INFO)

# Список юзернеймов админов (замените на реальные)
ADMIN_USERNAMES = ['Shizzy95', 'another_username']

# Временное хранилище заявок
applications = {}
application_id_counter = 1

# Статусы заявок
STATUS_PENDING = 'в ожидании'
STATUS_APPROVED = 'одобрено'
STATUS_REJECTED = 'отклонено'

def check_admin(username):
    """Проверка, является ли пользователь админом по юзернейму"""
    return username in ADMIN_USERNAMES

# /start команда
async def start(update: Update, context: CallbackContext):
    username = update.message.from_user.username
    if check_admin(username):
        await update.message.reply_text("Вы авторизовались как администратор.")
    else:
        await update.message.reply_text(
            "Привет! Это бот для подачи заявки 'Золотую Молодёжь'.\n"
            "Используйте /apply для подачи заявки.\n"
            "Админы могут просматривать заявки командой /view_applications."
        )

# Обработка команды /apply
async def apply(update: Update, context: CallbackContext):
    global application_id_counter
    user = update.message.from_user
    username = user.username or str(user.id)

    applications[application_id_counter] = {
        'user_id': user.id,
        'username': username,
        'status': STATUS_PENDING,
        'data': None,
        'comment': None,
        'timestamp': datetime.now(),
        'submitted_by': username,
        'approved_by': None,
        'rejected_by': None
    }
    await update.message.reply_text(
        "Пожалуйста, отправьте заявку в следующем формате:\n"
        "Скрин Т/С, Тайм и ПТС, ник в Телеграм – все в одном сообщении, разделяйте переносом строк."
    )
    context.user_data['current_application'] = application_id_counter
    application_id_counter += 1

# Обработка текста с заявкой
async def handle_message(update: Update, context: CallbackContext):
    if 'current_application' not in context.user_data:
        return
    app_id = context.user_data['current_application']
    data = update.message.text
    applications[app_id]['data'] = data
    await update.message.reply_text("Заявка получена! Администраторы её проверят и сообщат о результате.")
    del context.user_data['current_application']

# Просмотр заявок — только для админов
async def view_applications(update: Update, context: CallbackContext):
    username = update.message.from_user.username
    if not check_admin(username):
        await update.message.reply_text("У вас нет прав для просмотра заявок.")
        return
    if not applications:
        await update.message.reply_text("Нет заявок.")
        return

    for app_id, app_info in applications.items():
        timestamp_str = app_info['timestamp'].strftime('%Y-%m-%d %H:%M')
        status = app_info['status']
        submitted_by = app_info['submitted_by']
        approved_by = app_info.get('approved_by', 'не подтверждено')
        rejected_by = app_info.get('rejected_by', 'не подтверждено')

        text = (
            f"Заявка #{app_id}:\n"
            f"Пользователь: @{app_info['username']}\n"
            f"Время подачи: {timestamp_str}\n"
            f"Статус: {status}\n"
            f"Подано пользователем: {submitted_by}\n"
            f"Подтвердил: {approved_by if status==STATUS_APPROVED else '—'}\n"
            f"Отклонил: {rejected_by if status==STATUS_REJECTED else '—'}\n"
        )

        if app_info['status'] == STATUS_PENDING:
            keyboard = [
                [
                    InlineKeyboardButton("Одобрить", callback_data=f"approve_{app_id}"),
                    InlineKeyboardButton("Отклонить", callback_data=f"reject_{app_id}")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            await update.message.reply_text(text, reply_markup=reply_markup)
        else:
            await update.message.reply_text(text)

# Обработка нажатий кнопок
async def button_callback(update: Update, context: CallbackContext):
    query = update.callback_query
    await query.answer()
    username = query.from_user.username
    user_id = query.from_user.id
    data = query.data

    if not check_admin(username):
        await query.edit_message_text("У вас нет прав для выполнения этого действия.")
        return

    if data.startswith("approve_"):
        app_id = int(data.split("_")[1])
        applications[app_id]['status'] = STATUS_APPROVED
        applications[app_id]['approved_by'] = username
        user_target_id = applications[app_id]['user_id']
        await context.bot.send_message(
            chat_id=user_target_id,
            text="Ваша заявка была одобрена! 🔥"
        )
        await query.edit_message_text(f"Заявка #{app_id} одобрена.")
    elif data.startswith("reject_"):
        app_id = int(data.split("_")[1])
        # Запрос причины отказа
        await query.message.reply_text(f"Введите причину отказа для заявки #{app_id}:")
        # Запоминаем заявку для отказа
        context.user_data['rejecting_app_id'] = app_id
    elif data.startswith("reason_"):
        reason = data.split("_", 1)[1]
        app_id = int(context.user_data['rejecting_app_id'])
        applications[app_id]['comment'] = reason
        applications[app_id]['status'] = STATUS_REJECTED
        applications[app_id]['rejected_by'] = username
        user_target_id = applications[app_id]['user_id']
        await context.bot.send_message(
            chat_id=user_target_id,
            text=f"Ваша заявка была отклонена по причине: {reason}"
        )
        await query.edit_message_text(f"Отказ для заявки #{app_id} оформлен.")

# Обработка сообщения с причиной отказа
async def handle_reason(update: Update, context: CallbackContext):
    if 'rejecting_app_id' in context.user_data:
        reason = update.message.text
        app_id = int(context.user_data['rejecting_app_id'])
        applications[app_id]['comment'] = reason
        applications[app_id]['status'] = STATUS_REJECTED
        applications[app_id]['rejected_by'] = update.message.from_user.username or str(update.message.from_user.id)
        user_target_id = applications[app_id]['user_id']
        await context.bot.send_message(
            chat_id=user_target_id,
            text=f"Ваша заявка была отклонена по причине: {reason}"
        )
        await update.message.reply_text("Причина отказа сохранена.")
        del context.user_data['rejecting_app_id']

def main():
    # Замените на свой токен
    application = ApplicationBuilder().token('8246556294:AAEOdIXIjsJFoP9ptFR13uHA05utPAO0gKY')

    # Обработчики команд и сообщений
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('apply', apply))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_reason))

    # Запуск бота
    application.run_polling()

if __name__ == '__main__':
    main()