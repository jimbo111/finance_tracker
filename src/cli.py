"""CLI application for the Finance Tracker engine.

Entry point: ``finance-tracker`` (registered in pyproject.toml).
"""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timezone
from typing import Any

import typer
from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn
from rich.table import Table
from rich.text import Text

from src.config import settings

app = typer.Typer(
    name="finance-tracker",
    help="Real-time global finance monitoring engine — daily briefings for financial professionals.",
    add_completion=False,
    pretty_exceptions_enable=False,
)

console = Console()
err_console = Console(stderr=True)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DB_HINT = (
    "Database not initialised. Run [bold cyan]finance-tracker init-db[/] first."
)


def _run(coro: Any) -> Any:
    """Bridge sync Typer callback to async service layer."""
    try:
        return asyncio.run(coro)
    except KeyboardInterrupt:
        console.print("\n[yellow]Interrupted.[/]")
        raise typer.Exit(0)


async def _require_db() -> None:
    """Raise a clean error when the DB layer is unavailable."""
    try:
        from src.db import init_db  # noqa: PLC0415 — deferred import intentional

        await init_db()
    except Exception as exc:  # noqa: BLE001
        err_console.print(f"[bold red]DB error:[/] {exc}\n{_DB_HINT}")
        raise typer.Exit(1) from exc


def _arrow(value: float | None) -> Text:
    """Return a coloured ▲/▼ symbol based on sign of *value*."""
    if value is None:
        return Text("—", style="dim")
    if value >= 0:
        return Text(f"▲ {value:+.2f}%", style="bold green")
    return Text(f"▼ {abs(value):.2f}%", style="bold red")


def _colour_value(value: float | None, fmt: str = ".2f") -> Text:
    if value is None:
        return Text("—", style="dim")
    formatted = format(value, fmt)
    style = "green" if value >= 0 else "red"
    return Text(formatted, style=style)


def _severity_style(severity: str | None) -> str:
    mapping = {
        "low": "green",
        "medium": "yellow",
        "high": "bold red",
        "critical": "bold red on white",
    }
    return mapping.get((severity or "").lower(), "white")


def _render_header(title: str) -> None:
    tz = settings.timezone
    now = datetime.now(timezone.utc).astimezone(
        __import__("zoneinfo").ZoneInfo(tz)
    )
    subtitle = now.strftime(f"%A, %B {str(now.day)} %Y  •  %H:%M %Z")
    console.print(
        Panel(
            f"[bold white]{title}[/]\n[dim]{subtitle}[/]",
            style="bold blue",
            expand=False,
        )
    )
    console.print()


def _render_markets(markets: dict[str, Any]) -> None:
    """Render equity indices and top movers from a markets snapshot dict."""
    indices = markets.get("indices", {})
    if indices:
        table = Table(
            title="[bold]Equity Indices[/]",
            box=box.SIMPLE_HEAD,
            show_header=True,
            header_style="bold cyan",
            expand=False,
        )
        table.add_column("Index", style="bold white", no_wrap=True)
        table.add_column("Price", justify="right")
        table.add_column("Change", justify="right")
        table.add_column("Change %", justify="right")

        for name, data in indices.items():
            price = data.get("price") if isinstance(data, dict) else None
            change = data.get("change") if isinstance(data, dict) else None
            change_pct = data.get("change_pct") if isinstance(data, dict) else None
            table.add_row(
                name,
                _colour_value(price, ",.2f"),
                _colour_value(change, "+,.2f"),
                _arrow(change_pct),
            )
        console.print(table)

    movers = markets.get("top_movers", [])
    if movers:
        mover_table = Table(
            title="[bold]Top Movers[/]",
            box=box.SIMPLE_HEAD,
            header_style="bold cyan",
            expand=False,
        )
        mover_table.add_column("Ticker", style="bold white")
        mover_table.add_column("Price", justify="right")
        mover_table.add_column("Change %", justify="right")
        for item in movers[:10]:
            mover_table.add_row(
                str(item.get("symbol", "—")),
                _colour_value(item.get("price"), ",.2f"),
                _arrow(item.get("change_pct")),
            )
        console.print(mover_table)


