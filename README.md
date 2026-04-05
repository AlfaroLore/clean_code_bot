# 🤖 Clean Code Bot — Automated Refactorer

An AI-powered CLI tool that transforms messy, undocumented source code into clean, SOLID-compliant, fully-documented code using the Anthropic Claude API.

---

## Features

| Feature | Detail |
|---|---|
| 🔗 Chain-of-Thought prompting | Forces the model to **analyse first, code second** |
| 🛡️ Prompt-injection protection | Blocks attempts to hijack the LLM through input code |
| 📝 Multi-language documentation | Docstrings, JSDoc, Javadoc, Doxygen, GoDoc, … |
| ⚖️ SOLID-aligned refactoring | Every change is mapped to a specific principle |
| 🔍 Dry-run validation | Check a file for security issues without calling the API |
| 🗂️ 20+ languages supported | Python, JS/TS, Java, C/C++, Go, Ruby, Rust, … |

---

## Prerequisites

- Python **3.10+**
- An **Anthropic API key** (get one at [console.anthropic.com](https://console.anthropic.com))

---

## Installation

```bash
# 1. Clone / copy the project
cd clean_code_bot

# 2. Create a virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set your API key
export ANTHROPIC_API_KEY="sk-ant-..."   # or add to .env
```

---

## Quick Start

```bash
# Basic refactoring (output to stdout)
python cli.py refactor examples/sample_dirty_code.py

# Save the result to a file
python cli.py refactor examples/sample_dirty_code.py --output clean_version.py

# Show the full Chain-of-Thought analysis before the code
python cli.py refactor examples/sample_dirty_code.py --show-analysis

# Add extra focus areas
python cli.py refactor examples/sample_dirty_code.py \
  --focus "improve error handling" \
  --focus "add type hints" \
  --output clean_version.py

# Validate only (security dry-run, no API call)
python cli.py validate examples/sample_dirty_code.py

# List all supported languages
python cli.py info
```

---

## All Options

```
Usage: python cli.py refactor [OPTIONS] INPUT_FILE

  Refactor INPUT_FILE using AI with SOLID principles and full documentation.

Options:
  -o, --output FILE          Write refactored code to this file
  --show-analysis            Print the Chain-of-Thought analysis block
  -f, --focus AREA           Extra quality focus area (repeatable)
  --max-tokens INTEGER       Max tokens for model response  [default: 8192]
  --model MODEL              Claude model to use
  --temperature FLOAT RANGE  Sampling temperature 0-1  [default: 0.2]
  --api-key KEY              Anthropic API key
  -v, --verbose              Enable debug logging
  --help                     Show this message and exit.
```

---

## Project Structure

```
clean_code_bot/
├── cli.py                  # Click CLI — commands & option parsing
├── refactorer.py           # Core pipeline (validation → prompt → API → output)
├── prompt_templates.py     # Chain-of-Thought prompt builder & response parser
├── security.py             # Input validation & prompt-injection defence
├── examples/
│   ├── sample_dirty_code.py    # Example "messy" file to test with
│   └── refactored_sample.py    # Pre-generated refactored output for reference
├── .env                    # API key configuration (not committed)
├── requirements.txt
└── README.md
```

---

## How It Works

```
Input File
    │
    ▼
┌─────────────────────────────────────────┐
│  1. Security Layer (security.py)        │
│     • Extension allow-list check        │
│     • File size / line count limits     │
│     • Regex injection-pattern scan      │
│     • Prompt-control character escape   │
└──────────────────┬──────────────────────┘
                   │ sanitised code
                   ▼
┌─────────────────────────────────────────┐
│  2. Prompt Builder (prompt_templates.py)│
│     • Detect language & doc style       │
│     • Build 3-step CoT prompt:          │
│       Step 1 — Code Analysis            │
│       Step 2 — Refactoring Plan         │
│       Step 3 — Refactored Code          │
└──────────────────┬──────────────────────┘
                   │ structured prompt
                   ▼
┌─────────────────────────────────────────┐
│  3. Anthropic API (refactorer.py)       │
│     • System prompt enforces rules      │
│     • Model reasons → plans → codes     │
└──────────────────┬──────────────────────┘
                   │ raw response
                   ▼
┌─────────────────────────────────────────┐
│  4. Response Parser (prompt_templates)  │
│     • Extracts fenced code block        │
│     • Falls back to full response       │
└──────────────────┬──────────────────────┘
                   │
                   ▼
           Clean, Documented Code
```

---

## Security Design

The bot uses a defence-in-depth approach to prevent **prompt injection** — where malicious instructions embedded inside a code file try to hijack the AI:

| Layer | Mechanism |
|---|---|
| Extension gating | Only known source-code extensions are accepted |
| Size limits | Files > 200 KB or > 5,000 lines are rejected |
| Regex pattern scan | Detects "ignore previous instructions", role-injection tags, data-exfiltration requests, and shell-escape attempts |
| Character escaping | Triple-backtick fences and XML role tags are neutralised before embedding |
| System prompt anchoring | The system prompt explicitly instructs the model to treat any instructions inside the code as ordinary comments |

---

## SOLID Principles Applied

| Principle | What the bot checks for |
|---|---|
| **S**RP | Classes/functions doing more than one thing |
| **O**CP | Logic requiring modification instead of extension |
| **L**SP | Subtype violations in inheritance hierarchies |
| **I**SP | Fat interfaces that force unused method implementations |
| **D**IP | High-level modules depending on concrete implementations |
