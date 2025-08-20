# bot.py
import discord
from discord.ext import commands
from discord.ext import tasks
import asyncio
import json
import os
import logging

# ===== Logging (xem log trên Railway) =====
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("baodanh-bot")

# ===== Token từ ENV (KHÔNG hardcode) =====
TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError(
        "Thiếu biến môi trường DISCORD_TOKEN. "
        "Hãy vào Railway → Service → Variables và thêm DISCORD_TOKEN = <token của bot>"
    )

EMOJI_DEFAULT_ID = 1057792555909140530

# Marker nhận diện hộp báo danh (chỉ xóa message có marker này)
BOX_MARKER = "[BOX_BAODANH]"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(BASE_DIR, "baodanh_data.json")
CONFIG_FILE = os.path.join(BASE_DIR, "baodanh_config.json")

# ===== Intents =====
intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.reactions = True
# Không cần message_content trừ khi bạn đọc nội dung tin nhắn

bot = commands.Bot(command_prefix="!", intents=intents)

# ===== Helpers: IO JSON an toàn =====
def _safe_load_json(path, default):
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception as e:
        logger.exception("Lỗi đọc %s: %s", path, e)
    return default

def _safe_save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.exception("Lỗi ghi %s: %s", path, e)

# ===== Load dữ liệu =====
baodanh_data = _safe_load_json(DATA_FILE, {})
config = _safe_load_json(CONFIG_FILE, {})

# ===== Quyền =====
def co_quyen_xac_nhan(member: discord.Member, guild_id: str):
    if member is None:
        return False
    if member.guild_permissions.administrator:
        return True
    return any(r.id in config.get(guild_id, {}).get("roles_xac_nhan", []) for r in member.roles)

def la_admin(member: discord.Member):
    return member.guild_permissions.administrator if member else False

# ===== Slash Commands =====
@bot.tree.command(name="sync_commands", description="Đồng bộ lại lệnh slash")
async def sync_commands(interaction: discord.Interaction):
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền thực hiện lệnh này.", ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    synced = await bot.tree.sync()
    await interaction.followup.send(f"✅ Slash commands đã được đồng bộ ({len(synced)} lệnh).")

@bot.tree.command(name="set_emoji_xac_nhan", description="Đặt emoji dùng để xác nhận")
async def set_emoji_xac_nhan(interaction: discord.Interaction, emoji_id: str):
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        return
    guild_id = str(interaction.guild.id)
    config.setdefault(guild_id, {})["emoji_xac_nhan"] = int(emoji_id)
    _safe_save_json(CONFIG_FILE, config)
    await interaction.response.send_message(f"✅ Đã đặt emoji ID `{emoji_id}`", ephemeral=True)

@bot.tree.command(name="set_role_clan", description="Đặt role Clan để cấp khi xác nhận")
async def set_role_clan(interaction: discord.Interaction, role: discord.Role):
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        return
    guild_id = str(interaction.guild.id)
    config.setdefault(guild_id, {})["role_clan"] = role.id
    _safe_save_json(CONFIG_FILE, config)
    await interaction.response.send_message(f"✅ Đã đặt role Clan: {role.mention}", ephemeral=True)

@bot.tree.command(name="set_role_quyen_xac_nhan", description="Thêm một role có quyền xác nhận báo danh (chỉ Admin)")
async def set_role_quyen_xac_nhan(interaction: discord.Interaction, role: discord.Role):
    if not la_admin(interaction.user):
        await interaction.response.send_message("❌ Chỉ Admin mới được cấp quyền.", ephemeral=True)
        return
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        return
    guild_id = str(interaction.guild.id)
    config.setdefault(guild_id, {}).setdefault("roles_xac_nhan", [])
    if role.id not in config[guild_id]["roles_xac_nhan"]:
        config[guild_id]["roles_xac_nhan"].append(role.id)
    _safe_save_json(CONFIG_FILE, config)
    await interaction.response.send_message(f"✅ Đã thêm {role.mention} vào danh sách quyền.", ephemeral=True)

