import discord
from discord import app_commands
from discord.ext import commands


def _can_act(executor: discord.Member, target: discord.Member, bot: discord.Member) -> str | None:
    """Return an error string if the action is not permitted, else None."""
    if target == executor:
        return "You cannot perform this action on yourself."
    if target == executor.guild.owner:
        return "You cannot perform this action on the server owner."
    if executor != executor.guild.owner and executor.top_role <= target.top_role:
        return "You cannot perform this action on a member with an equal or higher role."
    if bot.top_role <= target.top_role:
        return "I cannot perform this action — my role is not high enough."
    return None


def _mod_embed(title: str, color: discord.Color, member: discord.Member,
               moderator: discord.Member, reason: str, **extra_fields: str) -> discord.Embed:
    embed = discord.Embed(title=title, color=color)
    embed.add_field(name="Member", value=f"{member.mention} (`{member.id}`)", inline=False)
    embed.add_field(name="Moderator", value=moderator.mention, inline=False)
    embed.add_field(name="Reason", value=reason, inline=False)
    for name, value in extra_fields.items():
        embed.add_field(name=name, value=value, inline=False)
    embed.set_footer(text=f"Member: {member}")
    return embed


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    # ------------------------------------------------------------------ ban --

    @app_commands.command(name="ban", description="Permanently ban a member from the server.")
    @app_commands.describe(
        member="The member to ban.",
        reason="Reason for the ban.",
        delete_days="Days of message history to delete (0–7).",
    )
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    async def ban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided.",
        delete_days: app_commands.Range[int, 0, 7] = 0,
    ) -> None:
        err = _can_act(interaction.user, member, interaction.guild.me)
        if err:
            return await interaction.response.send_message(err, ephemeral=True)

        await member.ban(reason=f"{reason} | Actioned by {interaction.user}", delete_message_days=delete_days)
        embed = _mod_embed("🔨 Member Banned", discord.Color.red(), member, interaction.user, reason)
        await interaction.response.send_message(embed=embed)

    # ----------------------------------------------------------------- kick --

    @app_commands.command(name="kick", description="Kick a member from the server.")
    @app_commands.describe(
        member="The member to kick.",
        reason="Reason for the kick.",
    )
    @app_commands.checks.has_permissions(kick_members=True)
    @app_commands.checks.bot_has_permissions(kick_members=True)
    async def kick(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided.",
    ) -> None:
        err = _can_act(interaction.user, member, interaction.guild.me)
        if err:
            return await interaction.response.send_message(err, ephemeral=True)

        await member.kick(reason=f"{reason} | Actioned by {interaction.user}")
        embed = _mod_embed("👢 Member Kicked", discord.Color.orange(), member, interaction.user, reason)
        await interaction.response.send_message(embed=embed)

    # --------------------------------------------------------------- softban --

    @app_commands.command(
        name="softban",
        description="Softban a member: ban then immediately unban to purge their recent messages.",
    )
    @app_commands.describe(
        member="The member to softban.",
        reason="Reason for the softban.",
        delete_days="Days of message history to delete (1–7, default 7).",
    )
    @app_commands.checks.has_permissions(ban_members=True)
    @app_commands.checks.bot_has_permissions(ban_members=True)
    async def softban(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        reason: str = "No reason provided.",
        delete_days: app_commands.Range[int, 1, 7] = 7,
    ) -> None:
        err = _can_act(interaction.user, member, interaction.guild.me)
        if err:
            return await interaction.response.send_message(err, ephemeral=True)

        audit_reason = f"{reason} | Softban by {interaction.user}"
        await member.ban(reason=audit_reason, delete_message_days=delete_days)
        await interaction.guild.unban(member, reason=f"Softban unban | {audit_reason}")

        embed = _mod_embed(
            "🧹 Member Softbanned",
            discord.Color.gold(),
            member,
            interaction.user,
            reason,
            **{"Messages Deleted": f"Last {delete_days} day(s)"},
        )
        await interaction.response.send_message(embed=embed)

    # ----------------------------------------------------------------- role --

    @app_commands.command(name="role", description="Add or remove a role from a member.")
    @app_commands.describe(
        member="The member whose roles will be modified.",
        role="The role to add or remove.",
        action="Whether to add or remove the role.",
    )
    @app_commands.choices(action=[
        app_commands.Choice(name="Add", value="add"),
        app_commands.Choice(name="Remove", value="remove"),
    ])
    @app_commands.checks.has_permissions(manage_roles=True)
    @app_commands.checks.bot_has_permissions(manage_roles=True)
    async def role(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        role: discord.Role,
        action: str = "add",
    ) -> None:
        if role >= interaction.guild.me.top_role:
            return await interaction.response.send_message(
                "I cannot assign that role — it is equal to or above my highest role.", ephemeral=True
            )
        if interaction.user != interaction.guild.owner and role >= interaction.user.top_role:
            return await interaction.response.send_message(
                "You cannot assign a role equal to or above your own highest role.", ephemeral=True
            )
        if role.is_default():
            return await interaction.response.send_message(
                "The @everyone role cannot be assigned.", ephemeral=True
            )

        audit = f"Role {action} by {interaction.user}"

        if action == "add":
            if role in member.roles:
                return await interaction.response.send_message(
                    f"{member.mention} already has {role.mention}.", ephemeral=True
                )
            await member.add_roles(role, reason=audit)
            title, color = "✅ Role Added", discord.Color.green()
        else:
            if role not in member.roles:
                return await interaction.response.send_message(
                    f"{member.mention} does not have {role.mention}.", ephemeral=True
                )
            await member.remove_roles(role, reason=audit)
            title, color = "❌ Role Removed", discord.Color.red()

        embed = discord.Embed(title=title, color=color)
        embed.add_field(name="Member", value=f"{member.mention} (`{member.id}`)", inline=False)
        embed.add_field(name="Role", value=role.mention, inline=False)
        embed.add_field(name="Moderator", value=interaction.user.mention, inline=False)
        await interaction.response.send_message(embed=embed)

    # --------------------------------------------------------- error handler --

    async def cog_app_command_error(
        self, interaction: discord.Interaction, error: app_commands.AppCommandError
    ) -> None:
        if isinstance(error, app_commands.MissingPermissions):
            msg = "You do not have the required permissions to run this command."
        elif isinstance(error, app_commands.BotMissingPermissions):
            msg = "I am missing the required permissions to perform this action."
        else:
            msg = f"An unexpected error occurred: {error}"

        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(Moderation(bot))
