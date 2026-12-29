# Bot da UCS League - Discord
# Requisitos: Python 3.10+ e discord.py 2.x
# Instalar: python -m pip install -U discord.py
#
# Configure a variável de ambiente DISCORD_TOKEN com o token do seu bot.
# Windows (PowerShell): $env:DISCORD_TOKEN="SEU_TOKEN"
# Linux/macOS: export DISCORD_TOKEN="SEU_TOKEN"
# Depois execute: python ucs_bot.py

import os
import sqlite3
import discord
from discord import app_commands
from discord.ext import commands

DB_FILE = "ucs_league.db"
TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)


def database():
    return sqlite3.connect(DB_FILE)


def setup_database():
    with database() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS free_agents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player TEXT NOT NULL,
                position TEXT NOT NULL,
                former_team TEXT NOT NULL,
                details TEXT,
                created_by TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS league_bans (
                user_id INTEGER PRIMARY KEY,
                username TEXT NOT NULL,
                reason TEXT,
                banned_by TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def admin_only():
    return app_commands.checks.has_permissions(administrator=True)


@bot.event
async def on_ready():
    setup_database()
    try:
        synced = await bot.tree.sync()
        print(f"Comandos sincronizados: {len(synced)}")
    except Exception as error:
        print(f"Erro ao sincronizar comandos: {error}")
    print(f"Bot conectado como {bot.user}")


@bot.tree.command(name="freeagency", description="Publica um jogador na Free Agency da UCS League.")
@app_commands.describe(
    jogador="Nome do jogador",
    posicao="Posição em campo",
    ultimo_time="Último time do jogador",
    detalhes="Informações extras (opcional)"
)
@admin_only()
async def freeagency(
    interaction: discord.Interaction,
    jogador: str,
    posicao: str,
    ultimo_time: str,
    detalhes: str = "Sem informações adicionais."
):
    with database() as con:
        con.execute(
            "INSERT INTO free_agents (player, position, former_team, details, created_by) VALUES (?, ?, ?, ?, ?)",
            (jogador, posicao, ultimo_time, detalhes, str(interaction.user))
        )

    embed = discord.Embed(
        title="UCS LEAGUE | FREE AGENCY",
        description=f"**{jogador}** está oficialmente livre no mercado.",
        color=discord.Color.dark_blue()
    )
    embed.add_field(name="Posição", value=posicao, inline=True)
    embed.add_field(name="Último clube", value=ultimo_time, inline=True)
    embed.add_field(name="Informações", value=detalhes, inline=False)
    embed.set_footer(text=f"UCS League • Publicado por {interaction.user.display_name}")
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="lista_freeagency", description="Mostra os jogadores disponíveis na Free Agency.")
async def lista_freeagency(interaction: discord.Interaction):
    with database() as con:
        rows = con.execute(
            "SELECT player, position, former_team FROM free_agents ORDER BY created_at DESC LIMIT 20"
        ).fetchall()

    if not rows:
        await interaction.response.send_message("Não há jogadores cadastrados na Free Agency.")
        return

    embed = discord.Embed(title="UCS LEAGUE | JOGADORES LIVRES", color=discord.Color.dark_blue())
    for player, position, former_team in rows:
        embed.add_field(
            name=player,
            value=f"**Posição:** {position}\n**Último clube:** {former_team}",
            inline=False
        )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="banir", description="Bane um jogador do servidor e registra o motivo.")
@app_commands.describe(jogador="Membro que será banido", motivo="Motivo do banimento")
@admin_only()
async def banir(
    interaction: discord.Interaction,
    jogador: discord.Member,
    motivo: str
):
    if jogador.id == interaction.user.id:
        await interaction.response.send_message("Você não pode banir a si mesmo.", ephemeral=True)
        return
    if jogador.top_role >= interaction.user.top_role and interaction.guild.owner_id != interaction.user.id:
        await interaction.response.send_message(
            "Você não pode banir alguém com cargo igual ou superior ao seu.",
            ephemeral=True
        )
        return

    try:
        await jogador.ban(reason=f"UCS League: {motivo}", delete_message_days=0)
    except discord.Forbidden:
        await interaction.response.send_message(
            "Não tenho permissão para banir esse membro. Confira meu cargo e minhas permissões.",
            ephemeral=True
        )
        return

    with database() as con:
        con.execute(
            "INSERT OR REPLACE INTO league_bans (user_id, username, reason, banned_by) VALUES (?, ?, ?, ?)",
            (jogador.id, str(jogador), motivo, str(interaction.user))
        )

    embed = discord.Embed(title="UCS LEAGUE | JOGADOR BANIDO", color=discord.Color.red())
    embed.add_field(name="Jogador", value=f"{jogador} (`{jogador.id}`)", inline=False)
    embed.add_field(name="Motivo", value=motivo, inline=False)
    embed.add_field(name="Responsável", value=interaction.user.mention, inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="desbanir", description="Retira o banimento de um jogador pelo ID do Discord.")
@app_commands.describe(usuario_id="ID numérico da conta no Discord", motivo="Motivo do desbanimento")
@admin_only()
async def desbanir(interaction: discord.Interaction, usuario_id: str, motivo: str = "Não informado"):
    if not usuario_id.isdigit():
        await interaction.response.send_message("Informe um ID numérico válido.", ephemeral=True)
        return

    try:
        user = await bot.fetch_user(int(usuario_id))
        await interaction.guild.unban(user, reason=f"UCS League: {motivo}")
    except discord.NotFound:
        await interaction.response.send_message("Esse usuário não está banido neste servidor.", ephemeral=True)
        return
    except discord.Forbidden:
        await interaction.response.send_message(
            "Não tenho permissão para desbanir. Confira minhas permissões.",
            ephemeral=True
        )
        return

    with database() as con:
        con.execute("DELETE FROM league_bans WHERE user_id = ?", (int(usuario_id),))

    embed = discord.Embed(title="UCS LEAGUE | BANIMENTO REMOVIDO", color=discord.Color.green())
    embed.add_field(name="Jogador", value=f"{user} (`{usuario_id}`)", inline=False)
    embed.add_field(name="Motivo", value=motivo, inline=False)
    embed.add_field(name="Responsável", value=interaction.user.mention, inline=False)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="banimentos", description="Consulta os banimentos registrados pela UCS League.")
@admin_only()
async def banimentos(interaction: discord.Interaction):
    with database() as con:
        rows = con.execute(
            "SELECT username, user_id, reason, banned_by FROM league_bans ORDER BY created_at DESC LIMIT 20"
        ).fetchall()

    if not rows:
        await interaction.response.send_message("Não há banimentos registrados.")
        return

    embed = discord.Embed(title="UCS LEAGUE | REGISTRO DE BANIMENTOS", color=discord.Color.orange())
    for username, user_id, reason, banned_by in rows:
        embed.add_field(
            name=f"{username} ({user_id})",
            value=f"**Motivo:** {reason}\n**Responsável:** {banned_by}",
            inline=False
        )
    await interaction.response.send_message(embed=embed, ephemeral=True)


@bot.tree.error
async def on_app_command_error(
    interaction: discord.Interaction,
    error: app_commands.AppCommandError
):
    if isinstance(error, app_commands.MissingPermissions):
        message = "Este comando é exclusivo para administradores."
    else:
        message = "Ocorreu um erro ao executar o comando. Confira as permissões do bot."
        print(f"Erro no comando: {error}")

    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


if not TOKEN:
    raise RuntimeError("Configure a variável de ambiente DISCORD_TOKEN antes de iniciar o bot.")

bot.run(TOKEN)