def _render_macro(macro: dict[str, Any] | list[Any]) -> None:
    """Render macro indicators table."""
    if isinstance(macro, dict):
        indicators = macro.get("indicators", macro)
    else:
        indicators = macro
    if not indicators:
        return

    table = Table(
        title="[bold]Macro Indicators[/]",
        box=box.SIMPLE_HEAD,
        header_style="bold cyan",
        expand=False,
    )
    table.add_column("Indicator", style="bold white", no_wrap=True)
    table.add_column("Value", justify="right")
    table.add_column("Prior", justify="right", style="dim")
    table.add_column("Trend", justify="right")

    if isinstance(indicators, list):
        for item in indicators:
            if not isinstance(item, dict):
                table.add_row(str(item), "—", "—", "—")
                continue
            name = item.get("name", "—")
            table.add_row(
                str(name),
                _colour_value(item.get("value"), ".3g"),
                Text(str(item.get("prior", "—")), style="dim"),
                _arrow(item.get("change_pct")),
            )
    else:
        for name, data in indicators.items():
            if not isinstance(data, dict):
                table.add_row(str(name), str(data), "—", "—")
                continue
            table.add_row(
                name,
                _colour_value(data.get("value"), ".3g"),
                Text(str(data.get("prior", "—")), style="dim"),
                _arrow(data.get("change_pct")),
            )
    console.print(table)


def _render_risk(risk: dict[str, Any]) -> None:
    """Render risk dashboard with colour-coded severity."""
    overall = risk.get("overall_risk") or risk.get("overall", {})
    severity = (
        overall.get("severity") if isinstance(overall, dict) else str(overall)
    )
    score = (
        overall.get("score") if isinstance(overall, dict) else None
    )

    severity_text = Text(
        (severity or "UNKNOWN").upper(),
        style=_severity_style(severity),
    )
    score_text = f"  score: {score:.1f}" if score is not None else ""
    console.print(
        Panel(
            Text.assemble("Overall Risk: ", severity_text, score_text),
            title="[bold]Risk Dashboard[/]",
            border_style=_severity_style(severity),
        )
    )

    signals = risk.get("signals", [])
    if signals:
        table = Table(box=box.SIMPLE_HEAD, header_style="bold cyan", expand=False)
        table.add_column("Signal", style="white")
        table.add_column("Severity", justify="center")
        table.add_column("Value", justify="right")
        for signal in signals:
            if not isinstance(signal, dict):
                continue
            sev = signal.get("severity", "")
            table.add_row(
                str(signal.get("name", "—")),
                Text((sev or "—").upper(), style=_severity_style(sev)),
                str(signal.get("value", "—")),
            )
        console.print(table)


def _render_energy(energy: dict[str, Any] | list[Any]) -> None:
    table = Table(
        title="[bold]Energy Prices[/]",
        box=box.SIMPLE_HEAD,
        header_style="bold cyan",
        expand=False,
    )
    table.add_column("Commodity", style="bold white")
    table.add_column("Price", justify="right")
    table.add_column("Change %", justify="right")

    if isinstance(energy, list):
        for item in energy:
            if not isinstance(item, dict):
                table.add_row(str(item), "—", "—")
                continue
            name = item.get("name", "—")
            table.add_row(
                str(name),
                _colour_value(item.get("price"), ",.2f"),
                _arrow(item.get("change_pct")),
            )
    else:
        for name, data in energy.items():
            if not isinstance(data, dict):
                table.add_row(str(name), str(data), "—")
                continue
            table.add_row(
                name,
                _colour_value(data.get("price"), ",.2f"),
                _arrow(data.get("change_pct")),
            )
    console.print(table)


def _render_prediction_markets(pm: dict[str, Any] | list[Any]) -> None:
    table = Table(
        title="[bold]Prediction Markets[/]",
        box=box.SIMPLE_HEAD,
        header_style="bold cyan",
        expand=False,
    )
    table.add_column("Market", style="white", no_wrap=False, max_width=50)
    table.add_column("Probability", justify="right")
    table.add_column("Direction", justify="center")

    if isinstance(pm, list):
        for item in pm:
            if not isinstance(item, dict):
                table.add_row(str(item), "—", "—")
                continue
            name = item.get("name", "—")
            prob = item.get("probability")
            direction = item.get("direction", "")
            table.add_row(
                str(name),
                f"{prob:.1%}" if prob is not None else "—",
                str(direction),
            )
    else:
        for name, data in pm.items():
            if not isinstance(data, dict):
                table.add_row(str(name), str(data), "—")
                continue
            prob = data.get("probability")
            direction = data.get("direction", "")
            table.add_row(
                name,
                f"{prob:.1%}" if prob is not None else "—",
                str(direction),
            )
    console.print(table)