@bot.tree.command(name="xoa_role_quyen_xac_nhan", description="Xoá role khỏi danh sách roles có quyền xác nhận (chỉ Admin)")
async def xoa_role_quyen_xac_nhan(interaction: discord.Interaction, role: discord.Role):
    if not la_admin(interaction.user):
        await interaction.response.send_message("❌ Chỉ Admin mới được xoá quyền.", ephemeral=True)
        return
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        return
    guild_id = str(interaction.guild.id)
    if role.id in config.get(guild_id, {}).get("roles_xac_nhan", []):
        config[guild_id]["roles_xac_nhan"].remove(role.id)
        _safe_save_json(CONFIG_FILE, config)
        await interaction.response.send_message(f"✅ Đã xoá {role.mention} khỏi quyền xác nhận.", ephemeral=True)
    else:
        await interaction.response.send_message("❌ Role này không nằm trong danh sách quyền.", ephemeral=True)

@bot.tree.command(name="xoa_baodanh", description="Xoá báo danh của một người (còn trong server)")
async def xoa_baodanh(interaction: discord.Interaction, user: discord.User):
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        return
    guild_id = str(interaction.guild.id)
    user_id = str(user.id)
    if user_id not in baodanh_data:
        await interaction.response.send_message("❌ Người này chưa báo danh.", ephemeral=True)
        return
    try:
        public_channel = bot.get_channel(config[guild_id]["public_channel"])
        msg = await public_channel.fetch_message(baodanh_data[user_id]["message_id"])
        await msg.delete()
    except Exception:
        pass
    try:
        mod_channel = bot.get_channel(config[guild_id]["mod_channel"])
        if mod_channel:
            async for m in mod_channel.history(limit=100):
                if f"**Tên:** {baodanh_data[user_id]['ten']}" in (m.content or ""):
                    await m.edit(content=m.content + "\n❌ Đã xoá")
                    break
    except Exception:
        pass
    if "role_clan" in config.get(guild_id, {}):
        clan_role = interaction.guild.get_role(config[guild_id]["role_clan"])
        user_member = interaction.guild.get_member(int(user_id))
        if clan_role and user_member:
            try:
                await user_member.remove_roles(clan_role)
            except Exception:
                pass
    del baodanh_data[user_id]
    _safe_save_json(DATA_FILE, baodanh_data)
    await interaction.response.send_message(f"✅ Đã xoá báo danh của {user.mention}", ephemeral=True)

# Xoá báo danh theo USER ID (kể cả đã rời server)
@bot.tree.command(name="xoa_baodanh_id", description="Xoá báo danh theo USER ID (dùng được kể cả khi user đã rời server)")
async def xoa_baodanh_id(interaction: discord.Interaction, user_id: str):
    if not co_quyen_xac_nhan(interaction.user, str(interaction.guild.id)):
        await interaction.response.send_message("❌ Bạn không có quyền.", ephemeral=True)
        return
    if not user_id.isdigit():
        await interaction.response.send_message("❌ USER ID phải là số.", ephemeral=True)
        return
    guild_id = str(interaction.guild.id)
    if user_id not in baodanh_data:
        await interaction.response.send_message("❌ USER ID này chưa báo danh.", ephemeral=True)
        return

    try:
        if "public_channel" in config.get(guild_id, {}):
            public_channel = bot.get_channel(config[guild_id]["public_channel"])
            if public_channel:
                msg = await public_channel.fetch_message(baodanh_data[user_id]["message_id"])
                await msg.delete()
    except Exception:
        pass

    try:
        if "mod_channel" in config.get(guild_id, {}):
            mod_channel = bot.get_channel(config[guild_id]["mod_channel"])
            if mod_channel:
                async for m in mod_channel.history(limit=200):
                    if f"**Tên:** {baodanh_data[user_id]['ten']}" in (m.content or ""):
                        await m.edit(content=m.content + "\n❌ Đã xoá (user đã rời server / xoá theo ID)")
                        break
    except Exception:
        pass

    del baodanh_data[user_id]
    _safe_save_json(DATA_FILE, baodanh_data)
    await interaction.response.send_message(f"✅ Đã xoá báo danh của USER ID `{user_id}`.", ephemeral=True)

