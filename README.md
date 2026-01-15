# ⛏️ Slack Archaeologist

```
  ███████╗██╗      █████╗  ██████╗██╗  ██╗ █████╗ ██████╗  ██████╗██╗  ██╗
  ██╔════╝██║     ██╔══██╗██╔════╝██║ ██╔╝██╔══██╗██╔══██╗██╔════╝██║  ██║
  ███████╗██║     ███████║██║     █████╔╝ ███████║██████╔╝██║     ███████║
  ╚════██║██║     ██╔══██║██║     ██╔═██╗ ██╔══██║██╔══██╗██║     ██╔══██║
  ███████║███████╗██║  ██║╚██████╗██║  ██╗██║  ██║██║  ██║╚██████╗██║  ██║
  ╚══════╝╚══════╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝╚═╝  ╚═╝
```

**🔍 Excavate insights from your Slack history.**

Slack Archaeologist is an interactive CLI tool that digs through your Slack channel conversations and uses Claude AI to surface meaningful insights tailored to your role.

## 😫 The Problem

Slack channels accumulate discussions, decisions, and knowledge over time. When you join a new team, return from vacation, or need to catch up on a project, scrolling through hundreds of messages is overwhelming. Important context gets buried.

## ✨ The Solution

Slack Archaeologist acts like a team historian. Point it at any channel, tell it your role, and it will:

- **⛏️ Excavate** all messages and threaded conversations from any time period
- **🤖 Analyze** the content using Claude AI
- **🎯 Surface** the insights most relevant to your role
- **📄 Generate** a structured markdown report organized by topics

## 🎭 Role-Based Personas

Different roles care about different things. Personas are defined in `personas.yaml` and fully customizable:

| Persona | Focus Areas |
|---------|-------------|
| 👩‍💻 `engineer` | Technical decisions, bugs, deployments, architecture, code reviews |
| 📊 `product` | Features, roadmap, user feedback, priorities, launches |
| 🎨 `design` | UX discussions, design reviews, user research, visual feedback |
| 👔 `leadership` | Team health, blockers, cross-team coordination, escalations |
| 📈 `data` | Data discussions, metrics, experiments, analytics, ML/AI |
| 🔒 `security` | Security concerns, vulnerabilities, compliance, access control |
| 🔧 `devops` | Infrastructure, deployments, monitoring, incidents, reliability |
| 📋 `general` | Balanced overview of all discussions |

## 📦 Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/slack-archaeologist.git
cd slack-archaeologist

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## ⚙️ Configuration

Create a `.env` file with your credentials:

```env
SLACK_BOT_TOKEN=xoxb-your-slack-bot-token
ANTHROPIC_API_KEY=sk-ant-your-anthropic-key
```

### 🤖 Slack Bot Setup

