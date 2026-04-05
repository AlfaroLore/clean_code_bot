from __future__ import annotations

from dotenv import load_dotenv
load_dotenv()

"""
cli.py
------
Command-line interface for the Clean Code Bot.

Usage examples
--------------
# Basic refactoring – output printed to stdout
$ python cli.py refactor examples/sample_dirty_code.py

# Save refactored code to a file
$ python cli.py refactor examples/sample_dirty_code.py --output clean_code.py

# Show the full CoT analysis block before the code
$ python cli.py refactor examples/sample_dirty_code.py --show-analysis

# Pass extra focus areas
$ python cli.py refactor examples/sample_dirty_code.py --focus "improve error handling" --focus "add type hints"

# Use a different model / temperature
$ python cli.py refactor examples/sample_dirty_code.py --model claude-opus-4-20250514 --temperature 0.0

# Validate a file without refactoring (dry-run security check)
$ python cli.py validate examples/sample_dirty_code.py
"""

import logging
import os
import sys
from pathlib import Path

import click

from refactorer import CodeRefactorer
from security import InputValidator


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------


def _configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(
        format="%(levelname)-8s %(name)s: %(message)s",
        level=level,
        stream=sys.stderr,
    )


# ---------------------------------------------------------------------------
# Shared options
# ---------------------------------------------------------------------------


_VERBOSE_OPTION = click.option(
    "--verbose", "-v",
    is_flag=True,
    default=False,
    help="Enable debug logging.",
)

_API_KEY_OPTION = click.option(
    "--api-key",
    envvar="ANTHROPIC_API_KEY",
    default=None,
    help="Anthropic API key (defaults to ANTHROPIC_API_KEY env var).",
    metavar="KEY",
)

_MODEL_OPTION = click.option(
    "--model",
    default=CodeRefactorer.DEFAULT_MODEL,
    show_default=True,
    help="Claude model to use.",
    metavar="MODEL",
)

_TEMPERATURE_OPTION = click.option(
    "--temperature",
    default=0.2,
    show_default=True,
    type=click.FloatRange(0.0, 1.0),
    help="Sampling temperature (0 = deterministic).",
)


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
@click.version_option(version="1.0.0", prog_name="clean-code-bot")
def cli() -> None:
    """
    🤖  Clean Code Bot – AI-powered refactoring with SOLID principles.

    Transform messy, undocumented source code into clean, maintainable,
    fully-documented code using Claude as the refactoring engine.
    """


# ---------------------------------------------------------------------------
# `refactor` command
# ---------------------------------------------------------------------------


@cli.command("refactor")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False, readable=True))
@click.option(
    "--output", "-o",
    default=None,
    type=click.Path(dir_okay=False),
    help="Write refactored code to this file (default: print to stdout).",
    metavar="FILE",
)
@click.option(
    "--show-analysis",
    is_flag=True,
    default=False,
    help="Print the full Chain-of-Thought analysis block before the code.",
)
@click.option(
    "--focus", "-f",
    multiple=True,
    metavar="AREA",
    help="Extra quality focus area (can be repeated). "
         'e.g. --focus "improve error handling" --focus "add type hints"',
)
@click.option(
    "--max-tokens",
    default=CodeRefactorer.DEFAULT_MAX_TOKENS,
    show_default=True,
    type=int,
    help="Max tokens for the model response.",
)
@_VERBOSE_OPTION
@_API_KEY_OPTION
@_MODEL_OPTION
@_TEMPERATURE_OPTION
def refactor_cmd(
    input_file: str,
    output: str | None,
    show_analysis: bool,
    focus: tuple[str, ...],
    max_tokens: int,
    verbose: bool,
    api_key: str | None,
    model: str,
    temperature: float,
) -> None:
    """
    Refactor INPUT_FILE using AI with SOLID principles and full documentation.

    \b
    INPUT_FILE  Path to the source file to clean up.

    The tool will:
      1. Validate and sanitise the input file (security check)
      2. Ask Claude to analyse the code (Chain-of-Thought)
      3. Apply SOLID-aligned refactoring
      4. Add comprehensive documentation
      5. Return the cleaned code
    """
    _configure_logging(verbose)

    click.echo(f"🔍  Validating  {input_file} …", err=True)

    try:
        refactorer = CodeRefactorer(
            api_key=api_key,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
    except ValueError as exc:
        _error_exit(str(exc))

    click.echo("⚙️   Refactoring …", err=True)

    result = refactorer.refactor_file(
        file_path=input_file,
        focus_areas=list(focus),
        show_analysis=show_analysis,
    )

    if not result.success:
        _error_exit(f"Refactoring failed:\n{result.error_message}")

    # ── Display timing / token info ──────────────────────────────────────
    click.echo(
        f"✅  Done in {result.duration_seconds:.1f}s  |  "
        f"Tokens used: {result.tokens_used:,}",
        err=True,
    )

    # ── Assemble output ──────────────────────────────────────────────────
    output_parts: list[str] = []

    if show_analysis and result.full_response:
        output_parts.append(_section_header("🧠 Chain-of-Thought Analysis"))
        # Show everything above the final code fence as the analysis
        fence_idx = result.full_response.rfind("```")
        if fence_idx > 0:
            output_parts.append(result.full_response[:fence_idx].strip())
        output_parts.append("")
        output_parts.append(_section_header("✨ Refactored Code"))

    output_parts.append(result.refactored_code)
    final_output = "\n".join(output_parts)

    if output:
        Path(output).write_text(final_output, encoding="utf-8")
        click.echo(f"💾  Saved to {output}", err=True)
    else:
        click.echo(final_output)


# ---------------------------------------------------------------------------
# `validate` command
# ---------------------------------------------------------------------------


@cli.command("validate")
@click.argument("input_file", type=click.Path(exists=True, dir_okay=False, readable=True))
@_VERBOSE_OPTION
def validate_cmd(input_file: str, verbose: bool) -> None:
    """
    Run only the security validation pass on INPUT_FILE (no API call).

    Use this as a dry-run to confirm a file is safe to refactor.
    """
    _configure_logging(verbose)

    validator = InputValidator()
    path = Path(input_file)

    # Extension check
    ext_result = validator.validate_file_extension(path.name)
    if not ext_result.is_valid:
        click.echo(f"❌  {ext_result.issues[0]}", err=True)
        sys.exit(1)

    # Content check
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        _error_exit(f"Cannot read file: {exc}")

    result = validator.validate_and_sanitize(raw)
    click.echo(str(result))

    if not result.is_valid:
        sys.exit(1)


# ---------------------------------------------------------------------------
# `info` command
# ---------------------------------------------------------------------------


@cli.command("info")
def info_cmd() -> None:
    """Show supported languages and documentation styles."""
    from prompt_templates import _EXT_TO_STYLE

    click.echo("\n📋  Supported file types:\n")
    click.echo(f"  {'Extension':<12} {'Documentation style'}")
    click.echo(f"  {'-'*12} {'-'*40}")
    for ext, style in sorted(_EXT_TO_STYLE.items()):
        click.echo(f"  {ext:<12} {style.value}")
    click.echo()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _error_exit(message: str) -> None:
    click.echo(f"❌  {message}", err=True)
    sys.exit(1)


def _section_header(title: str) -> str:
    bar = "─" * 60
    return f"\n{bar}\n  {title}\n{bar}\n"


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    cli()