@bot.tree.command(name="so_luong_baodanh", description="Đếm số người đã báo danh")
async def so_luong_baodanh(interaction: discord.Interaction):
    so_luong = len(baodanh_data)
    danh_sach = []
    for user_id in baodanh_data.keys():
        user = interaction.guild.get_member(int(user_id))
        if user:
            danh_sach.append(user.name)  # tên gốc (vd: ryl_keyc6554)
        else:
            danh_sach.append(f"ID:{user_id}")  # fallback nếu user rời server
    danh_sach_text = ", ".join(danh_sach) if danh_sach else "Chưa có ai báo danh."
    await interaction.response.send_message(
        f"📋 Có **{so_luong}** người đã báo danh.\n\n**Danh sách:** {danh_sach_text}",
        ephemeral=True
    )

@bot.tree.command(name="huong_dan", description="Xem hướng dẫn sử dụng bot báo danh (chỉ dành cho BQT)")
async def huong_dan(interaction: discord.Interaction):
    member = interaction.user
    guild_id = str(interaction.guild.id)
    if not co_quyen_xac_nhan(member, guild_id):
        await interaction.response.send_message("❌ Bạn không có quyền xem hướng dẫn bot báo danh.", ephemeral=True)
        return
    huong_dan_text = (
        "**📘 HƯỚNG DẪN SỬ DỤNG BOT BÁO DANH**\n"
        "🔧 Lệnh dành cho người có quyền xác nhận:\n\n"
        "**/set_emoji_xac_nhan [emoji_id]** – Đặt emoji xác nhận.\n"
        "**/set_role_clan [role]** – Đặt role khi xác nhận.\n"
        "**/set_role_quyen_xac_nhan [role]** – Thêm role có quyền xác nhận.\n"
        "**/xoa_role_quyen_xac_nhan [role]** – Gỡ role khỏi quyền xác nhận.\n"
        "**/xoa_baodanh [user]** – Xoá báo danh (khi còn trong server).\n"
        "**/xoa_baodanh_id [user_id]** – Xoá báo danh bằng USER ID (kể cả đã rời).\n"
        "**/so_luong_baodanh** – Đếm số người đã báo danh.\n"
        "**/sync_commands** – Đồng bộ lại lệnh.\n\n"
        "📌 **Lưu ý:**\n"
        "– Chỉ Tên và ID Game được công khai; các thông tin khác gửi vào kênh mod và **được giữ lại**.\n"
        "– BQT xác nhận bằng emoji đã đặt.\n"
    )
    await interaction.response.send_message(huong_dan_text, ephemeral=True)

