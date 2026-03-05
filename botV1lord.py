#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# =============================================================================
# 🎵 بوت لورد ميوزك – الإصدار النهائي (للاستضافة على PythonAnywhere) 🎵
# =============================================================================
# تم التطوير بواسطة: لورد - @XTTL6
# القناة: https://t.me/immmsc
# البصرة - العراق
# جميع الحقوق محفوظة © 2026
# =============================================================================

import os
import logging
import tempfile
import asyncio
import subprocess
import json
from pathlib import Path
from collections import OrderedDict

import yt_dlp
import requests

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatMember
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
    filters,
    CallbackContext,
    ChatMemberHandler
)
from telegram.constants import ParseMode
from telegram.error import TimedOut, NetworkError, RetryAfter, TelegramError

# ------------------- الإعدادات الأساسية -------------------
BOT_TOKEN = "8524993787:AAFz4FV7xpBJ_FYQKvFbtOqoAw9jkgKBwp4"
BOT_OWNER = "@XTTL6"
BOT_CHANNEL = "https://t.me/immmsc"
BOT_NAME = "بوت لورد ميوزك"
OWNER_ID = 8543759738

# ------------------- إعدادات PythonAnywhere (مهم جداً) -------------------
# للاستضافة على PythonAnywhere المجانية، يجب استخدام البروكسي
USING_PYTHONANYWHERE = True  # غيّر إلى False إذا كنت تشغل محلياً
PROXY = 'http://proxy.server:3128' if USING_PYTHONANYWHERE else None

# ------------------- حالات المحادثة -------------------
MAIN, AUDIO, PHOTO, NAME, YOUTUBE = range(5)

# ------------------- إعداد التسجيل -------------------
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ------------------- مسار ملف البيانات -------------------
DATA_FILE = Path(__file__).parent / "users_data.json"

# ------------------- تحميل / حفظ البيانات -------------------
def load_data():
    if DATA_FILE.exists():
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return set(data.get('notified', [])), set(data.get('blocked', []))
    return set(), set()

def save_data(notified, blocked):
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump({
            'notified': list(notified),
            'blocked': list(blocked)
        }, f, ensure_ascii=False, indent=2)

# ------------------- تحميل البيانات عند بدء التشغيل -------------------
notified_users, blocked_users = load_data()

# ------------------- تخزين مؤقت بسيط للملفات الشائعة -------------------
class LRUCache:
    def __init__(self, capacity=20):
        self.cache = OrderedDict()
        self.capacity = capacity

    def get(self, key):
        if key in self.cache:
            self.cache.move_to_end(key)
            return self.cache[key]
        return None

    def put(self, key, value):
        if key in self.cache:
            self.cache.move_to_end(key)
        self.cache[key] = value
        if len(self.cache) > self.capacity:
            self.cache.popitem(last=False)

cache = LRUCache(20)

# ------------------- إعدادات yt-dlp (معدلة للعمل مع PythonAnywhere) -------------------
YDL_OPTS = {
    'format': 'bestaudio/best',
    'outtmpl': '%(title)s.%(ext)s',
    'quiet': True,
    'no_warnings': True,
    'default_search': 'ytsearch5',  # نبحث عن 5 نتائج
    'ignoreerrors': True,
    'concurrent_fragments': 8,  # أقل من 16 لاستقرار أفضل
    'buffersize': 5 * 1024 * 1024,  # 5 ميجا
    'throttledratelimit': 999999999,
    'retries': 3,
    'fragment_retries': 3,
    'extractor_retries': 3,
    'socket_timeout': 30,
    'extractor_args': {'youtube': {'skip': ['dash', 'hls', 'js']}},
    'noplaylist': True,
    'proxy': PROXY,  # إضافة البروكسي (سيتم تجاهله إذا كان None)
}

# ------------------- دوال إعادة المحاولة -------------------
async def retry_async(func, *args, retries=3, delay=2, backoff=2, **kwargs):
    last_exception = None
    current_delay = delay
    for attempt in range(retries):
        try:
            return await func(*args, **kwargs)
        except (NetworkError, TimedOut, ConnectionError, OSError, TelegramError) as e:
            last_exception = e
            logger.warning(f"محاولة {attempt+1} فشلت: {e}. إعادة بعد {current_delay} ثواني...")
            await asyncio.sleep(current_delay)
            current_delay *= backoff
    raise last_exception