def _render_verdict(verdict: str | None) -> None:
    """Render the overall RISK-ON / RISK-OFF / NEUTRAL verdict banner."""
    v = (verdict or "NEUTRAL").upper()
    if v == "RISK_ON":
        style, border = "bold white on green", "green"
    elif v == "RISK_OFF":
        style, border = "bold white on red", "red"
    else:
        style, border = "bold black on yellow", "yellow"

    console.print()
    console.print(
        Panel(
            Text(f"  {v}  ", style=style, justify="center"),
            title="[bold]Market Verdict[/]",
            border_style=border,
            expand=False,
        )
    )


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


@app.command()
def serve(
    host: str = typer.Option(settings.host, "--host", help="Bind host."),
    port: int = typer.Option(settings.port, "--port", help="Bind port."),
    reload: bool = typer.Option(False, "--reload", help="Enable auto-reload (dev only)."),
) -> None:
    """Start the FastAPI server with Uvicorn."""
    try:
        import uvicorn  # noqa: PLC0415
    except ImportError:
        err_console.print("[bold red]uvicorn is not installed.[/]")
        raise typer.Exit(1)

    console.print(f"[bold green]Starting server[/] on [cyan]{host}:{port}[/]")
    uvicorn.run(
        "src.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level=settings.log_level.lower(),
    )


@app.command()
def briefing() -> None:
    """Generate and display today's morning briefing in the terminal."""

    async def _run_briefing() -> None:
        await _require_db()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
            console=console,
        ) as progress:
            task = progress.add_task("Generating morning briefing…", total=None)

            try:
                from src.services import BriefingService  # noqa: PLC0415

                svc = BriefingService()
                data = await svc.generate_daily_briefing()
            except Exception as exc:  # noqa: BLE001
                err_console.print(f"[bold red]Failed to generate briefing:[/] {exc}")
                raise typer.Exit(1) from exc
            finally:
                progress.remove_task(task)

        _render_header("Morning Finance Briefing")

        markets = data.get("markets", {})
        if markets:
            _render_markets(markets)
            console.print()

        macro = data.get("macro", {})
        if macro:
            _render_macro(macro)
            console.print()

        risk = data.get("risk", {})
        if risk:
            _render_risk(risk)
            console.print()

        energy = data.get("energy", {})
        if energy:
            _render_energy(energy)
            console.print()

        pm = data.get("prediction_markets", {})
        if pm:
            _render_prediction_markets(pm)

        _render_verdict(data.get("verdict"))

    _run(_run_briefing())


@app.command()
def snapshot() -> None:
    """Take a point-in-time snapshot of all data sources and persist to DB."""

    async def _run_snapshot() -> None:
        await _require_db()

        sources = [
            ("Markets", "src.services.MarketService", "snapshot_markets"),
            ("Macro", "src.services.MacroService", "snapshot_macro"),
            ("Risk", "src.services.RiskService", "compute_risk_dashboard"),
        ]

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TaskProgressColumn(),
            console=console,
        ) as progress:
            overall = progress.add_task("[cyan]Snapshotting all sources…", total=len(sources))

            for label, module_path, method in sources:
                progress.update(overall, description=f"[cyan]Fetching {label}…")
                try:
                    module_name, class_name = module_path.rsplit(".", 1)
                    mod = __import__(module_name, fromlist=[class_name])
                    svc_cls = getattr(mod, class_name)
                    svc = svc_cls()
                    result = await getattr(svc, method)()
                    count = len(result) if isinstance(result, dict) else "?"
                    console.print(f"  [green]✓[/] {label}: {count} keys")
                except Exception as exc:  # noqa: BLE001
                    console.print(f"  [red]✗[/] {label}: {exc}")
                finally:
                    progress.advance(overall)

        console.print("[bold green]Snapshot complete.[/]")

    _run(_run_snapshot())


