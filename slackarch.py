#!/usr/bin/env python3
"""
Slack Archaeologist - Dig through your Slack history with AI-powered insights

An interactive CLI tool that excavates Slack channel conversations and uses
Claude AI to surface insights tailored to your role (engineer, PM, etc.).

Usage:
    slackarch                    # Interactive mode
    slackarch dig -c general     # Direct mode
    slackarch channels           # List available channels
    slackarch personas           # List available personas
"""

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import anthropic
import questionary
import yaml
from dotenv import load_dotenv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.theme import Theme
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

load_dotenv()

# Custom theme for consistent styling
custom_theme = Theme(
    {
        "info": "cyan",
        "warning": "yellow",
        "error": "red bold",
        "success": "green",
        "highlight": "magenta",
    }
)

console = Console(theme=custom_theme)

# Default config file location
DEFAULT_CONFIG_PATH = Path(__file__).parent / "personas.yaml"


def load_personas(config_path: Path = None) -> dict:
    """Load personas from YAML config file."""
    path = config_path or DEFAULT_CONFIG_PATH

    if not path.exists():
        console.print(f"[error]Config file not found: {path}[/error]")
        console.print("Create a personas.yaml file or specify one with --config")
        sys.exit(1)

    try:
        with open(path, "r") as f:
            personas = yaml.safe_load(f)

        # Validate structure
        for key, config in personas.items():
            if "name" not in config or "focus" not in config:
                console.print(
                    f"[error]Invalid persona '{key}': requires 'name' and 'focus' fields[/error]"
                )
                sys.exit(1)

        return personas
    except yaml.YAMLError as e:
        console.print(f"[error]Error parsing YAML config: {e}[/error]")
        sys.exit(1)


def get_slack_client() -> WebClient:
    """Initialize Slack client with bot token."""
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        console.print("[error]SLACK_BOT_TOKEN environment variable is required[/error]")
        console.print("Add it to your .env file: SLACK_BOT_TOKEN=xoxb-your-token")
        sys.exit(1)
    return WebClient(token=token)


def list_channels(client: WebClient) -> list[dict]:
    """List all channels the bot has access to."""
    channels = []
    cursor = None

    while True:
        try:
            result = client.conversations_list(
                cursor=cursor,
                limit=200,
                types="public_channel,private_channel",
            )
            for channel in result.get("channels", []):
                channels.append(
                    {
                        "id": channel["id"],
                        "name": channel["name"],
                        "is_private": channel.get("is_private", False),
                        "num_members": channel.get("num_members", 0),
                    }
                )
            cursor = result.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        except SlackApiError as e:
            console.print(f"[error]Error listing channels: {e}[/error]")
            break

    return channels


def resolve_channel(client: WebClient, channel_input: str) -> tuple[str, str]:
    """Resolve channel name or ID to (id, name)."""
    if channel_input.startswith(("C", "G")):
        try:
            result = client.conversations_info(channel=channel_input)
            return channel_input, result["channel"]["name"]
        except SlackApiError:
            pass

    channels = list_channels(client)
    for ch in channels:
        if ch["name"] == channel_input or ch["name"] == channel_input.lstrip("#"):
            return ch["id"], ch["name"]

    raise ValueError(
        f"Channel '{channel_input}' not found. Use 'slackarch channels' to see available channels."
    )


def get_user_name(client: WebClient, user_id: str, user_cache: dict) -> str:
    """Get user display name with caching."""
    if user_id in user_cache:
        return user_cache[user_id]
    try:
        result = client.users_info(user=user_id)
        name = result["user"].get("real_name") or result["user"].get("name", user_id)
        user_cache[user_id] = name
        return name
    except SlackApiError:
        user_cache[user_id] = user_id
        return user_id


