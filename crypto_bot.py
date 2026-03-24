import asyncio
import logging
from datetime import datetime
from typing import List, Dict
import time
import hashlib
import os

import aiohttp
import feedparser
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

# Токен из переменной окружения (безопасно!)
TOKEN = os.environ.get("8711338361:AAEeZ20VS_Vj-2EvK_ePD6DAGJwhZrDwoxQ")

# Используем международные источники (доступны всегда)
RSS_FEEDS = {
    "cointelegraph": "https://cointelegraph.com/rss",
    "coindesk": "https://www.coindesk.com/feed/",
    "decrypt": "https://decrypt.co/feed",
}

# Кэш
news_cache = []
cache_time = 0
CACHE_DURATION = 90

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

def simple_translate(text: str) -> str:
    """Простой перевод ключевых слов на русский"""
    translations = {
        "Bitcoin": "Биткоин",
        "Ethereum": "Эфириум", 
        "Solana": "Солана",
        "price": "цена",
        "market": "рынок",
        "crypto": "крипто",
        "exchange": "биржа",
        "trading": "торговля",
        "analysis": "анализ",
        "update": "обновление",
        "news": "новости",
        "daily": "ежедневно",
        "report": "отчет",
        "Breaking": "Срочно",
        "Alert": "Внимание",
    }
    for en, ru in translations.items():
        text = text.replace(en, ru)
    return text

def clean_text(text: str) -> str:
    """Очистка от HTML"""
    import re
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'\s+', ' ', text)
    text = text[:300]
    return text.strip()

def get_news_fast() -> List[Dict]:
    """Быстрое получение новостей"""
    global news_cache, cache_time
    
    if news_cache and (time.time() - cache_time) < CACHE_DURATION:
        return news_cache
    
    all_news = []
    
    for source_name, feed_url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(feed_url, timeout=8)
            
            if not feed.entries:
                continue
                
            for entry in feed.entries[:5]:
                title = entry.title
                news_id = hashlib.md5(entry.link.encode()).hexdigest()
                
                summary = entry.get("summary", "")
                if summary:
                    summary = clean_text(summary)
                    summary = simple_translate(summary)
                
                all_news.append({
                    "id": news_id,
                    "title": simple_translate(title[:100]),
                    "content": summary,
                    "published": entry.get("published", ""),
                    "source": "CoinTelegraph" if source_name == "cointelegraph" else "CoinDesk" if source_name == "coindesk" else "Decrypt"
                })
        except Exception as e:
            logger.error(f"Ошибка {source_name}: {e}")
            continue
    
    all_news.sort(key=lambda x: x["published"], reverse=True)
    news_cache = all_news[:8]
    cache_time = time.time()
    
    return news_cache

async def get_prices():
    """Получение цен"""
    url = "https://api.coingecko.com/api/v3/simple/price"
    params = {"ids": "bitcoin,ethereum,solana", "vs_currencies": "usd", "include_24hr_change": "true"}
    try:
        timeout = aiohttp.ClientTimeout(total=5)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, params=params) as response:
                data = await response.json()
                return {
                    "btc": data.get("bitcoin", {}),
                    "eth": data.get("ethereum", {}),
                    "sol": data.get("solana", {})
                }
    except Exception as e:
        logger.error(f"Ошибка цен: {e}")
        return {}

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    keyboard = [
        [InlineKeyboardButton("📰 Новости", callback_data="news")],
        [InlineKeyboardButton("💰 Цены", callback_data="prices")],
    ]
    await update.message.reply_text(
        f"🚀 Привет, {user.first_name}!\n\n"
        f"📰 *Новости крипторынка*\n"
        f"💰 *Актуальные цены*\n\n"
        f"🔹 /news - последние новости\n"
        f"🔹 /prices - цены BTC, ETH, SOL\n"
        f"🔹 /help - помощь\n\n"
        f"📡 *Источники:* CoinTelegraph, CoinDesk, Decrypt\n"
        f"🌐 Новости на русском",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🤖 *Команды*\n\n"
        "/news - последние новости\n"
        "/prices - цены BTC, ETH, SOL\n"
        "/start - приветствие\n"
        "/help - справка\n\n"
        "📡 *Источники:* CoinTelegraph, CoinDesk, Decrypt\n"
        "🌐 *Язык:* русский (автоперевод)\n"
        "💰 *Цены:* CoinGecko",
        parse_mode="Markdown"
    )