# ------------------- دوال الأزرار -------------------
def get_main_keyboard():
    buttons = [
        [InlineKeyboardButton("📁 تعديل ملف", callback_data="edit"),
         InlineKeyboardButton("🎵 تحميل من يوتيوب", callback_data="yt")],
        [InlineKeyboardButton("ℹ️ معلومات", callback_data="info"),
         InlineKeyboardButton("❓ مساعدة", callback_data="help")]
    ]
    return InlineKeyboardMarkup(buttons)

def get_back_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="back")]])

def get_cancel_keyboard():
    return InlineKeyboardMarkup([[InlineKeyboardButton("❌ إلغاء", callback_data="cancel")]])

def get_yt_after_keyboard():
    buttons = [
        [InlineKeyboardButton("✅ بحث جديد", callback_data="yt"),
         InlineKeyboardButton("🔙 القائمة الرئيسية", callback_data="back")]
    ]
    return InlineKeyboardMarkup(buttons)

# ------------------- دوال الإشعارات للمالك -------------------
async def notify_owner_start(context, user):
    global notified_users
    if user.id in notified_users:
        return
    notified_users.add(user.id)
    save_data(notified_users, blocked_users)
    name = f"{user.first_name}" + (f" {user.last_name}" if user.last_name else "")
    username = f"\n👤 @{user.username}" if user.username else ""
    msg = (f"🔔 *مستخدم جديد*\n👤 {name}\n🆔 {user.id}{username}\n📊 الإجمالي: {len(notified_users)}")
    try:
        await context.bot.send_message(OWNER_ID, msg, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.error(f"فشل إرسال إشعار البداية: {e}")

async def notify_owner_block(context, user):
    global blocked_users
    if user.id in blocked_users:
        return
    blocked_users.add(user.id)
    save_data(notified_users, blocked_users)
    name = f"{user.first_name}" + (f" {user.last_name}" if user.last_name else "")
    username = f"\n👤 @{user.username}" if user.username else ""
    msg = (f"🔔 *مستخدم حظر البوت*\n👤 {name}\n🆔 {user.id}{username}\n📊 المحظورين: {len(blocked_users)}")
    try:
        await context.bot.send_message(OWNER_ID, msg, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.error(f"فشل إرسال إشعار الحظر: {e}")

# ------------------- معالج الحظر -------------------
async def track_chat_member(update: Update, context: CallbackContext):
    if update.my_chat_member.new_chat_member.status == ChatMember.KICKED:
        await notify_owner_block(context, update.my_chat_member.from_user)

# ------------------- دالة البداية -------------------
async def start(update: Update, context: CallbackContext) -> int:
    user = update.effective_user
    await notify_owner_start(context, user)

    text = (
        f"🎵 *{BOT_NAME}* 🎵\n"
        f"أهلاً {user.first_name or 'صديقي'}،\n\n"
        f"• لتعديل ملف صوتي: أرسل ملف MP3\n"
        f"• لتحميل من يوتيوب: أرسل اسم الأغنية\n\n"
        f"👤 {BOT_OWNER}\n📢 {BOT_CHANNEL}"
    )
    if update.message:
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=get_main_keyboard())
    else:
        await update.callback_query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=get_main_keyboard())
    return MAIN

# ------------------- معالجة القائمة الرئيسية -------------------
async def main_handler(update: Update, context: CallbackContext) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "edit":
        await query.edit_message_text(
            "🔵 *تعديل ملف*\nأرسل ملف MP3.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_cancel_keyboard()
        )
        return AUDIO

    elif data == "yt":
        await query.edit_message_text(
            "🟢 *تحميل من يوتيوب*\nأرسل اسم الأغنية.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_cancel_keyboard()
        )
        return YOUTUBE

    elif data == "info":
        await query.edit_message_text(
            f"ℹ️ *معلومات*\n"
            f"المطور: {BOT_OWNER}\n"
            f"القناة: {BOT_CHANNEL}",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_keyboard()
        )
        return MAIN

    elif data == "help":
        await query.edit_message_text(
            "❓ *المساعدة*\n"
            "1. لتعديل ملف: أرسل MP3 ثم الصورة ثم الاسم.\n"
            "2. لتحميل من يوتيوب: أرسل اسم الأغنية فقط.\n"
            "3. استخدم الأزرار للتنقل والإلغاء.",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=get_back_keyboard()
        )
        return MAIN

    elif data == "back":
        await start(update, context)
        return MAIN

    elif data == "cancel":
        await query.edit_message_text("✅ تم الإلغاء.", reply_markup=get_main_keyboard())
        context.user_data.clear()
        return MAIN