def fetch_thread_replies(
    client: WebClient, channel_id: str, thread_ts: str, user_cache: dict
) -> list[dict]:
    """Fetch all replies in a thread."""
    replies = []
    cursor = None

    while True:
        try:
            result = client.conversations_replies(
                channel=channel_id, ts=thread_ts, cursor=cursor, limit=200
            )
            for msg in result.get("messages", [])[1:]:
                if msg.get("text"):
                    replies.append(
                        {
                            "user": get_user_name(
                                client, msg.get("user", "unknown"), user_cache
                            ),
                            "text": msg["text"],
                            "ts": msg["ts"],
                        }
                    )

            cursor = result.get("response_metadata", {}).get("next_cursor")
            if not cursor:
                break
        except SlackApiError:
            break

    return replies


def fetch_channel_history(client: WebClient, channel_id: str, days: int) -> list[dict]:
    """Fetch channel history for the last N days, including threads."""
    messages = []
    user_cache = {}
    oldest = (datetime.now() - timedelta(days=days)).timestamp()
    cursor = None

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        task = progress.add_task(
            f"Excavating messages from the last {days} days...", total=None
        )

        while True:
            try:
                result = client.conversations_history(
                    channel=channel_id, oldest=str(oldest), cursor=cursor, limit=200
                )

                for msg in result.get("messages", []):
                    if not msg.get("text"):
                        continue

                    message_data = {
                        "user": get_user_name(
                            client, msg.get("user", "unknown"), user_cache
                        ),
                        "text": msg["text"],
                        "ts": msg["ts"],
                        "date": datetime.fromtimestamp(float(msg["ts"])).strftime(
                            "%Y-%m-%d %H:%M"
                        ),
                        "replies": [],
                    }

                    if msg.get("reply_count", 0) > 0:
                        message_data["replies"] = fetch_thread_replies(
                            client, channel_id, msg["ts"], user_cache
                        )

                    messages.append(message_data)

                cursor = result.get("response_metadata", {}).get("next_cursor")
                if not cursor:
                    break

                progress.update(
                    task, description=f"Excavating... {len(messages)} messages found"
                )

            except SlackApiError as e:
                console.print(f"[error]Error fetching history: {e}[/error]")
                break

    return messages


def format_messages_for_llm(messages: list[dict]) -> str:
    """Format messages into text for the LLM."""
    lines = []
    for msg in messages:
        lines.append(f"[{msg['date']}] {msg['user']}: {msg['text']}")
        for reply in msg.get("replies", []):
            reply_date = datetime.fromtimestamp(float(reply["ts"])).strftime(
                "%Y-%m-%d %H:%M"
            )
            lines.append(f"  -> [{reply_date}] {reply['user']}: {reply['text']}")
    return "\n".join(lines)


def summarize_with_claude(
    messages: list[dict], days: int, persona_key: str, personas: dict
) -> str:
    """Send messages to Claude for role-specific summarization."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        console.print(
            "[error]ANTHROPIC_API_KEY environment variable is required[/error]"
        )
        console.print("Add it to your .env file: ANTHROPIC_API_KEY=sk-ant-your-key")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    formatted_messages = format_messages_for_llm(messages)

    max_chars = 150000
    if len(formatted_messages) > max_chars:
        console.print(
            f"[warning]Large history ({len(formatted_messages):,} chars), truncating...[/warning]"
        )
        formatted_messages = formatted_messages[:max_chars]

    persona = personas.get(
        persona_key, personas.get("general", list(personas.values())[0])
    )

    prompt = f"""You are analyzing Slack channel conversation history from the last {days} days.
The user viewing this is a {persona["name"]}.

{persona["focus"]}

Create a comprehensive summary organized by topics/themes most relevant to this role.

For each topic:
1. Give it a clear, descriptive title
2. Summarize the key points and discussions
3. Note any decisions made or action items
4. List the main participants

Also include:
- An executive summary at the top (2-3 sentences)
- Any recurring themes or ongoing discussions
- Items that may need attention or follow-up

Format as clean markdown.

--- CONVERSATION HISTORY ---
{formatted_messages}
--- END ---