# ===== LỆNH INFO NGƯỜI DÙNG =====
@bot.tree.command(name="thongtin", description="Xem thông tin và so sánh tuổi với người được tag (chỉ role Clan)")
async def thongtin(interaction: discord.Interaction, user: discord.User):
    guild_id = str(interaction.guild.id)
    user_id = str(user.id)
    author_id = str(interaction.user.id)

    if "role_clan" not in config.get(guild_id, {}):
        await interaction.response.send_message("❌ Chưa có role Clan được cấu hình.", ephemeral=True)
        return

    clan_role_id = config[guild_id]["role_clan"]
    author_member = interaction.guild.get_member(interaction.user.id)
    if not author_member or (clan_role_id not in [r.id for r in author_member.roles]):
        await interaction.response.send_message("❌ Bạn cần có role Clan để dùng lệnh này.", ephemeral=True)
        return

    if user_id not in baodanh_data:
        await interaction.response.send_message(f"❌ {user.mention} chưa báo danh.", ephemeral=False)
        return
    if author_id not in baodanh_data:
        await interaction.response.send_message("❌ Bạn chưa báo danh.", ephemeral=False)
        return

    data_target = baodanh_data[user_id]
    data_author = baodanh_data[author_id]
    ten = data_target["ten"]
    id_game = data_target["id_game"]
    nam_sinh_target = int(data_target["nam_sinh"])
    nam_sinh_author = int(data_author["nam_sinh"])

    if nam_sinh_target < nam_sinh_author:
        ket_luan = "👴 Họ **lớn tuổi hơn** bạn."
    elif nam_sinh_target > nam_sinh_author:
        ket_luan = "🧒 Họ **nhỏ tuổi hơn** bạn."
    else:
        ket_luan = "🔁 Hai người **bằng tuổi nhau**."

    await interaction.response.send_message(
        f"📋 **Thông tin của {user.mention}:**\n"
        f"• Tên: **{ten}**\n"
        f"• ID Game: **{id_game}**\n"
        f"{ket_luan}",
        ephemeral=False
    )

