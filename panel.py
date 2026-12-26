"""In-bot admin panel — inline-button control center.

Features: users list + card (ban/unban, premium, coins, create link, per-user delay),
links list + card (enable/disable, delete, per-link delay), coins settings,
daily bonus (set amount, grant to all), default delay, settings, find user, broadcast.
"""
import asyncio
import html
import re

from aiogram import F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
import db

router = Router()

USERS_PER_PAGE = 8
LINKS_PER_PAGE = 8

SETTING_RULES = {
    "daily_bonus": (0, 1000),
    "link_cost": (0, 100000),
    "default_delay": (0, 120),
    "free_links_per_day": (0, 1000),
    "max_capture_seconds": (5, 300),
}

SETTING_PROMPTS = {
    "daily_bonus": "🎁 Send the new daily bonus amount in coins (0–1000).",
    "link_cost": "💰 Send the new coin cost of an extra link (0–100000). 0 = extra links are free.",
    "default_delay": "⏱ Send the default delay in seconds (0–120) between Allow and recording start.",
    "free_links_per_day": "🆓 Send the number of free links per user per day (0–1000).",
    "max_capture_seconds": "📹 Send the max capture length in seconds (5–300).",
}


class AdminSG(StatesGroup):
    coins = State()
    delay_user = State()
    delay_link = State()
    setting = State()
    broadcast = State()
    find = State()


def is_admin(tg_id) -> bool:
    try:
        return int(tg_id) in config.ADMIN_IDS
    except (TypeError, ValueError):
        return False


def url_of(code: str) -> str:
    return f"{config.PUBLIC_URL}/c/{code}"


def kb(rows) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


async def _edit(c: CallbackQuery, text: str, markup=None):
    try:
        await c.message.edit_text(text, reply_markup=markup, disable_web_page_preview=True)
    except Exception:
        try:
            await c.message.answer(text, reply_markup=markup, disable_web_page_preview=True)
        except Exception:
            pass


# ---------------- views ----------------

def home_view():
    s = db.stats()
    text = (
        "🛠 <b>Admin Panel — CamPhantom</b>\n\n"
        f"👥 Users: <b>{s['users']}</b>  ·  ⚡ {s['premium']} premium  ·  🚫 {s['banned']} banned\n"
        f"🔗 Links: <b>{s['links']}</b>  ·  👁 {s['visits']}  ·  📸 {s['captures']}\n\n"
        f"💰 Extra link cost: <b>{db.get_int_setting('link_cost')}</b> coins\n"
        f"🎁 Daily bonus: <b>{db.get_int_setting('daily_bonus')}</b> coins\n"
        f"⏱ Default delay: <b>{db.get_int_setting('default_delay')}s</b>\n"
        f"🆓 Free links/day: <b>{db.get_int_setting('free_links_per_day')}</b>"
    )
    rows = [
        [btn("👥 Users", "p:users:0"), btn("🔗 Links", "p:links:0")],
        [btn("💰 Coins", "p:coinsmenu"), btn("🎁 Bonus", "p:bonusmenu")],
        [btn("⏱ Delay", "p:delaymenu"), btn("⚙️ Settings", "p:settings")],
        [btn("🔍 Find user", "p:find"), btn("📣 Broadcast", "p:broadcast")],
        [btn("🔄 Refresh", "p:home")],
    ]
    return text, kb(rows)


