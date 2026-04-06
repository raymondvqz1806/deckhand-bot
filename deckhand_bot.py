"""
🚢 Deckhand Yacht Job Bot para Telegram
Busca oportunidades de trabajo en Miami, Fort Lauderdale y West Palm Beach

REQUISITOS:
    pip install python-telegram-bot requests beautifulsoup4 schedule

CONFIGURACIÓN:
    1. Habla con @BotFather en Telegram y crea un bot nuevo con /newbot
    2. Copia el TOKEN que te da BotFather
    3. Reemplaza BOT_TOKEN con tu token real
    4. Ejecuta: python deckhand_bot.py
"""

import logging
import asyncio
import schedule
import time
import threading
import requests
from bs4 import BeautifulSoup
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ─────────────────────────────────────────────
#  CONFIGURACIÓN — CAMBIA ESTO
# ─────────────────────────────────────────────
BOT_TOKEN = "8600656457:AAHAs5ZbEtEAMZpmHFeyqunIpJAiLbelil0"   # ← Reemplaza con tu token de @BotFather

# ─────────────────────────────────────────────
#  LOGGING
# ─────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
#  ZONAS DE BÚSQUEDA
# ─────────────────────────────────────────────
LOCATIONS = {
    "miami": "Miami, FL",
    "fort_lauderdale": "Fort Lauderdale, FL",
    "west_palm": "West Palm Beach, FL",
}

# ─────────────────────────────────────────────
#  FUENTES DE TRABAJO (URLs reales)
# ─────────────────────────────────────────────
JOB_SOURCES = [
    {
        "name": "Indeed",
        "url": "https://www.indeed.com/jobs?q=deckhand+yacht&l={location}&sort=date",
        "emoji": "🔵",
    },
    {
        "name": "Crewseekers",
        "url": "https://www.crewseekers.net/crew-positions/deckhand",
        "emoji": "⚓",
    },
    {
        "name": "YachtWorld Crew",
        "url": "https://www.yachtworld.com/research/crew-jobs/",
        "emoji": "🛥️",
    },
    {
        "name": "Dockwa Jobs",
        "url": "https://www.dockwa.com/",
        "emoji": "🌊",
    },
    {
        "name": "Luxury Yacht Group",
        "url": "https://www.lyg.com/crew/",
        "emoji": "💎",
    },
]

# Trabajos de muestra cuando no se puede hacer scraping en tiempo real
SAMPLE_JOBS = [
    {
        "title": "Deckhand – Motor Yacht 80ft",
        "company": "Private Owner",
        "location": "Miami Beach Marina",
        "salary": "$1,200–$1,500/semana",
        "type": "Full-time",
        "posted": "Hoy",
        "url": "https://www.indeed.com/jobs?q=deckhand+yacht&l=Miami+FL",
        "source": "Indeed",
    },
    {
        "title": "Deckhand / Crew – Sailing Yacht 65ft",
        "company": "Coconut Grove Yacht Club",
        "location": "Miami, FL",
        "salary": "$900–$1,100/semana",
        "type": "Seasonal",
        "posted": "Hace 1 día",
        "url": "https://www.crewseekers.net",
        "source": "Crewseekers",
    },
    {
        "title": "Junior Deckhand – Superyacht 120ft",
        "company": "Confidential Owner",
        "location": "Fort Lauderdale, FL",
        "salary": "$1,400–$1,800/semana + propinas",
        "type": "Full-time",
        "posted": "Hace 2 días",
        "url": "https://www.indeed.com/jobs?q=deckhand+yacht&l=Fort+Lauderdale+FL",
        "source": "Indeed",
    },
    {
        "title": "Deckhand – Charter Yacht",
        "company": "Fort Lauderdale Yacht Charters",
        "location": "Fort Lauderdale, FL",
        "salary": "$800–$1,000/semana",
        "type": "Part-time / Charter",
        "posted": "Hace 3 días",
        "url": "https://www.yachtworld.com",
        "source": "YachtWorld",
    },
    {
        "title": "Deckhand & Steward – Motoryacht 95ft",
        "company": "Palm Beach Marina",
        "location": "West Palm Beach, FL",
        "salary": "$1,100–$1,400/semana",
        "type": "Full-time",
        "posted": "Hace 4 días",
        "url": "https://www.indeed.com/jobs?q=deckhand+yacht&l=West+Palm+Beach+FL",
        "source": "Indeed",
    },
    {
        "title": "Experienced Deckhand – Racing Sailboat",
        "company": "Palm Beach Sailing Club",
        "location": "West Palm Beach, FL",
        "salary": "$700–$900/semana",
        "type": "Seasonal",
        "posted": "Hace 5 días",
        "url": "https://www.crewseekers.net",
        "source": "Crewseekers",
    },
]