async def news_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("📰 Загружаю новости... ⏳")
    
    news_items = get_news_fast()
    
    if not news_items:
        await msg.edit_text("❌ Не удалось загрузить новости. Попробуйте позже.")
        return
    
    await msg.delete()
    
    for item in news_items[:6]:
        message = f"📰 *{item['title']}*\n\n"
        
        if item.get("content"):
            message += f"{item['content'][:200]}\n\n"
        
        message += f"📌 *Источник:* {item['source']}"
        
        try:
            await update.message.reply_text(message, parse_mode="Markdown")
        except:
            await update.message.reply_text(message.replace("*", ""))
        
        await asyncio.sleep(0.3)
    
    await update.message.reply_text("✅ Готово! Используйте /news для обновления")

async def prices_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("💰 Загружаю цены... ⏳")
    
    prices = await get_prices()
    
    if not prices:
        await msg.edit_text("❌ Не удалось загрузить цены. Попробуйте позже.")
        return
    
    await msg.delete()
    
    message = "💰 *Криптовалюты сейчас*\n\n"
    
    if prices.get("btc"):
        btc = prices["btc"]
        change = btc.get("usd_24h_change", 0)
        emoji = "🟢" if change >= 0 else "🔴"
        sign = "+" if change >= 0 else ""
        message += f"₿ *БИТКОИН (BTC)*\n"
        message += f"   💵 ${btc.get('usd', 0):,.0f}\n"
        message += f"   📈 {emoji} {sign}{change:.2f}% за 24ч\n\n"
    
    if prices.get("eth"):
        eth = prices["eth"]
        change = eth.get("usd_24h_change", 0)
        emoji = "🟢" if change >= 0 else "🔴"
        sign = "+" if change >= 0 else ""
        message += f"⟠ *ЭФИРИУМ (ETH)*\n"
        message += f"   💵 ${eth.get('usd', 0):,.0f}\n"
        message += f"   📈 {emoji} {sign}{change:.2f}% за 24ч\n\n"
    
    if prices.get("sol"):
        sol = prices["sol"]
        change = sol.get("usd_24h_change", 0)
        emoji = "🟢" if change >= 0 else "🔴"
        sign = "+" if change >= 0 else ""
        message += f"◎ *СОЛАНА (SOL)*\n"
        message += f"   💵 ${sol.get('usd', 0):,.2f}\n"
        message += f"   📈 {emoji} {sign}{change:.2f}% за 24ч\n\n"
    
    message += f"🕒 {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"
    
    keyboard = [[InlineKeyboardButton("🔄 Обновить цены", callback_data="prices")]]
    
    await update.message.reply_text(message, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    if query.data == "news":
        await query.edit_message_text("📰 Загружаю... ⏳")
        news_items = get_news_fast()
        
        if news_items:
            for item in news_items[:4]:
                msg = f"📰 *{item['title']}*\n\n"
                if item.get("content"):
                    msg += f"{item['content'][:150]}\n\n"
                msg += f"📌 {item['source']}"
                await query.message.reply_text(msg, parse_mode="Markdown")
                await asyncio.sleep(0.3)
            await query.message.reply_text("✅ Новости загружены")
            await query.delete()
        else:
            await query.edit_message_text("❌ Не удалось загрузить новости")
    
    elif query.data == "prices":
        prices = await get_prices()
        if prices:
            msg = "💰 *Цены*\n\n"
            if prices.get("btc"):
                msg += f"₿ BTC: ${prices['btc'].get('usd', 0):,.0f}\n"
            if prices.get("eth"):
                msg += f"⟠ ETH: ${prices['eth'].get('usd', 0):,.0f}\n"
            if prices.get("sol"):
                msg += f"◎ SOL: ${prices['sol'].get('usd', 0):,.2f}\n"
            await query.edit_message_text(msg, parse_mode="Markdown")
        else:
            await query.edit_message_text("❌ Ошибка загрузки цен")

def main():
    if not TOKEN:
        logger.error("❌ Ошибка: TELEGRAM_TOKEN не задан!")
        return
    
    app = Application.builder().token(TOKEN).build()
    
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("news", news_command))
    app.add_handler(CommandHandler("prices", prices_command))
    app.add_handler(CallbackQueryHandler(button_callback))
    
    logger.info("✅ Бот запущен на сервере Render!")
    app.run_polling()

if __name__ == "__main__":
    main()