def users_view(page: int):
    users = db.list_users(limit=5000)
    total = len(users)
    pages = max(1, (total + USERS_PER_PAGE - 1) // USERS_PER_PAGE)
    page = max(0, min(int(page), pages - 1))
    chunk = users[page * USERS_PER_PAGE:(page + 1) * USERS_PER_PAGE]

    lines = [f"👥 <b>Users</b> — page {page + 1}/{pages} · total <b>{total}</b>\n"]
    rows = []
    for u in chunk:
        flags = ""
        if u.get("banned"):
            flags += "🚫 "
        if u.get("premium"):
            flags += "⚡ "
        name = u.get("username") or u.get("first_name") or "—"
        label = f"{flags}{name} · {u['tg_id']} · 💰{int(u.get('coins') or 0)}"
        rows.append([btn(label[:64], f"p:user:{u['tg_id']}")])

    nav = []
    if page > 0:
        nav.append(btn("⬅️ Prev", f"p:users:{page - 1}"))
    nav.append(btn("🏠 Panel", "p:home"))
    if page < pages - 1:
        nav.append(btn("Next ➡️", f"p:users:{page + 1}"))
    rows.append(nav)
    return "\n".join(lines), kb(rows)


def user_view(tg_id):
    tg_id = str(tg_id)
    u = db.get_user(tg_id)
    links = db.list_links(tg_id)
    visits = sum(l["visits"] for l in links)
    caps = sum(l["captures"] for l in links)

    if not u:
        text = (
            f"👤 <b>User {tg_id}</b>\n\n"
            "No profile yet — this ID hasn't started the bot.\n"
            "You can still give coins or create a link for them."
        )
        rows = [
            [btn("✏️ Set coins", f"p:coins:{tg_id}"), btn("🔗 Create link", f"p:newlink:{tg_id}")],
            [btn("👥 Users", "p:users:0"), btn("🏠 Panel", "p:home")],
        ]
        return text, kb(rows)

    name = _esc(u.get("first_name") or "—")
    uname = ("@" + _esc(u["username"])) if u.get("username") else "—"
    delay = u.get("delay")
    d_txt = f"{delay}s (custom)" if delay is not None else f"{db.get_int_setting('default_delay')}s (default)"
    banned = bool(u.get("banned"))
    prem = bool(u.get("premium"))

    text = (
        f"👤 <b>User {tg_id}</b>\n"
        f"{name} · {uname}\n"
        "────────────────────\n"
        f"💰 Coins: <b>{int(u.get('coins') or 0)}</b>\n"
        f"⚡ Premium: <b>{'yes' if prem else 'no'}</b>\n"
        f"🚫 Banned: <b>{'yes' if banned else 'no'}</b>\n"
        f"⏱ Delay: <b>{d_txt}</b>\n"
        f"🔗 Links: <b>{len(links)}</b>  ·  👁 {visits}  ·  📸 {caps}\n"
        f"🕒 Last seen: {_esc(u.get('last_seen') or '—')}"
    )
    rows = [
        [btn("✅ Unban" if banned else "🚫 Ban", f"p:ban:{tg_id}"),
         btn("⬇️ Remove premium" if prem else "⚡ Give premium", f"p:prem:{tg_id}")],
        [btn("➕ +10", f"p:coinsq:{tg_id}:10"), btn("➖ −10", f"p:coinsq:{tg_id}:-10"),
         btn("✏️ Set coins", f"p:coins:{tg_id}")],
        [btn("🔗 Create link", f"p:newlink:{tg_id}"), btn("⏱ Set delay", f"p:udelay:{tg_id}")],
        [btn("🔄 Refresh", f"p:user:{tg_id}"), btn("👥 Users", "p:users:0"), btn("🏠 Panel", "p:home")],
    ]
    return text, kb(rows)


def links_view(page: int):
    links = db.list_links()
    total = len(links)
    pages = max(1, (total + LINKS_PER_PAGE - 1) // LINKS_PER_PAGE)
    page = max(0, min(int(page), pages - 1))
    chunk = links[page * LINKS_PER_PAGE:(page + 1) * LINKS_PER_PAGE]

    lines = [f"🔗 <b>Links</b> — page {page + 1}/{pages} · total <b>{total}</b>\n"]
    rows = []
    for l in chunk:
        st = "🟢" if l["enabled"] else "🔴"
        dtxt = f" · ⏱{l['delay']}s" if l.get("delay") is not None else ""
        label = f"{st} {l['code']} · {l['owner_tg_id']} · 👁{l['visits']} 📸{l['captures']}{dtxt}"
        rows.append([btn(label[:64], f"p:link:{l['code']}")])

    nav = []
    if page > 0:
        nav.append(btn("⬅️ Prev", f"p:links:{page - 1}"))
    nav.append(btn("🏠 Panel", "p:home"))
    if page < pages - 1:
        nav.append(btn("Next ➡️", f"p:links:{page + 1}"))
    rows.append(nav)
    return "\n".join(lines), kb(rows)


def link_view(code: str):
    l = db.get_link(code)
    if not l:
        return ("Link not found.", kb([[btn("🔗 Links", "p:links:0"), btn("🏠 Panel", "p:home")]]))
    owner = l.get("owner_tg_id") or "—"
    owner_u = db.get_user(owner) if owner != "—" else None
    d = l.get("delay")
    d_txt = f"{d}s (custom)" if d is not None else f"{db.get_int_setting('default_delay')}s (default)"
    eff = db.effective_delay(l, owner_u)
    text = (
        f"🔗 <b>Link <code>{_esc(code)}</code></b>\n\n"
        f"URL: <code>{_esc(url_of(code))}</code>\n"
        f"👤 Owner: <code>{_esc(owner)}</code>\n"
        f"Status: <b>{'🟢 active' if l['enabled'] else '🔴 disabled'}</b>\n"
        f"👁 Visits: <b>{l['visits']}</b>  ·  📸 Captures: <b>{l['captures']}</b>\n"
        f"⏱ Delay: <b>{d_txt}</b> (effective {eff}s)\n"
        f"🕒 Created: {_esc(l.get('created_at') or '—')}"
    )
    rows = [
        [btn("🔴 Disable" if l["enabled"] else "🟢 Enable", f"p:ltoggle:{code}"),
         btn("🗑 Delete", f"p:ldel:{code}")],
        [btn("⏱ Set delay", f"p:ldelay:{code}"), btn("🔄 Refresh", f"p:link:{code}")],
        [btn("👤 Owner card", f"p:user:{owner}") if owner != "—" else btn("🔗 Links", "p:links:0"),
         btn("🏠 Panel", "p:home")],
    ]
    return text, kb(rows)


def coins_view():
    cost = db.get_int_setting("link_cost")
    text = (
        "💰 <b>Coins settings</b>\n\n"
        f"• Extra link cost (after free daily quota): <b>{cost}</b> coins\n"
        "• Users earn coins from 🎁 Daily bonus, and you can add/remove coins in any user card.\n"
    )
    rows = [
        [btn("✏️ Set link cost", "p:set:link_cost"), btn("👥 Users", "p:users:0")],
        [btn("🏠 Panel", "p:home")],
    ]
    return text, kb(rows)


def bonus_view():
    amt = db.get_int_setting("daily_bonus")
    text = (
        "🎁 <b>Daily bonus</b>\n\n"
        f"• Amount per claim: <b>{amt}</b> coins (Premium users get 2×)\n"
        "• Each user can claim once per day (UTC).\n"
    )
    rows = [
        [btn("✏️ Set amount", "p:set:daily_bonus"), btn("🎁 Grant to ALL users", "p:bonusgrant")],
        [btn("🏠 Panel", "p:home")],
    ]
    return text, kb(rows)


def bonus_confirm_view():
    amt = db.get_int_setting("daily_bonus")
    text = (
        "🎁 <b>Grant bonus to all users?</b>\n\n"
        f"Every registered user will receive <b>+{amt}</b> coins right now.\n"
        "This does not reset anyone's daily claim."
    )
    rows = [[btn("✅ Yes, grant", "p:bonusgrant2"), btn("❌ Cancel", "p:bonusmenu")]]
    return text, kb(rows)


def delay_view():
    d = db.get_int_setting("default_delay")
    text = (
        "⏱ <b>Capture delay</b>\n\n"
        f"• Default: <b>{d}s</b> after the target taps Allow, before recording starts.\n"
        "• Per-user: open a user card → ⏱ Set delay\n"
        "• Per-link: open a link card → ⏱ Set delay\n"
        "• Priority: link delay → user delay → default."
    )
    rows = [
        [btn("✏️ Set default", "p:set:default_delay"), btn("🏠 Panel", "p:home")],
    ]
    return text, kb(rows)


def settings_view():
    items = [
        ("free_links_per_day", "🆓 Free links / day"),
        ("link_cost", "💰 Extra link cost"),
        ("daily_bonus", "🎁 Daily bonus"),
        ("default_delay", "⏱ Default delay (s)"),
        ("max_capture_seconds", "📹 Max capture (s)"),
    ]
    lines = ["⚙️ <b>Settings</b>\n"]
    rows = []
    for k, label in items:
        lines.append(f"• {label}: <b>{db.get_int_setting(k)}</b>")
        rows.append([btn(f"✏️ {label}", f"p:set:{k}")])
    rows.append([btn("🏠 Panel", "p:home")])
    return "\n".join(lines), kb(rows)


# ---------------- callback dispatcher ----------------

@router.callback_query(F.data.startswith("p:"))
async def on_panel_cb(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        await c.answer("⛔ Admin only.", show_alert=True)
        return

    parts = c.data.split(":")
    act = parts[1] if len(parts) > 1 else "home"

    if act == "home":
        await state.clear()
        text, markup = home_view()
        await _edit(c, text, markup)
        await c.answer("Refreshed")
        return

    if act == "users":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        text, markup = users_view(page)
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "user":
        tg_id = parts[2]
        text, markup = user_view(tg_id)
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "ban":
        tg_id = parts[2]
        u = db.get_user(tg_id)
        newval = 0 if (u and u.get("banned")) else 1
        db.set_banned(tg_id, newval)
        text, markup = user_view(tg_id)
        await _edit(c, text, markup)
        await c.answer("🚫 Banned" if newval else "✅ Unbanned")
        return

    if act == "prem":
        tg_id = parts[2]
        u = db.get_user(tg_id)
        newval = 0 if (u and u.get("premium")) else 1
        db.set_premium(tg_id, newval)
        text, markup = user_view(tg_id)
        await _edit(c, text, markup)
        await c.answer("⚡ Premium on" if newval else "Premium off")
        return

    if act == "coinsq":
        tg_id, delta = parts[2], int(parts[3])
        bal = db.add_coins(tg_id, delta)
        text, markup = user_view(tg_id)
        await _edit(c, text, markup)
        await c.answer(f"💰 Balance: {bal}")
        return

    if act == "coins":
        tg_id = parts[2]
        await state.set_state(AdminSG.coins)
        await state.set_data({"tg_id": tg_id})
        await c.message.answer(
            f"✏️ <b>Set coins for {_esc(tg_id)}</b>\n\n"
            f"Current balance: <b>{db.get_coins(tg_id)}</b>\n\n"
            "Send a number:\n"
            "• <code>100</code> → set balance to 100\n"
            "• <code>+50</code> → add 50\n"
            "• <code>-20</code> → remove 20\n\n"
            "Send /cancel to abort."
        )
        await c.answer()
        return

    if act == "newlink":
        tg_id = parts[2]
        code = db.create_link(tg_id)
        url = url_of(code)
        await c.message.answer(
            f"🔗 <b>Link created for <code>{_esc(tg_id)}</code></b>\n\n<code>{_esc(url)}</code>",
            disable_web_page_preview=True,
        )
        await c.answer("Link created")
        return

    if act == "udelay":
        tg_id = parts[2]
        u = db.get_user(tg_id) or {}
        cur = u.get("delay")
        await state.set_state(AdminSG.delay_user)
        await state.set_data({"tg_id": tg_id})
        await c.message.answer(
            f"⏱ <b>Delay for user {_esc(tg_id)}</b>\n\n"
            f"Current: <b>{f'{cur}s (custom)' if cur is not None else 'default'}</b>\n\n"
            "Send seconds (0–120), or send <code>default</code> to use the global default.\n"
            "Send /cancel to abort."
        )
        await c.answer()
        return

    if act == "links":
        page = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        text, markup = links_view(page)
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "link":
        code = parts[2]
        text, markup = link_view(code)
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "ltoggle":
        code = parts[2]
        db.toggle_link(code)
        text, markup = link_view(code)
        await _edit(c, text, markup)
        await c.answer("Toggled")
        return

    if act == "ldel":
        code = parts[2]
        db.delete_link(code)
        text, markup = links_view(0)
        await _edit(c, text, markup)
        await c.answer("Deleted")
        return

    if act == "ldelay":
        code = parts[2]
        l = db.get_link(code) or {}
        cur = l.get("delay")
        await state.set_state(AdminSG.delay_link)
        await state.set_data({"code": code})
        await c.message.answer(
            f"⏱ <b>Delay for link <code>{_esc(code)}</code></b>\n\n"
            f"Current: <b>{f'{cur}s (custom)' if cur is not None else 'default'}</b>\n\n"
            "Send seconds (0–120), or send <code>default</code> to use the user/global default.\n"
            "Send /cancel to abort."
        )
        await c.answer()
        return

    if act == "coinsmenu":
        text, markup = coins_view()
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "bonusmenu":
        text, markup = bonus_view()
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "bonusgrant":
        text, markup = bonus_confirm_view()
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "bonusgrant2":
        amt = db.get_int_setting("daily_bonus")
        n = db.grant_bonus_all(amt)
        text, markup = bonus_view()
        await _edit(c, f"✅ Granted <b>+{amt}</b> coins to <b>{n}</b> users.\n\n" + text, markup)
        await c.answer()
        return

    if act == "delaymenu":
        text, markup = delay_view()
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "settings":
        text, markup = settings_view()
        await _edit(c, text, markup)
        await c.answer()
        return

    if act == "set":
        key = parts[2]
        if key not in SETTING_RULES:
            await c.answer("Unknown setting", show_alert=True)
            return
        await state.set_state(AdminSG.setting)
        await state.set_data({"key": key})
        await c.message.answer(
            f"{SETTING_PROMPTS[key]}\n\nCurrent value: <b>{db.get_int_setting(key)}</b>\n"
            "Send /cancel to abort."
        )
        await c.answer()
        return

    if act == "find":
        await state.set_state(AdminSG.find)
        await c.message.answer(
            "🔍 Send the Telegram ID or @username to look up.\nSend /cancel to abort."
        )
        await c.answer()
        return

    if act == "broadcast":
        await state.set_state(AdminSG.broadcast)
        await c.message.answer(
            "📣 <b>Broadcast</b>\n\nSend the message text now (HTML allowed). "
            "It will be sent to every user who has started the bot.\nSend /cancel to abort."
        )
        await c.answer()
        return

    await c.answer("Unknown action", show_alert=True)


# ---------------- FSM text input ----------------

@router.message(Command("cancel"))
async def cmd_cancel(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    await state.clear()
    text, markup = home_view()
    await m.answer("Cancelled.\n\n" + text, reply_markup=markup)


@router.message(StateFilter(AdminSG.coins))
async def st_coins(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    tg_id = data.get("tg_id")
    raw = (m.text or "").strip().replace(",", "").replace(" ", "")
    if not re.fullmatch(r"[+-]?\d+", raw):
        await m.answer("Send a number like <code>100</code>, <code>+50</code> or <code>-20</code> (/cancel to abort).")
        return
    if raw[0] in "+-":
        bal = db.add_coins(tg_id, int(raw))
    else:
        bal = db.set_coins(tg_id, int(raw))
    await state.clear()
    text, markup = user_view(tg_id)
    await m.answer(f"💰 Balance for <code>{_esc(tg_id)}</code>: <b>{bal}</b>\n\n" + text, reply_markup=markup)


@router.message(StateFilter(AdminSG.delay_user))
async def st_delay_user(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    tg_id = data.get("tg_id")
    raw = (m.text or "").strip().lower()
    if raw in ("default", "-", "reset", "none"):
        db.set_user_delay(tg_id, None)
        msg = "Reset to global default."
    else:
        if not re.fullmatch(r"\d+", raw) or not (0 <= int(raw) <= 120):
            await m.answer("Send seconds from 0 to 120, or <code>default</code> (/cancel to abort).")
            return
        db.set_user_delay(tg_id, int(raw))
        msg = f"Delay set to {int(raw)}s."
    await state.clear()
    text, markup = user_view(tg_id)
    await m.answer(f"⏱ {msg}\n\n" + text, reply_markup=markup)


@router.message(StateFilter(AdminSG.delay_link))
async def st_delay_link(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    code = data.get("code")
    raw = (m.text or "").strip().lower()
    if raw in ("default", "-", "reset", "none"):
        db.set_link_delay(code, None)
        msg = "Reset to user/global default."
    else:
        if not re.fullmatch(r"\d+", raw) or not (0 <= int(raw) <= 120):
            await m.answer("Send seconds from 0 to 120, or <code>default</code> (/cancel to abort).")
            return
        db.set_link_delay(code, int(raw))
        msg = f"Delay set to {int(raw)}s."
    await state.clear()
    text, markup = link_view(code)
    await m.answer(f"⏱ {msg}\n\n" + text, reply_markup=markup)


@router.message(StateFilter(AdminSG.setting))
async def st_setting(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    data = await state.get_data()
    key = data.get("key")
    raw = (m.text or "").strip()
    if not re.fullmatch(r"-?\d+", raw):
        await m.answer("Send a whole number (/cancel to abort).")
        return
    val = int(raw)
    lo, hi = SETTING_RULES[key]
    if not (lo <= val <= hi):
        await m.answer(f"Value must be between {lo} and {hi}. Try again (/cancel to abort).")
        return
    db.set_setting(key, val)
    await state.clear()
    text, markup = settings_view()
    await m.answer(f"✅ <b>{_esc(key)}</b> set to <b>{val}</b>\n\n" + text, reply_markup=markup)


@router.message(StateFilter(AdminSG.broadcast))
async def st_broadcast(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    text = m.text or m.caption or ""
    if not text.strip():
        await m.answer("Send text to broadcast (/cancel to abort).")
        return
    await state.clear()
    users = db.list_users(limit=10000)
    ok = fail = 0
    for u in users:
        try:
            await m.bot.send_message(int(u["tg_id"]), text)
            ok += 1
        except Exception:
            fail += 1
        await asyncio.sleep(0.04)
    await m.answer(f"📣 Broadcast finished: <b>{ok}</b> sent, <b>{fail}</b> failed.")


@router.message(StateFilter(AdminSG.find))
async def st_find(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    u = db.find_user(m.text or "")
    if not u:
        await m.answer("User not found. Send another ID / @username, or /cancel.")
        return
    await state.clear()
    text, markup = user_view(u["tg_id"])
    await m.answer(text, reply_markup=markup)