# ------------------- استقبال الملف الصوتي للتعديل -------------------
async def get_audio(update: Update, context: CallbackContext) -> int:
    if update.message.audio:
        context.user_data['audio_id'] = update.message.audio.file_id
    elif update.message.document and update.message.document.file_name.lower().endswith('.mp3'):
        context.user_data['audio_id'] = update.message.document.file_id
    else:
        await update.message.reply_text("❌ أرسل ملف MP3 فقط.", reply_markup=get_cancel_keyboard())
        return AUDIO
    await update.message.reply_text("📸 الآن أرسل الصورة الجديدة.", reply_markup=get_cancel_keyboard())
    return PHOTO

async def get_photo(update: Update, context: CallbackContext) -> int:
    if update.message.photo:
        context.user_data['photo_id'] = update.message.photo[-1].file_id
    else:
        await update.message.reply_text("❌ أرسل صورة.", reply_markup=get_cancel_keyboard())
        return PHOTO
    await update.message.reply_text("📝 الآن أرسل الاسم الجديد.", reply_markup=get_cancel_keyboard())
    return NAME

async def edit_send(update: Update, context: CallbackContext) -> int:
    title = update.message.text.strip()
    if not title:
        await update.message.reply_text("❌ اكتب الاسم.", reply_markup=get_cancel_keyboard())
        return NAME

    msg = await update.message.reply_text("⏳ جاري التحميل والتعديل...")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            audio_file = await context.bot.get_file(context.user_data['audio_id'])
            audio_path = os.path.join(tmp, "audio.mp3")
            await retry_async(audio_file.download_to_drive, audio_path, retries=3)

            photo_file = await context.bot.get_file(context.user_data['photo_id'])
            photo_path = os.path.join(tmp, "thumb.jpg")
            await retry_async(photo_file.download_to_drive, photo_path, retries=3)

            caption = f"🎵 {title}\n\n✏️ {BOT_OWNER}\n📢 {BOT_CHANNEL}"
            with open(audio_path, 'rb') as a, open(photo_path, 'rb') as p:
                await retry_async(
                    context.bot.send_audio,
                    chat_id=update.effective_chat.id,
                    audio=a,
                    thumbnail=p,
                    title=title,
                    caption=caption,
                    read_timeout=600,
                    write_timeout=600,
                    connect_timeout=120,
                    retries=3
                )
        await msg.delete()
        await update.message.reply_text("✅ تم التعديل!", reply_markup=get_main_keyboard())
    except Exception as e:
        logger.error(f"خطأ في التعديل: {e}")
        await msg.edit_text(f"❌ حدث خطأ: {str(e)[:100]}")
        await update.message.reply_text("رجوع إلى القائمة.", reply_markup=get_main_keyboard())
    context.user_data.clear()
    return MAIN

