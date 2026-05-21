import discord
from discord import app_commands
from discord.ext import commands
import json
import os
from datetime import datetime
from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS
import threading

load_dotenv()

# --- DATABASE LOGIC ---
def load_database():
    file_path = "commissions.json"
    if not os.path.exists(file_path):
        return []
    with open(file_path, "r") as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return []

def save_database(data):
    with open("commissions.json", "w") as f:
        json.dump(data, f, indent=4)
    with open("data.js", "w") as f:
        f.write(f"const commissionsDatabase = {json.dumps(data, indent=4)};")

# --- FLASK API FOR WEB INTERACTION ---
app = Flask(__name__)
CORS(app)

@app.route('/api/commissions', methods=['GET'])
def get_commissions():
    return jsonify(load_database())

@app.route('/api/commissions/<int:comm_id>', methods=['DELETE'])
def delete_commission_api(comm_id):
    data = load_database()
    new_data = [item for item in data if item["id"] != comm_id]
    if len(new_data) < len(data):
        save_database(new_data)
        return jsonify({"success": True})
    return jsonify({"success": False, "error": "Not found"}), 404

def run_flask():
    app.run(port=5000, debug=False, use_reloader=False)

# --- DISCORD BOT LOGIC ---
class CommissionHub(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        intents.members = True
        super().__init__(command_prefix=os.getenv("PREFIX", "!"), intents=intents)

    async def setup_hook(self):
        await self.tree.sync()
        print("⚡ Slash commands successfully synced globally.")

bot = CommissionHub()
STAFF_CHANNEL_ID = None

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user.name} | Systems operational.")
    print("--------------------------------------------------")
    save_database(load_database())

@bot.tree.command(name="request", description="Submit a detailed commission request")
@app_commands.describe(
    details="Project specification", 
    date="Target completion (YYYY-MM-DD)",
    category="Type of work (Art, Code, UI, Other)",
    priority="Urgency level (Low, Standard, High, URGENT)"
)
@app_commands.choices(category=[
    app_commands.Choice(name="🎨 Art", value="Art"),
    app_commands.Choice(name="💻 Code", value="Code"),
    app_commands.Choice(name="✨ UI/UX", value="UI"),
    app_commands.Choice(name="📦 Other", value="Other")
])
@app_commands.choices(priority=[
    app_commands.Choice(name="🟢 Low", value="Low"),
    app_commands.Choice(name="🟡 Standard", value="Standard"),
    app_commands.Choice(name="🟠 High", value="High"),
    app_commands.Choice(name="🔴 URGENT", value="URGENT")
])
async def request(interaction: discord.Interaction, details: str, date: str, category: str = "Other", priority: str = "Standard"):
    await interaction.response.defer(ephemeral=True)
    
    try:
        validated_date = datetime.strptime(date, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        await interaction.followup.send("❌ **Invalid date!** Use `YYYY-MM-DD`.", ephemeral=True)
        return

    data = load_database()
    new_request = {
        "id": len(data) + 1,
        "client": interaction.user.name,
        "client_id": str(interaction.user.id),
        "details": details,
        "date": validated_date,
        "category": category,
        "priority": priority,
        "status": "Pending",
        "progress": 0,
        "price": "TBD",
        "notes": ""
    }
    data.append(new_request)
    save_database(data)

    embed = discord.Embed(title="🔮 New Detailed Commission", color=discord.Color.from_rgb(157, 78, 221), timestamp=datetime.utcnow())
    embed.add_field(name="Client", value=interaction.user.mention, inline=True)
    embed.add_field(name="Deadline", value=f"📅 `{validated_date}`", inline=True)
    embed.add_field(name="Category", value=category, inline=True)
    embed.add_field(name="Priority", value=priority, inline=True)
    embed.add_field(name="Details", value=f"```text\n{details}\n```", inline=False)
    
    channel = discord.utils.get(interaction.guild.text_channels, name="📥・incoming-requests")
    if channel:
        await channel.send(embed=embed)

    await interaction.followup.send(f"✅ **Request Logged!** Commission #{new_request['id']} is in the queue.", ephemeral=True)

@bot.tree.command(name="edit-commission", description="Modify any aspect of a commission")
@app_commands.checks.has_role("🔮 Staff")
async def edit_commission(interaction: discord.Interaction, id: int, status: str = None, progress: int = None, price: str = None, notes: str = None):
    data = load_database()
    found = False
    for item in data:
        if item["id"] == id:
            if status: item["status"] = status
            if progress is not None: item["progress"] = max(0, min(100, progress))
            if price: item["price"] = price
            if notes: item["notes"] = notes
            found = True
            break
    
    if found:
        save_database(data)
        await interaction.response.send_message(f"✅ Commission #{id} updated.", ephemeral=True)
    else:
        await interaction.response.send_message(f"❌ Commission #{id} not found.", ephemeral=True)

if __name__ == "__main__":
    threading.Thread(target=run_flask, daemon=True).start()
    token = os.getenv("DISCORD_TOKEN")
    if token:
        bot.run(token)