1. Go to [api.slack.com/apps](https://api.slack.com/apps) and create a new app
2. Under **OAuth & Permissions**, add these Bot Token Scopes:
   - `channels:history` - Read public channel messages
   - `channels:read` - List public channels
   - `groups:history` - Read private channel messages
   - `groups:read` - List private channels
   - `users:read` - Get user display names
3. Install the app to your workspace
4. Copy the **Bot User OAuth Token** (starts with `xoxb-`)
5. Invite the bot to channels you want to analyze: `/invite @YourBotName`

## 🚀 Usage

### Interactive Mode (Recommended)

Just run the command with no arguments for a guided experience:

```bash
python slackarch.py
```

The interactive mode will:
1. 📋 Show you available channels
2. 📅 Let you pick a time range
3. 🎭 Ask about your role for tailored analysis
4. 📄 Generate your report

### Command Line Mode

```bash
# List all accessible channels
python slackarch.py channels

# List available personas
python slackarch.py personas

# Dig into a specific channel
python slackarch.py dig --channel general --days 30

# Specify your role for tailored analysis
python slackarch.py dig -c engineering -d 14 -p engineer

# Custom output filename
python slackarch.py dig -c product -d 60 -p product -o product-insights.md

# Use custom personas config
python slackarch.py dig -c general --config my-personas.yaml
```

### 🎛️ Commands

| Command | Description |
|---------|-------------|
| `slackarch` | Interactive mode |
| `slackarch channels` | List available Slack channels |
| `slackarch personas` | List available personas |
| `slackarch dig` | Excavate a channel's history |
| `slackarch init` | Create a custom personas config file |

### 🔧 Dig Options

| Option | Short | Description |
|--------|-------|-------------|
| `--channel` | `-c` | Channel name or ID (required) |
| `--days` | `-d` | Days to look back (default: 90) |
| `--persona` | `-p` | Analysis perspective (default: general) |
| `--output` | `-o` | Output filename |
| `--config` | | Path to custom personas YAML |

## 🎨 Customizing Personas

Personas are defined in `personas.yaml`. You can customize them or create your own:

```bash
# Create a copy of the default config
python slackarch.py init -o my-personas.yaml

# Edit the file to customize
# Then use it with --config
python slackarch.py dig -c general --config my-personas.yaml
```

### Persona Format

```yaml
my_custom_persona:
  name: My Custom Role
  emoji: "🚀"
  description: Short description for the selection menu
  focus: |
    Focus your analysis on:
    - Specific topic 1
    - Specific topic 2
    - Specific topic 3
    Highlight any decisions related to X.
```

### Example: Adding a QA Persona

```yaml
qa:
  name: QA Engineer
  emoji: "🧪"
  description: Testing, bugs, quality, releases, test coverage
  focus: |
    Focus your analysis on:
    - Bug reports and their resolutions
    - Test discussions and coverage
    - Release quality gates
    - Regression issues
    - Testing strategies mentioned
    - Quality metrics discussed
    Highlight any quality concerns or testing gaps.
```

## 📄 Output

Reports are generated as markdown files with:

- **📌 Executive Summary** - Quick overview of the channel activity
- **🗂️ Topics** - Discussions organized by theme
- **💡 Key Points** - Important items from each topic
- **✅ Decisions** - Choices that were made
- **📋 Action Items** - Tasks that were identified
- **👥 Participants** - Who was involved in each discussion

## 📝 Example Output

```markdown
# Slack Archaeologist Report

**Channel:** #engineering
**Period:** Last 30 days
**Perspective:** 👩‍💻 Software Engineer
**Generated:** 2025-01-15 14:30

---

## Executive Summary

The engineering channel focused heavily on the API v2 migration and
performance optimization efforts. Key decisions were made about the
new authentication flow and database indexing strategy.

## API v2 Migration

### Key Points
- Migration timeline set for end of Q1
- Breaking changes documented in RFC-42
- Backward compatibility layer approved

### Decisions Made
- Using JWT tokens instead of session-based auth
- 90-day deprecation notice for v1 endpoints

### Main Participants
- Alice Chen, Bob Smith, Carol Davis

...
```

## 🔧 How It Works

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Connect   │ ──▶ │  Excavate   │ ──▶ │   Format    │
│  to Slack   │     │  Messages   │     │  for LLM    │
└─────────────┘     └─────────────┘     └─────────────┘
                                               │
                                               ▼
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Report    │ ◀── │   Claude    │ ◀── │  Persona    │
│  Markdown   │     │  Analysis   │     │   Prompt    │
└─────────────┘     └─────────────┘     └─────────────┘
```

## 🛠️ Development

```bash
# Install dev dependencies
pip install ruff

# Format code
ruff format slackarch.py

# Lint code
ruff check slackarch.py --fix
```

## 📋 Requirements

- 🐍 Python 3.10+
- 💬 Slack workspace with bot permissions
- 🤖 Anthropic API key (for Claude)

## 📁 Project Structure

```
slack-archaeologist/
├── slackarch.py      # Main CLI application
├── personas.yaml     # Default persona configurations
├── requirements.txt  # Python dependencies
├── pyproject.toml    # Project configuration
├── .env              # Your API keys (gitignored)
├── .gitignore        # Git ignore rules
└── README.md         # This file
```

## 📄 License

MIT