# ------------------- تحميل من يوتيوب (مع دعم PythonAnywhere) -------------------
async def yt_search(update: Update, context: CallbackContext) -> int:
    query = update.message.text.strip()
    if not query:
        await update.message.reply_text("❌ اكتب اسم الأغنية.", reply_markup=get_cancel_keyboard())
        return YOUTUBE

    # التحقق من الكاش
    cached = cache.get(query)
    if cached and os.path.exists(cached):
        logger.info(f"استخدام الكاش لـ {query}")
        audio_path = cached
        title = Path(audio_path).stem
        try:
            caption = f"🎵 {title}\n\n⬇️ {BOT_OWNER}\n📢 {BOT_CHANNEL}"
            with open(audio_path, 'rb') as a:
                await context.bot.send_audio(
                    chat_id=update.effective_chat.id,
                    audio=a,
                    title=title[:100],
                    caption=caption
                )
            await update.message.reply_text("✅ تم الإرسال من الكاش!", reply_markup=get_yt_after_keyboard())
            return YOUTUBE
        except Exception as e:
            logger.error(f"فشل إرسال الملف من الكاش: {e}")
            cache.put(query, None)

    # تحميل جديد
    msg = await update.message.reply_text("⚡ جاري التحميل...")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            ydl_opts = YDL_OPTS.copy()
            ydl_opts['outtmpl'] = os.path.join(tmp, '%(title)s.%(ext)s')

            # إضافة البروكسي للطلبات إذا كنا على PythonAnywhere
            if USING_PYTHONANYWHERE:
                ydl_opts['proxy'] = PROXY
                # نضيف أيضاً إعدادات لـ requests إذا استخدمناها
                requests_session = requests.Session()
                requests_session.proxies = {'http': PROXY, 'https': PROXY}
            else:
                requests_session = requests.Session()

            loop = asyncio.get_event_loop()
            info = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: yt_dlp.YoutubeDL(ydl_opts).extract_info(f"ytsearch5:{query}", download=True)
                ),
                timeout=600
            )

            # ------------------- التحقق من صحة البيانات -------------------
            if info is None:
                await msg.edit_text("❌ فشل الاتصال بيوتيوب.", reply_markup=get_cancel_keyboard())
                return YOUTUBE

            entries = info.get('entries') if isinstance(info, dict) else None
            if entries is None or not isinstance(entries, list) or len(entries) == 0:
                await msg.edit_text("❌ لا توجد نتائج.", reply_markup=get_cancel_keyboard())
                return YOUTUBE

            # نبحث عن أول فيديو صالح
            valid_video = None
            for v in entries:
                if v and v.get('title') and v.get('webpage_url'):
                    valid_video = v
                    break

            if not valid_video:
                await msg.edit_text("❌ لم أجد أي فيديو صالح للتحميل.", reply_markup=get_cancel_keyboard())
                return YOUTUBE

            title = valid_video.get('title', 'أغنية')
            webpage_url = valid_video.get('webpage_url')

            # تحميل الفيديو الصالح
            download_opts = YDL_OPTS.copy()
            download_opts['outtmpl'] = os.path.join(tmp, '%(title)s.%(ext)s')
            if USING_PYTHONANYWHERE:
                download_opts['proxy'] = PROXY

            download_info = await asyncio.wait_for(
                loop.run_in_executor(
                    None,
                    lambda: yt_dlp.YoutubeDL(download_opts).extract_info(webpage_url, download=True)
                ),
                timeout=600
            )

            # العثور على الملف الصوتي
            audio_path = None
            for f in Path(tmp).glob('*'):
                if f.suffix in ['.m4a', '.webm', '.mp3'] and f.stat().st_size > 1024:
                    audio_path = str(f)
                    break

            if not audio_path:
                await msg.edit_text("❌ لم يتم العثور على ملف صوتي.", reply_markup=get_cancel_keyboard())
                return YOUTUBE

            # تخزين في الكاش إذا كان الملف صغيراً
            if os.path.getsize(audio_path) < 50 * 1024 * 1024:
                cache.put(query, audio_path)

            # صورة مصغرة (نستخدم الجلسة مع البروكسي)
            thumb_path = None
            thumb_url = valid_video.get('thumbnail')
            if thumb_url:
                try:
                    if USING_PYTHONANYWHERE:
                        r = requests_session.get(thumb_url, timeout=15)
                    else:
                        r = requests.get(thumb_url, timeout=15)
                    if r.status_code == 200 and len(r.content) > 512:
                        thumb_path = os.path.join(tmp, "thumb.jpg")
                        with open(thumb_path, 'wb') as f:
                            f.write(r.content)
                except Exception as e:
                    logger.warning(f"فشل تحميل الصورة: {e}")

            caption = f"🎵 {title}\n\n⬇️ {BOT_OWNER}\n📢 {BOT_CHANNEL}"
            await msg.edit_text("📤 جاري الإرسال...")

            with open(audio_path, 'rb') as a:
                if thumb_path:
                    with open(thumb_path, 'rb') as p:
                        await retry_async(
                            context.bot.send_audio,
                            chat_id=update.effective_chat.id,
                            audio=a,
                            thumbnail=p,
                            title=title[:100],
                            caption=caption,
                            read_timeout=600,
                            write_timeout=600,
                            connect_timeout=120,
                            retries=3
                        )
                else:
                    await retry_async(
                        context.bot.send_audio,
                        chat_id=update.effective_chat.id,
                        audio=a,
                        title=title[:100],
                        caption=caption,
                        read_timeout=600,
                        write_timeout=600,
                        connect_timeout=120,
                        retries=3
                    )

            await msg.delete()
            await update.message.reply_text("✅ تم التحميل!", reply_markup=get_yt_after_keyboard())

    except asyncio.TimeoutError:
        await msg.edit_text("❌ مهلة التحميل انتهت (الملف طويل جداً).", reply_markup=get_cancel_keyboard())
    except yt_dlp.utils.DownloadError as e:
        logger.error(f"خطأ تحميل يوتيوب: {e}")
        await msg.edit_text("❌ فشل التحميل (قد يكون المقطع محظوراً أو مشكلة في البروكسي).", reply_markup=get_cancel_keyboard())
    except Exception as e:
        logger.error(f"خطأ يوتيوب غير متوقع: {e}")
        await msg.edit_text(f"❌ حدث خطأ: {str(e)[:100]}", reply_markup=get_cancel_keyboard())

    return YOUTUBE