Provide the summary:"""

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Analyzing with Claude...", total=None)

        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )

    return response.content[0].text


def save_summary(
    summary: str,
    output_path: str,
    channel_name: str,
    days: int,
    persona_key: str,
    personas: dict,
):
    """Save the summary to a markdown file."""
    persona = personas.get(
        persona_key, personas.get("general", list(personas.values())[0])
    )
    emoji = persona.get("emoji", "")
    header = f"""# Slack Archaeologist Report

**Channel:** #{channel_name}
**Period:** Last {days} days
**Perspective:** {emoji} {persona["name"]}
**Generated:** {datetime.now().strftime("%Y-%m-%d %H:%M")}

---

"""
    with open(output_path, "w") as f:
        f.write(header + summary)

    console.print(f"\n[success]Report saved to: {output_path}[/success]")


def display_channels(channels: list[dict]):
    """Display channels in a nice table."""
    table = Table(
        title="Available Channels", show_header=True, header_style="bold magenta"
    )
    table.add_column("Channel", style="cyan")
    table.add_column("ID", style="dim")
    table.add_column("Type", justify="center")
    table.add_column("Members", justify="right")

    for ch in sorted(channels, key=lambda x: x["name"]):
        ch_type = "Private" if ch["is_private"] else "Public"
        table.add_row(
            f"#{ch['name']}",
            ch["id"],
            ch_type,
            str(ch["num_members"]),
        )

    console.print(table)


def display_personas(personas: dict, config_path: Path):
    """Display available personas in a nice table."""
    table = Table(
        title="Available Personas", show_header=True, header_style="bold magenta"
    )
    table.add_column("Key", style="cyan")
    table.add_column("", justify="center", width=3)
    table.add_column("Name", style="green")
    table.add_column("Description")

    for key, config in personas.items():
        emoji = config.get("emoji", "")
        desc = config.get("description", "")[:50]
        table.add_row(key, emoji, config["name"], desc)

    console.print(table)
    console.print(f"\n[dim]Config file: {config_path}[/dim]")
    console.print(
        "[dim]Edit the YAML file to customize personas or add your own.[/dim]"
    )


LOGO = """
[bold magenta]
  ███████╗██╗      █████╗  ██████╗██╗  ██╗ █████╗ ██████╗  ██████╗██╗  ██╗
  ██╔════╝██║     ██╔══██╗██╔════╝██║ ██╔╝██╔══██╗██╔══██╗██╔════╝██║  ██║
  ███████╗██║     ███████║██║     █████╔╝ ███████║██████╔╝██║     ███████║
  ╚════██║██║     ██╔══██║██║     ██╔═██╗ ██╔══██║██╔══██╗██║     ██╔══██║
  ███████║███████╗██║  ██║╚██████╗██║  ██╗██║  ██║██║  ██║╚██████╗██║  ██║
  ╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
[/bold magenta]
              [dim]⛏️  Excavate insights from your Slack history  ⛏️[/dim]