@app.command()
def markets() -> None:
    """Quick view of current market data — indices and top movers."""

    async def _run_markets() -> None:
        await _require_db()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
            console=console,
        ) as progress:
            t = progress.add_task("Fetching market data…", total=None)
            try:
                from src.services import MarketService  # noqa: PLC0415

                svc = MarketService()
                data = await svc.snapshot_markets()
            except Exception as exc:  # noqa: BLE001
                err_console.print(f"[bold red]Failed:[/] {exc}")
                raise typer.Exit(1) from exc
            finally:
                progress.remove_task(t)

        _render_header("Market Snapshot")
        _render_markets(data)

    _run(_run_markets())


@app.command()
def risk() -> None:
    """Quick view of current risk level and signals."""

    async def _run_risk() -> None:
        await _require_db()

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            transient=True,
            console=console,
        ) as progress:
            t = progress.add_task("Computing risk dashboard…", total=None)
            try:
                from src.services import RiskService  # noqa: PLC0415

                svc = RiskService()
                data = await svc.compute_risk_dashboard()
            except Exception as exc:  # noqa: BLE001
                err_console.print(f"[bold red]Failed:[/] {exc}")
                raise typer.Exit(1) from exc
            finally:
                progress.remove_task(t)

        _render_header("Risk Dashboard")
        _render_risk(data)
        _render_verdict(data.get("verdict"))

    _run(_run_risk())


@app.command()
def history(
    days: int = typer.Option(7, "--days", "-d", help="Number of days of history to show."),
) -> None:
    """Show briefing history for the last N days."""

    async def _run_history() -> None:
        await _require_db()

        try:
            from src.db import get_briefing_history  # noqa: PLC0415

            records = await get_briefing_history(days=days)
        except ImportError:
            err_console.print(
                "[yellow]get_briefing_history not yet implemented in src.db — skipping.[/]"
            )
            raise typer.Exit(0)
        except Exception as exc:  # noqa: BLE001
            err_console.print(f"[bold red]Failed to retrieve history:[/] {exc}")
            raise typer.Exit(1) from exc

        if not records:
            console.print(f"[dim]No briefings found in the last {days} day(s).[/]")
            return

        _render_header(f"Briefing History — Last {days} Days")

        table = Table(
            box=box.SIMPLE_HEAD,
            header_style="bold cyan",
            show_lines=True,
            expand=True,
        )
        table.add_column("Date", style="bold white", no_wrap=True)
        table.add_column("Verdict", justify="center")
        table.add_column("Risk Level", justify="center")
        table.add_column("Notes", overflow="fold")

        for rec in records:
            verdict = str(rec.get("verdict", "—")).upper()
            if verdict == "RISK_ON":
                verdict_text = Text(verdict, style="bold green")
            elif verdict == "RISK_OFF":
                verdict_text = Text(verdict, style="bold red")
            else:
                verdict_text = Text(verdict, style="yellow")

            severity = rec.get("risk_severity", "")
            table.add_row(
                str(rec.get("date", "—")),
                verdict_text,
                Text((severity or "—").upper(), style=_severity_style(severity)),
                str(rec.get("notes", "")),
            )

        console.print(table)

    _run(_run_history())


@app.command("init-db")
def init_db_cmd() -> None:
    """Initialise or migrate the database schema."""

    async def _run_init() -> None:
        try:
            from src.db import init_db  # noqa: PLC0415

            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                transient=True,
                console=console,
            ) as progress:
                t = progress.add_task("Initialising database…", total=None)
                await init_db()
                progress.remove_task(t)

            console.print("[bold green]Database initialised successfully.[/]")
        except ImportError:
            err_console.print(
                "[bold red]src.db.init_db not found.[/] "
                "Implement [cyan]src/db/__init__.py[/] with an [cyan]init_db()[/] coroutine."
            )
            raise typer.Exit(1)
        except Exception as exc:  # noqa: BLE001
            err_console.print(f"[bold red]Initialisation failed:[/] {exc}")
            raise typer.Exit(1) from exc

    _run(_run_init())


# ---------------------------------------------------------------------------
# Entry point (direct execution: python -m src.cli)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    app()