# ------------------- إلغاء -------------------
async def cancel(update: Update, context: CallbackContext) -> int:
    await update.message.reply_text("✅ تم الإلغاء.", reply_markup=get_main_keyboard())
    context.user_data.clear()
    return MAIN

# ------------------- معالج الأزرار العامة -------------------
async def global_buttons(update: Update, context: CallbackContext) -> None:
    query = update.callback_query
    await query.answer()
    if query.data == "back":
        await start(update, context)
    elif query.data == "cancel":
        await query.edit_message_text("✅ تم الإلغاء.", reply_markup=get_main_keyboard())
        context.user_data.clear()
    elif query.data == "yt":
        await query.edit_message_text("🟢 أرسل اسم الأغنية.", reply_markup=get_cancel_keyboard())

# ------------------- أمر الإحصائيات -------------------
async def stats_command(update: Update, context: CallbackContext):
    if update.effective_user.id != OWNER_ID:
        await update.message.reply_text("❌ هذا الأمر للمطور فقط.")
        return
    await update.message.reply_text(
        f"📊 *إحصائيات*\n"
        f"👥 المستخدمين: {len(notified_users)}\n"
        f"🚫 المحظورين: {len(blocked_users)}",
        parse_mode=ParseMode.MARKDOWN
    )

# ------------------- معالج الأخطاء العام -------------------
async def error_handler(update: Update, context: CallbackContext):
    logger.error(f"حدث خطأ: {context.error}")
    try:
        if update and update.effective_chat:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="❌ حدث خطأ غير متوقع. حاول مرة أخرى."
            )
    except:
        pass

# ------------------- التشغيل الرئيسي -------------------
def main():
    print("=" * 50)
    print("🎵 بوت لورد ميوزك (للاستضافة على PythonAnywhere)")
    print("=" * 50)
    print(f"👤 {BOT_OWNER}")
    print(f"📢 {BOT_CHANNEL}")
    print(f"🔧 وضع PythonAnywhere: {'✅ مفعل' if USING_PYTHONANYWHERE else '❌ غير مفعل'}")
    print("✅ البوت شغال... (يعمل عبر البروكسي)")
    print("=" * 50)

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(ChatMemberHandler(track_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(CommandHandler('stats', stats_command))
    app.add_error_handler(error_handler)

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler('start', start)],
        states={
            MAIN: [CallbackQueryHandler(main_handler, pattern="^(edit|yt|info|help|back|cancel)$")],
            AUDIO: [MessageHandler(filters.AUDIO | filters.Document.MP3, get_audio)],
            PHOTO: [MessageHandler(filters.PHOTO | filters.Document.IMAGE, get_photo)],
            NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, edit_send)],
            YOUTUBE: [MessageHandler(filters.TEXT & ~filters.COMMAND, yt_search)],
        },
        fallbacks=[CommandHandler('cancel', cancel)],
        allow_reentry=True
    )
    app.add_handler(conv_handler)
    app.add_handler(CallbackQueryHandler(global_buttons, pattern="^(back|cancel|yt)$"))
    app.run_polling(drop_pending_updates=True)

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 تم إيقاف البوت.")
    except Exception as e:
        print(f"❌ خطأ في التشغيل: {e}")