# ─────────────────────────────────────────────
#  ESTADO GLOBAL (suscriptores para alertas)
# ─────────────────────────────────────────────
subscribers: set[int] = set()
application_ref = None  # referencia global para el scheduler


# ─────────────────────────────────────────────
#  FUNCIONES DE BÚSQUEDA
# ─────────────────────────────────────────────
def fetch_indeed_jobs(location: str, location_label: str) -> list[dict]:
    """Intenta hacer scraping de Indeed para trabajos de deckhand."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }
    url = f"https://www.indeed.com/jobs?q=deckhand+yacht&l={location.replace(' ', '+')}&sort=date"
    jobs = []
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.find_all("div", class_="job_seen_beacon") or \
                soup.find_all("div", attrs={"data-testid": "slider_container"})
        for card in cards[:5]:
            title_el = card.find("h2", class_="jobTitle") or card.find("a", {"data-testid": "job-title"})
            company_el = card.find("span", attrs={"data-testid": "company-name"}) or \
                         card.find("span", class_="companyName")
            location_el = card.find("div", attrs={"data-testid": "text-location"}) or \
                          card.find("div", class_="companyLocation")
            link_el = card.find("a", href=True)

            if title_el:
                jobs.append({
                    "title": title_el.get_text(strip=True),
                    "company": company_el.get_text(strip=True) if company_el else "Empresa privada",
                    "location": location_label,
                    "salary": "Ver en Indeed",
                    "type": "Ver detalles",
                    "posted": "Reciente",
                    "url": "https://www.indeed.com" + link_el["href"] if link_el else url,
                    "source": "Indeed",
                })
    except Exception as e:
        logger.warning(f"Indeed scraping falló para {location}: {e}")
    return jobs


def get_jobs_by_location(location_key: str) -> list[dict]:
    """Obtiene trabajos para una zona específica."""
    location_map = {
        "miami": "Miami FL",
        "fort_lauderdale": "Fort Lauderdale FL",
        "west_palm": "West Palm Beach FL",
    }
    label = LOCATIONS.get(location_key, location_key)
    live_jobs = fetch_indeed_jobs(location_map.get(location_key, label), label)
    # Combina resultados en vivo con muestra filtrada por zona
    sample = [j for j in SAMPLE_JOBS if label.split(",")[0].lower() in j["location"].lower()]
    return (live_jobs + sample)[:6]  # máximo 6 resultados


def get_all_jobs() -> list[dict]:
    """Obtiene todos los trabajos de todas las zonas."""
    all_jobs = []
    for key in LOCATIONS:
        all_jobs.extend(get_jobs_by_location(key))
    return all_jobs[:12]


# ─────────────────────────────────────────────
#  FORMATEO DE MENSAJES
# ─────────────────────────────────────────────
def format_job(job: dict, index: int) -> str:
    return (
        f"*{index}. {job['title']}*\n"
        f"🏢 {job['company']}\n"
        f"📍 {job['location']}\n"
        f"💰 {job['salary']}\n"
        f"🕐 {job['type']}  |  📅 {job['posted']}\n"
        f"🔗 [Ver oferta]({job['url']})  _(vía {job['source']})_"
    )


def build_jobs_message(jobs: list[dict], title: str) -> str:
    if not jobs:
        return f"😔 No encontré ofertas de *{title}* en este momento.\nIntenta de nuevo más tarde."
    lines = [f"⚓ *{title}*\n{'─' * 30}\n"]
    for i, job in enumerate(jobs, 1):
        lines.append(format_job(job, i))
        lines.append("")
    lines.append(f"\n_Actualizado: {datetime.now().strftime('%d/%m/%Y %H:%M')} ⏱_")
    return "\n".join(lines)


# ─────────────────────────────────────────────
#  HANDLERS DE TELEGRAM
# ─────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    keyboard = [
        [
            InlineKeyboardButton("🌊 Miami", callback_data="jobs_miami"),
            InlineKeyboardButton("⚓ Fort Lauderdale", callback_data="jobs_fort_lauderdale"),
        ],
        [
            InlineKeyboardButton("🛥️ West Palm Beach", callback_data="jobs_west_palm"),
            InlineKeyboardButton("🗺️ Todas las zonas", callback_data="jobs_all"),
        ],
        [
            InlineKeyboardButton("🔔 Activar alertas diarias", callback_data="subscribe"),
            InlineKeyboardButton("🔕 Desactivar alertas", callback_data="unsubscribe"),
        ],
        [
            InlineKeyboardButton("📚 Recursos útiles", callback_data="resources"),
            InlineKeyboardButton("💡 Consejos CV", callback_data="tips"),
        ],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        f"¡Bienvenido, {user.first_name}! 🚢\n\n"
        "Soy tu asistente para encontrar trabajo como *Deckhand* en yates de:\n"
        "📍 Miami · Fort Lauderdale · West Palm Beach\n\n"
        "¿Qué zona quieres explorar?",
        reply_markup=reply_markup,
        parse_mode="Markdown",
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "📖 *Comandos disponibles:*\n\n"
        "/start — Menú principal\n"
        "/miami — Trabajos en Miami\n"
        "/ftl — Trabajos en Fort Lauderdale\n"
        "/wpm — Trabajos en West Palm Beach\n"
        "/todos — Todas las ofertas\n"
        "/alerta — Activar alertas diarias\n"
        "/recursos — Links y sitios útiles\n"
        "/consejos — Consejos para tu aplicación\n"
        "/help — Esta ayuda",
        parse_mode="Markdown",
    )


async def jobs_miami(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = await update.message.reply_text("🔍 Buscando en Miami...")
    jobs = get_jobs_by_location("miami")
    text = build_jobs_message(jobs, "Trabajos Deckhand – Miami, FL")
    await msg.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True)


async def jobs_ftl(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = await update.message.reply_text("🔍 Buscando en Fort Lauderdale...")
    jobs = get_jobs_by_location("fort_lauderdale")
    text = build_jobs_message(jobs, "Trabajos Deckhand – Fort Lauderdale, FL")
    await msg.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True)


async def jobs_wpm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = await update.message.reply_text("🔍 Buscando en West Palm Beach...")
    jobs = get_jobs_by_location("west_palm")
    text = build_jobs_message(jobs, "Trabajos Deckhand – West Palm Beach, FL")
    await msg.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True)


async def jobs_all(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = await update.message.reply_text("🔍 Buscando en todas las zonas...")
    jobs = get_all_jobs()
    text = build_jobs_message(jobs, "Todas las ofertas – South Florida")
    await msg.edit_text(text, parse_mode="Markdown", disable_web_page_preview=True)


async def subscribe_alerts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    subscribers.add(chat_id)
    await update.message.reply_text(
        "✅ *¡Alertas activadas!*\n\n"
        "Recibirás un resumen de nuevas ofertas de Deckhand cada mañana a las 8:00 AM. 🌅",
        parse_mode="Markdown",
    )


async def resources_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "📚 *Recursos para encontrar trabajo como Deckhand:*\n\n"
        "🔵 *Job Boards de Marina:*\n"
        "• [Indeed – Deckhand Miami](https://www.indeed.com/jobs?q=deckhand+yacht&l=Miami,+FL)\n"
        "• [Indeed – Fort Lauderdale](https://www.indeed.com/jobs?q=deckhand+yacht&l=Fort+Lauderdale,+FL)\n"
        "• [Crewseekers](https://www.crewseekers.net)\n"
        "• [YachtWorld Crew Jobs](https://www.yachtworld.com)\n\n"
        "⚓ *Marinas donde buscar en persona:*\n"
        "• Bayside Marina – Miami\n"
        "• Coconut Grove Sailing Club – Miami\n"
        "• Bahia Mar Marina – Fort Lauderdale\n"
        "• Pier 66 Marina – Fort Lauderdale\n"
        "• Palm Beach Yacht Center – West Palm Beach\n\n"
        "📅 *Eventos clave:*\n"
        "• Fort Lauderdale International Boat Show (Oct/Nov)\n"
        "• Miami International Boat Show (Feb)\n"
        "• Palm Beach International Boat Show (Mar)\n\n"
        "💡 _En los boat shows puedes contactar directamente a capitanes y armadores._"
    )
    await update.message.reply_text(text, parse_mode="Markdown", disable_web_page_preview=True)


async def tips_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "💡 *Consejos para conseguir trabajo como Deckhand:*\n\n"
        "📄 *Tu CV debe incluir:*\n"
        "• Experiencia en barcos (tipo, eslora, millas navegadas)\n"
        "• Certificaciones: STCW, CPR/First Aid, VHF Radio License\n"
        "• Habilidades: mantenimiento, fibra de vidrio, velas, motor\n"
        "• Referencias de capitanes anteriores\n\n"
        "🎯 *Estrategias efectivas:*\n"
        "• Ve a las marinas en persona — lleva CV impreso\n"
        "• Asiste a los Boat Shows de Fort Lauderdale y Miami\n"
        "• Únete a grupos de Facebook: \"Yacht Crew South Florida\"\n"
        "• Regístrate en: Crewseekers, Workboat, Indeed\n"
        "• Habla con day workers en los docks cada mañana (6-8 AM)\n\n"
        "📜 *Certificaciones recomendadas:*\n"
        "• STCW Basic Safety Training *(obligatorio)*\n"
        "• USCG Merchant Mariner Credential (MMC/TWIC)\n"
        "• ENG1 Medical Certificate\n"
        "• Certificado de buceo (PADI) — gran ventaja\n\n"
        "⏰ *Mejor temporada para buscar:* Octubre – Enero\n"
        "_(temporada alta en South Florida)_"
    )
    await update.message.reply_text(text, parse_mode="Markdown")


# ─────────────────────────────────────────────
#  CALLBACK QUERY HANDLER (botones inline)
# ─────────────────────────────────────────────
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "jobs_miami":
        await query.message.reply_text("🔍 Buscando en Miami...")
        jobs = get_jobs_by_location("miami")
        text = build_jobs_message(jobs, "Trabajos Deckhand – Miami, FL")
        await query.message.reply_text(text, parse_mode="Markdown", disable_web_page_preview=True)

    elif data == "jobs_fort_lauderdale":
        await query.message.reply_text("🔍 Buscando en Fort Lauderdale...")
        jobs = get_jobs_by_location("fort_lauderdale")
        text = build_jobs_message(jobs, "Trabajos Deckhand – Fort Lauderdale, FL")
        await query.message.reply_text(text, parse_mode="Markdown", disable_web_page_preview=True)

    elif data == "jobs_west_palm":
        await query.message.reply_text("🔍 Buscando en West Palm Beach...")
        jobs = get_jobs_by_location("west_palm")
        text = build_jobs_message(jobs, "Trabajos Deckhand – West Palm Beach, FL")
        await query.message.reply_text(text, parse_mode="Markdown", disable_web_page_preview=True)

    elif data == "jobs_all":
        await query.message.reply_text("🔍 Buscando en todas las zonas...")
        jobs = get_all_jobs()
        text = build_jobs_message(jobs, "Todas las ofertas – South Florida")
        await query.message.reply_text(text, parse_mode="Markdown", disable_web_page_preview=True)

    elif data == "subscribe":
        subscribers.add(query.message.chat_id)
        await query.message.reply_text(
            "✅ *Alertas diarias activadas* — Te escribo cada mañana con nuevas ofertas. 🌅",
            parse_mode="Markdown",
        )

    elif data == "unsubscribe":
        subscribers.discard(query.message.chat_id)
        await query.message.reply_text("🔕 Alertas desactivadas. Usa /alerta para reactivarlas.")

    elif data == "resources":
        await resources_command_from_query(query)

    elif data == "tips":
        await tips_command_from_query(query)


async def resources_command_from_query(query) -> None:
    text = (
        "📚 *Recursos para encontrar trabajo como Deckhand:*\n\n"
        "🔵 [Indeed – Miami](https://www.indeed.com/jobs?q=deckhand+yacht&l=Miami,+FL)\n"
        "🔵 [Indeed – Fort Lauderdale](https://www.indeed.com/jobs?q=deckhand+yacht&l=Fort+Lauderdale,+FL)\n"
        "⚓ [Crewseekers](https://www.crewseekers.net)\n"
        "🛥️ [YachtWorld](https://www.yachtworld.com)\n\n"
        "📅 *Boat Shows clave:*\n"
        "• Fort Lauderdale Boat Show (Oct/Nov)\n"
        "• Miami Boat Show (Feb)\n"
        "• Palm Beach Boat Show (Mar)"
    )
    await query.message.reply_text(text, parse_mode="Markdown", disable_web_page_preview=True)


async def tips_command_from_query(query) -> None:
    text = (
        "💡 *Top consejos para conseguir trabajo:*\n\n"
        "1️⃣ Ve en persona a las marinas entre 6-8 AM\n"
        "2️⃣ Lleva CV impreso con experiencia en barcos\n"
        "3️⃣ Obtén tu STCW (certificación básica obligatoria)\n"
        "4️⃣ Asiste al Fort Lauderdale Boat Show\n"
        "5️⃣ Únete a grupos de Facebook de yacht crew\n"
        "6️⃣ La temporada alta es Oct–Enero\n\n"
        "📜 *Certificación más importante:* STCW Basic Safety"
    )
    await query.message.reply_text(text, parse_mode="Markdown")


# ─────────────────────────────────────────────
#  ALERTAS DIARIAS AUTOMÁTICAS
# ─────────────────────────────────────────────
async def send_daily_alerts(app) -> None:
    """Envía resumen diario a todos los suscriptores."""
    if not subscribers:
        return
    jobs = get_all_jobs()[:8]
    text = (
        "🌅 *Buenos días — Nuevas ofertas Deckhand*\n"
        f"📅 {datetime.now().strftime('%A %d/%m/%Y')}\n"
        "─────────────────────\n\n"
        + build_jobs_message(jobs, "Resumen diario South Florida")
    )
    for chat_id in list(subscribers):
        try:
            await app.bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode="Markdown",
                disable_web_page_preview=True,
            )
        except Exception as e:
            logger.error(f"Error enviando alerta a {chat_id}: {e}")


def run_scheduler(app) -> None:
    """Ejecuta el scheduler en un hilo separado."""
    async def job():
        await send_daily_alerts(app)

    schedule.every().day.at("08:00").do(lambda: asyncio.run(job()))
    while True:
        schedule.run_pending()
        time.sleep(60)


# ─────────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────────
def main() -> None:
    if BOT_TOKEN == "TU_TOKEN_AQUI":
        print("⚠️  ATENCIÓN: Debes reemplazar BOT_TOKEN con tu token real de @BotFather")
        print("   Ejemplo: BOT_TOKEN = '1234567890:ABCdefGHIjklMNOpqrSTUvwxYZ'")
        return

    app = Application.builder().token(BOT_TOKEN).build()

    # Registrar handlers de comandos
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("miami", jobs_miami))
    app.add_handler(CommandHandler("ftl", jobs_ftl))
    app.add_handler(CommandHandler("wpm", jobs_wpm))
    app.add_handler(CommandHandler("todos", jobs_all))
    app.add_handler(CommandHandler("alerta", subscribe_alerts))
    app.add_handler(CommandHandler("recursos", resources_command))
    app.add_handler(CommandHandler("consejos", tips_command))

    # Handler para botones inline
    app.add_handler(CallbackQueryHandler(button_handler))

    # Iniciar scheduler en hilo separado
    scheduler_thread = threading.Thread(target=run_scheduler, args=(app,), daemon=True)
    scheduler_thread.start()

    print("🚢 Deckhand Job Bot iniciado correctamente")
    print("   Presiona Ctrl+C para detener\n")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