# ===== FORM BÁO DANH =====
class BaoDanhForm(discord.ui.Modal, title="Báo danh"):
    _thong_bao = discord.ui.TextInput(
        label="🔒 Thông báo",
        default="Mọi thông tin sẽ được BQT bảo mật (trừ Tên và ID Game).",
        style=discord.TextStyle.short,
        required=False,
        max_length=100
    )
    ten = discord.ui.TextInput(label="Tên", placeholder="Ví dụ: Nguyễn Văn A", max_length=50)
    nam_sinh = discord.ui.TextInput(label="Năm Sinh (4 chữ số)", placeholder="Ví dụ: 2004", max_length=4)
    id_game = discord.ui.TextInput(label="ID Game", placeholder="Nhập đúng ID Game của bạn", max_length=50)
    so_dien_thoai = discord.ui.TextInput(label="Số Điện Thoại (10 số)", placeholder="Ví dụ: 0987654321", max_length=10)

    async def on_submit(self, interaction: discord.Interaction):
        user_id = str(interaction.user.id)
        guild_id = str(interaction.guild.id)

        if not self.nam_sinh.value.isdigit() or len(self.nam_sinh.value) != 4:
            await interaction.response.send_message("❌ Năm sinh phải là **4 chữ số** (VD: 2003).", ephemeral=True)
            return
        if not self.so_dien_thoai.value.isdigit() or len(self.so_dien_thoai.value) != 10:
            await interaction.response.send_message("❌ Số điện thoại phải là **10 chữ số**.", ephemeral=True)
            return
        if user_id in baodanh_data:
            await interaction.response.send_message("❌ Bạn đã báo danh rồi.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        public_channel = bot.get_channel(config[guild_id]["public_channel"])
        msg = await public_channel.send(
            f"{interaction.user.mention} – **{self.ten.value}** – {self.id_game.value}"
        )

        baodanh_data[user_id] = {
            "ten": self.ten.value,
            "nam_sinh": self.nam_sinh.value,
            "id_game": self.id_game.value,
            "so_dien_thoai": self.so_dien_thoai.value,
            "message_id": msg.id
        }
        _safe_save_json(DATA_FILE, baodanh_data)

        await interaction.followup.send("✅ Báo danh thành công!", ephemeral=True)

        # GỬI LOG ĐẦY ĐỦ VÀ GIỮ LẠI Ở KÊNH MOD
        if "mod_channel" in config.get(guild_id, {}):
            mod_channel = bot.get_channel(config[guild_id]["mod_channel"])
            if mod_channel:
                await mod_channel.send(
                    f"📋 **Báo danh mới**\n"
                    f"**Tên:** {self.ten.value}\n"
                    f"**Năm sinh:** {self.nam_sinh.value}\n"
                    f"**ID game:** {self.id_game.value}\n"
                    f"**SĐT:** {self.so_dien_thoai.value}\n"
                    f"👤 Người gửi: {interaction.user.mention}\n"
                    f"---------------------------"
                )

class UpdateIDGameForm(discord.ui.Modal, title="🛠 Cập nhật ID Game"):
    id_game_moi = discord.ui.TextInput(label="ID Game mới", placeholder="Nhập ID Game mới...", max_length=50)

    async def on_submit(self, interaction: discord.Interaction):
        user_id = str(interaction.user.id)
        guild_id = str(interaction.guild.id)

        if user_id not in baodanh_data:
            await interaction.response.send_message("❌ Bạn chưa báo danh.", ephemeral=True)
            return

        baodanh_data[user_id]["id_game"] = self.id_game_moi.value
        _safe_save_json(DATA_FILE, baodanh_data)

        public_channel = bot.get_channel(config[guild_id]["public_channel"])
        try:
            msg = await public_channel.fetch_message(baodanh_data[user_id]["message_id"])
            content_cu = msg.content
            if "Đã Xác Minh" in content_cu:
                new_content = f"<@{user_id}> – **{baodanh_data[user_id]['ten']}** – {self.id_game_moi.value} – <:PUBG:1402706198863548536> Đã Xác Minh !"
            else:
                new_content = f"<@{user_id}> – **{baodanh_data[user_id]['ten']}** – {self.id_game_moi.value}"
            await msg.edit(content=new_content)
        except Exception:
            pass

        if "mod_channel" in config.get(guild_id, {}):
            mod_channel = bot.get_channel(config[guild_id]["mod_channel"])
            if mod_channel:
                async for m in mod_channel.history(limit=200):
                    if f"**Tên:** {baodanh_data[user_id]['ten']}" in (m.content or ""):
                        lines = m.content.split("\n")
                        for i, line in enumerate(lines):
                            if line.startswith("**ID game:**"):
                                lines[i] = f"**ID game:** {self.id_game_moi.value}"
                                break
                        new_content = "\n".join(lines)
                        await m.edit(content=new_content)
                        break

        await interaction.response.send_message("✅ ID Game của bạn đã được cập nhật thành công!", ephemeral=True)

# ===== VIEW NÚT =====
class BaoDanhButton(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="📋 Báo danh", style=discord.ButtonStyle.primary, custom_id="baodanh_nut")
    async def baodanh_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(BaoDanhForm())

    @discord.ui.button(label="🛠 Cập nhật ID Game", style=discord.ButtonStyle.secondary, custom_id="update_id_game_nut")
    async def update_id_game_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        user_id = str(interaction.user.id)
        if user_id not in baodanh_data:
            await interaction.response.send_message("❌ Bạn chưa báo danh nên không thể cập nhật ID Game.", ephemeral=True)
            return
        await interaction.response.send_modal(UpdateIDGameForm())

def lay_emoji_xac_nhan(guild_id: str):
    return config.get(guild_id, {}).get("emoji_xac_nhan", EMOJI_DEFAULT_ID)

# ===== XÁC NHẬN =====
@bot.event
async def on_raw_reaction_add(payload):
    guild_id = str(payload.guild_id)
    if payload.emoji.id != lay_emoji_xac_nhan(guild_id):
        return
    guild = bot.get_guild(payload.guild_id)
    member = guild.get_member(payload.user_id)
    if not co_quyen_xac_nhan(member, guild_id):
        return
    if "role_clan" not in config.get(guild_id, {}):
        return
    for uid, data in baodanh_data.items():
        if data.get("message_id") == payload.message_id:
            msg = await bot.get_channel(payload.channel_id).fetch_message(payload.message_id)
            await msg.edit(content=f"<@{uid}> – **{data['ten']}** – {data['id_game']} – <:PUBG:1402706198863548536> Đã Xác Minh !")
            clan_role = guild.get_role(config[guild_id]["role_clan"])
            user_member = guild.get_member(int(uid))
            if clan_role and user_member:
                await user_member.add_roles(clan_role, reason="Đã xác nhận báo danh")
            break

# ===== GỠ XÁC NHẬN =====
@bot.event
async def on_raw_reaction_remove(payload):
    guild_id = str(payload.guild_id)
    if payload.emoji.id != lay_emoji_xac_nhan(guild_id):
        return
    guild = bot.get_guild(payload.guild_id)
    member = guild.get_member(payload.user_id)
    if not co_quyen_xac_nhan(member, guild_id):
        return
    if "role_clan" not in config.get(guild_id, {}):
        return
    for uid, data in baodanh_data.items():
        if data.get("message_id") == payload.message_id:
            msg = await bot.get_channel(payload.channel_id).fetch_message(payload.message_id)
            await msg.edit(content=f"<@{uid}> – **{data['ten']}** – {data['id_game']}")
            clan_role = guild.get_role(config[guild_id]["role_clan"])
            user_member = guild.get_member(int(uid))
            if clan_role and user_member:
                await user_member.remove_roles(clan_role, reason="Bỏ xác nhận")
            break

# ===== Helper: Xóa hộp báo danh cũ (chỉ message có BOX_MARKER) =====
async def cleanup_old_box_and_pins(public_channel: discord.TextChannel, guild_id: str):
    ids_can_xoa = []
    if guild_id in config:
        if "last_box_msg_id" in config[guild_id]:
            ids_can_xoa.append(config[guild_id]["last_box_msg_id"])
        if "last_pinned_msg_id" in config[guild_id]:
            ids_can_xoa.append(config[guild_id]["last_pinned_msg_id"])
    for mid in set(ids_can_xoa):
        try:
            old = await public_channel.fetch_message(mid)
            if old.author == bot.user and old.content and BOX_MARKER in old.content:
                try:
                    if old.pinned:
                        await old.unpin()
                except Exception:
                    pass
                await old.delete()
        except Exception:
            pass
    # Dọn các thông báo ghim cũ (pins_add) nếu còn
    await delete_pin_notices(public_channel, limit=20)

# ===== Helper: Xóa thông báo ghim (pins_add) để khỏi thấy banner =====
async def delete_pin_notices(channel: discord.TextChannel, limit: int = 10):
    try:
        async for m in channel.history(limit=limit):
            if m.type == discord.MessageType.pins_add:
                try:
                    await m.delete()
                except Exception:
                    pass
    except Exception:
        pass

# ===== Helper: Gửi hộp mới + pin + xoá thông báo ghim ngay =====
async def send_new_box(public_channel: discord.TextChannel, guild_id: str, noi_dung: str):
    view = BaoDanhButton()
    msg = await public_channel.send(f"{BOX_MARKER} {noi_dung}", view=view)
    try:
        await msg.pin()
        await asyncio.sleep(0.5)  # đợi system message
        await delete_pin_notices(public_channel, limit=5)
    except Exception:
        pass

    config.setdefault(guild_id, {})
    config[guild_id]["last_box_msg_id"] = msg.id
    config[guild_id]["last_pinned_msg_id"] = msg.id
    _safe_save_json(CONFIG_FILE, config)

# ===== Task: Gửi hộp báo danh 6 tiếng/lần (xoá hộp cũ trước khi gửi mới) =====
@tasks.loop(hours=6)
async def gui_hop_bao_danh_dinh_ky():
    await bot.wait_until_ready()
    for guild in bot.guilds:
        guild_id = str(guild.id)
        public_channel = None
        if "public_channel" in config.get(guild_id, {}):
            public_channel = bot.get_channel(config[guild_id]["public_channel"])
        if not public_channel:
            continue
        await cleanup_old_box_and_pins(public_channel, guild_id)
        await send_new_box(public_channel, guild_id, "⏰ Hộp báo danh:\nNhấn nút dưới đây để báo danh:")

# ✅ TỰ XOÁ BÁO DANH KHI USER RỜI SERVER (kênh mod vẫn giữ log)
@bot.event
async def on_member_remove(member: discord.Member):
    guild_id = str(member.guild.id)
    user_id = str(member.id)

    if user_id not in baodanh_data:
        return

    # Xoá tin nhắn công khai nếu còn
    try:
        if "public_channel" in config.get(guild_id, {}):
            public_channel = bot.get_channel(config[guild_id]["public_channel"])
            if public_channel:
                msg_id = baodanh_data[user_id].get("message_id")
                if msg_id:
                    try:
                        msg = await public_channel.fetch_message(msg_id)
                        await msg.delete()
                    except Exception:
                        pass
    except Exception:
        pass

    # Ghi chú ở kênh mod (GIỮ LẠI)
    try:
        if "mod_channel" in config.get(guild_id, {}):
            mod_channel = bot.get_channel(config[guild_id]["mod_channel"])
            if mod_channel:
                async for m in mod_channel.history(limit=200):
                    if f"**Tên:** {baodanh_data[user_id]['ten']}" in (m.content or ""):
                        await m.edit(content=m.content + "\n🚪 User đã rời server → tự động xoá báo danh.")
                        break
    except Exception:
        pass

    # Xoá dữ liệu
    del baodanh_data[user_id]
    _safe_save_json(DATA_FILE, baodanh_data)

# ===== ON READY =====
@bot.event
async def on_ready():
    logger.info(f"✅ Bot đã đăng nhập: {bot.user}")
    bot.add_view(BaoDanhButton())

    for guild in bot.guilds:
        guild_id = str(guild.id)

        # Sync theo guild
        try:
            await bot.tree.sync(guild=guild)
            logger.info(f"✅ Slash commands đã sync tới: {guild.name}")
        except Exception as e:
            logger.exception("Lỗi sync slash cho %s: %s", guild.name, e)

        # Lấy kênh báo danh theo ID nếu đã lưu
        public_channel = None
        if "public_channel" in config.get(guild_id, {}):
            public_channel = bot.get_channel(config[guild_id]["public_channel"])

        # Nếu chưa có hoặc đã bị xoá → tạo mới
        if not public_channel:
            public_channel = discord.utils.get(guild.text_channels, name="báo-danh")
            if not public_channel:
                public_channel = await guild.create_text_channel("báo-danh")
            config.setdefault(guild_id, {})
            config[guild_id]["public_channel"] = public_channel.id

        # Ghi lại config nếu cần
        if "emoji_xac_nhan" not in config[guild_id]:
            config[guild_id]["emoji_xac_nhan"] = EMOJI_DEFAULT_ID
        _safe_save_json(CONFIG_FILE, config)

        # Tìm hộp báo danh đã có sẵn (chỉ message có BOX_MARKER)
        found_button = False
        async for message in public_channel.history(limit=50):
            if message.author == bot.user and (message.content or "") and BOX_MARKER in message.content:
                found_button = True
                config.setdefault(guild_id, {})
                config[guild_id]["last_box_msg_id"] = message.id
                config[guild_id]["last_pinned_msg_id"] = message.id if message.pinned else message.id
                _safe_save_json(CONFIG_FILE, config)
                break

        if not found_button:
            await cleanup_old_box_and_pins(public_channel, guild_id)
            await send_new_box(public_channel, guild_id, "Nhấn nút dưới đây để báo danh:")

        # Dọn thông báo ghim còn tồn tại (cũ & mới)
        await delete_pin_notices(public_channel, limit=30)

    if not gui_hop_bao_danh_dinh_ky.is_running():
        gui_hop_bao_danh_dinh_ky.start()

bot.run(TOKEN)