"""


def show_banner():
    """Display the ASCII art banner."""
    console.print(LOGO)


def interactive_mode(config_path: Path = None):
    """Run the CLI in interactive mode."""
    show_banner()

    # Load personas
    personas = load_personas(config_path)

    # Check for required environment variables
    if not os.environ.get("SLACK_BOT_TOKEN"):
        console.print("[error]Missing SLACK_BOT_TOKEN in environment[/error]")
        console.print("Create a .env file with: SLACK_BOT_TOKEN=xoxb-your-token")
        return

    if not os.environ.get("ANTHROPIC_API_KEY"):
        console.print("[error]Missing ANTHROPIC_API_KEY in environment[/error]")
        console.print("Create a .env file with: ANTHROPIC_API_KEY=sk-ant-your-key")
        return

    client = get_slack_client()

    # Fetch channels for selection
    console.print("\n[info]Fetching available channels...[/info]")
    channels = list_channels(client)

    if not channels:
        console.print(
            "[error]No channels found. Make sure the bot is invited to channels.[/error]"
        )
        return

    # Build channel choices
    channel_choices = [
        questionary.Choice(
            title=f"{'[Private] ' if ch['is_private'] else ''}#{ch['name']} ({ch['num_members']} members)",
            value=ch,
        )
        for ch in sorted(channels, key=lambda x: x["name"])
    ]

    # Select channel
    selected_channel = questionary.select(
        "Which channel do you want to excavate?",
        choices=channel_choices,
        style=questionary.Style(
            [
                ("highlighted", "fg:magenta bold"),
                ("selected", "fg:green"),
            ]
        ),
    ).ask()

    if not selected_channel:
        return

    # Select time range
    days_choices = [
        questionary.Choice(title="Last 7 days", value=7),
        questionary.Choice(title="Last 14 days", value=14),
        questionary.Choice(title="Last 30 days", value=30),
        questionary.Choice(title="Last 60 days", value=60),
        questionary.Choice(title="Last 90 days", value=90),
        questionary.Choice(title="Custom", value="custom"),
    ]

    days_selection = questionary.select(
        "How far back should we dig?",
        choices=days_choices,
        style=questionary.Style(
            [
                ("highlighted", "fg:magenta bold"),
            ]
        ),
    ).ask()

    if days_selection is None:
        return

    if days_selection == "custom":
        days = questionary.text(
            "Enter number of days:",
            validate=lambda x: x.isdigit() and int(x) > 0,
        ).ask()
        if not days:
            return
        days = int(days)
    else:
        days = days_selection

    # Select persona
    persona_choices = [
        questionary.Choice(
            title=f"{config.get('emoji', '')} {config['name']} - {config.get('description', '')[:40]}",
            value=key,
        )
        for key, config in personas.items()
    ]

    persona = questionary.select(
        "What's your role? (This tailors the analysis)",
        choices=persona_choices,
        style=questionary.Style(
            [
                ("highlighted", "fg:magenta bold"),
            ]
        ),
    ).ask()

    if not persona:
        return

    # Output filename
    default_output = f"{selected_channel['name']}-{persona}-report.md"
    output_file = questionary.text(
        "Output filename:",
        default=default_output,
    ).ask()

    if not output_file:
        return

    # Confirm and execute
    console.print(
        f"\n[info]Starting excavation of #{selected_channel['name']}...[/info]\n"
    )

    # Fetch messages
    messages = fetch_channel_history(client, selected_channel["id"], days)

    if not messages:
        console.print(
            "[warning]No messages found in the specified time period.[/warning]"
        )
        return

    console.print(f"[success]Found {len(messages)} messages with threads[/success]\n")

    # Summarize
    summary = summarize_with_claude(messages, days, persona, personas)

    # Save
    save_summary(
        summary, output_file, selected_channel["name"], days, persona, personas
    )

    console.print("\n[success]Excavation complete![/success]")


def cmd_channels(args):
    """Handle the channels command."""
    client = get_slack_client()

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        console=console,
    ) as progress:
        progress.add_task("Fetching channels...", total=None)
        channels = list_channels(client)

    if not channels:
        console.print(
            "[warning]No channels found. Make sure the bot is invited to channels.[/warning]"
        )
        return

    display_channels(channels)


def cmd_personas(args):
    """Handle the personas command."""
    config_path = Path(args.config) if args.config else DEFAULT_CONFIG_PATH
    personas = load_personas(config_path)
    display_personas(personas, config_path)


def cmd_dig(args):
    """Handle the dig command."""
    if not args.channel:
        console.print("[error]--channel is required[/error]")
        console.print("Use: slackarch dig --channel <channel-name>")
        return

    # Load personas
    config_path = Path(args.config) if args.config else DEFAULT_CONFIG_PATH
    personas = load_personas(config_path)

    # Validate persona
    if args.persona not in personas:
        console.print(f"[error]Unknown persona: {args.persona}[/error]")
        console.print(f"Available personas: {', '.join(personas.keys())}")
        console.print("Use 'slackarch personas' to see all options.")
        return

    client = get_slack_client()

    # Resolve channel
    try:
        channel_id, channel_name = resolve_channel(client, args.channel)
    except ValueError as e:
        console.print(f"[error]{e}[/error]")
        return

    console.print(f"[info]Channel: #{channel_name} ({channel_id})[/info]")

    # Fetch messages
    messages = fetch_channel_history(client, channel_id, args.days)

    if not messages:
        console.print(
            "[warning]No messages found in the specified time period.[/warning]"
        )
        return

    console.print(f"[success]Found {len(messages)} messages[/success]\n")

    # Summarize
    summary = summarize_with_claude(messages, args.days, args.persona, personas)

    # Determine output filename
    output = args.output or f"{channel_name}-{args.persona}-report.md"

    # Save
    save_summary(summary, output, channel_name, args.days, args.persona, personas)


def cmd_init(args):
    """Create a custom personas config file."""
    output_path = Path(args.output) if args.output else Path("my-personas.yaml")

    if output_path.exists() and not args.force:
        console.print(f"[error]File already exists: {output_path}[/error]")
        console.print("Use --force to overwrite.")
        return

    # Copy the default config
    import shutil

    shutil.copy(DEFAULT_CONFIG_PATH, output_path)

    console.print(f"[success]Created: {output_path}[/success]")
    console.print("\nEdit this file to customize personas, then use:")
    console.print(f"  slackarch dig -c channel --config {output_path}")


def main():
    parser = argparse.ArgumentParser(
        prog="slackarch",
        description="Slack Archaeologist - Excavate insights from your Slack history",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  slackarch                              Interactive mode
  slackarch channels                     List available channels
  slackarch personas                     List available personas
  slackarch dig -c general -d 30         Dig into #general, last 30 days
  slackarch dig -c general -p engineer   Engineer-focused analysis
  slackarch init                         Create custom personas config
  slackarch dig -c general --config my-personas.yaml
        """,
    )

    # Global config option
    parser.add_argument(
        "--config",
        help="Path to custom personas YAML config",
    )

    subparsers = parser.add_subparsers(dest="command", help="Commands")

    # Channels command
    channels_parser = subparsers.add_parser("channels", help="List available channels")
    channels_parser.set_defaults(func=cmd_channels)

    # Personas command
    personas_parser = subparsers.add_parser("personas", help="List available personas")
    personas_parser.add_argument("--config", help="Path to custom personas YAML config")
    personas_parser.set_defaults(func=cmd_personas)

    # Init command
    init_parser = subparsers.add_parser(
        "init", help="Create a custom personas config file"
    )
    init_parser.add_argument(
        "-o", "--output", help="Output filename (default: my-personas.yaml)"
    )
    init_parser.add_argument(
        "-f", "--force", action="store_true", help="Overwrite existing file"
    )
    init_parser.set_defaults(func=cmd_init)

    # Dig command
    dig_parser = subparsers.add_parser("dig", help="Excavate a channel's history")
    dig_parser.add_argument(
        "--channel",
        "-c",
        required=True,
        help="Channel name or ID",
    )
    dig_parser.add_argument(
        "--days",
        "-d",
        type=int,
        default=90,
        help="Days to look back (default: 90)",
    )
    dig_parser.add_argument(
        "--persona",
        "-p",
        default="general",
        help="Analysis perspective (default: general). Use 'slackarch personas' to see options.",
    )
    dig_parser.add_argument(
        "--output",
        "-o",
        help="Output filename (default: <channel>-<persona>-report.md)",
    )
    dig_parser.add_argument(
        "--config",
        help="Path to custom personas YAML config",
    )
    dig_parser.set_defaults(func=cmd_dig)

    args = parser.parse_args()

    # No command = interactive mode
    if not args.command:
        config_path = Path(args.config) if args.config else None
        interactive_mode(config_path)
    else:
        args.func(args)


if __name__ == "__main__":
    main()
