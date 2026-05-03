import os
import httpx
from datetime import date, timedelta
from fastmcp import FastMCP
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

API_KEY = os.environ["FOOTBALL_API_KEY"]
BASE_URL = "https://api.football-data.org/v4"
HEADERS = {"X-Auth-Token": API_KEY}

mcp = FastMCP(
    name="football-mcp",
    instructions=(
        "Servidor MCP para consultar resultados, clasificaciones y partidos "
        "de fútbol usando football-data.org. Cubre LaLiga, Premier League, "
        "Champions League, Bundesliga, Serie A, Ligue 1 y más."
    ),
)

# Ligas disponibles con sus códigos
LEAGUES = {
    "laliga": "PD",
    "premier": "PL",
    "champions": "CL",
    "bundesliga": "BL1",
    "seriea": "SA",
    "ligue1": "FL1",
    "eredivisie": "DED",
    "primeiraliga": "PPL",
    "championship": "ELC",
    "libertadores": "CLI",
    "worldcup": "WC",
    "euros": "EC",
}

STATUS_ES = {
    "SCHEDULED": "Programado",
    "LIVE": "En juego",
    "IN_PLAY": "En juego",
    "PAUSED": "Descanso",
    "FINISHED": "Finalizado",
    "POSTPONED": "Aplazado",
    "CANCELLED": "Cancelado",
    "SUSPENDED": "Suspendido",
}

WINNER_ES = {
    "HOME_TEAM": "Local",
    "AWAY_TEAM": "Visitante",
    "DRAW": "Empate",
}


def _fmt_match(m: dict) -> str:
    """Formatea un partido en una línea legible."""
    home = m["homeTeam"]["shortName"]
    away = m["awayTeam"]["shortName"]
    status = STATUS_ES.get(m["status"], m["status"])
    score = m["score"]
    ft = score.get("fullTime", {})
    ht = score.get("halfTime", {})

    if m["status"] in ("FINISHED", "IN_PLAY", "PAUSED", "LIVE"):
        result = f"{ft.get('home', '?')} - {ft.get('away', '?')}"
        if m["status"] == "FINISHED" and ht.get("home") is not None:
            result += f"  (descanso: {ht['home']}-{ht['away']})"
    else:
        utc = m["utcDate"][:16].replace("T", " ")
        result = f"  [{utc} UTC]"

    return f"  {home} vs {away}  {result}  [{status}]"


@mcp.tool()
async def get_today_matches(league: str = "all") -> str:
    """
    Partidos de hoy en todas las ligas o en una liga concreta.

    Args:
        league: Liga a consultar. Valores: "laliga", "premier", "champions",
                "bundesliga", "seriea", "ligue1", "eredivisie", "primeiraliga",
                "championship", "libertadores", "worldcup", "euros", o "all".
                Por defecto "all".
    """
    today = date.today().isoformat()
    params = {"dateFrom": today, "dateTo": today}

    if league != "all":
        code = LEAGUES.get(league.lower())
        if not code:
            opts = ", ".join(LEAGUES.keys())
            return f"Liga '{league}' no reconocida. Opciones: {opts}"
        url = f"{BASE_URL}/competitions/{code}/matches"
    else:
        url = f"{BASE_URL}/matches"

    async with httpx.AsyncClient() as client:
        r = await client.get(url, headers=HEADERS, params=params)
        r.raise_for_status()
        data = r.json()

    matches = data.get("matches", [])
    if not matches:
        return f"No hay partidos programados para hoy ({today})."

    lines = [f"Partidos del {today}:\n"]
    current_comp = None
    for m in matches:
        comp = m["competition"]["name"]
        if comp != current_comp:
            lines.append(f"\n{comp}")
            current_comp = comp
        lines.append(_fmt_match(m))

    return "\n".join(lines)


@mcp.tool()
async def get_recent_results(league: str, matchday: int | None = None) -> str:
    """
    Resultados recientes de una liga. Si no se indica jornada, devuelve
    los últimos partidos jugados.

    Args:
        league: Liga a consultar: "laliga", "premier", "champions",
                "bundesliga", "seriea", "ligue1", "eredivisie",
                "primeiraliga", "championship", "libertadores".
        matchday: Número de jornada (opcional). Si se omite, usa la jornada actual.
    """
    code = LEAGUES.get(league.lower())
    if not code:
        opts = ", ".join(LEAGUES.keys())
        return f"Liga '{league}' no reconocida. Opciones: {opts}"

    params: dict = {"status": "FINISHED"}
    if matchday:
        params["matchday"] = matchday

    async with httpx.AsyncClient() as client:
        r = await client.get(
            f"{BASE_URL}/competitions/{code}/matches",
            headers=HEADERS,
            params=params,
        )
        r.raise_for_status()
        data = r.json()

    matches = data.get("matches", [])
    if not matches:
        return "No se encontraron partidos finalizados."

    # Mostrar solo los últimos 10
    recent = matches[-10:]
    comp_name = recent[0]["competition"]["name"]
    lines = [f"Últimos resultados — {comp_name}:\n"]

    current_day = None
    for m in recent:
        md = m.get("matchday")
        if md != current_day:
            lines.append(f"\nJornada {md}")
            current_day = md
        lines.append(_fmt_match(m))

    return "\n".join(lines)


@mcp.tool()
async def get_standings(league: str) -> str:
    """
    Clasificación actual de una liga.

    Args:
        league: Liga: "laliga", "premier", "bundesliga", "seriea",
                "ligue1", "eredivisie", "primeiraliga", "championship".
    """
    code = LEAGUES.get(league.lower())
    if not code:
        opts = ", ".join(LEAGUES.keys())
        return f"Liga '{league}' no reconocida. Opciones: {opts}"

    async with httpx.AsyncClient() as client:
        r = await client.get(
            f"{BASE_URL}/competitions/{code}/standings",
            headers=HEADERS,
        )
        r.raise_for_status()
        data = r.json()

    standings = data.get("standings", [])
    if not standings:
        return "No hay datos de clasificación disponibles."

    # Coger la tabla principal (TOTAL)
    table = next(
        (s["table"] for s in standings if s.get("type") == "TOTAL"),
        standings[0]["table"],
    )

    comp_name = data["competition"]["name"]
    season = data["season"]
    lines = [
        f"Clasificación — {comp_name}",
        f"Temporada {season['startDate'][:4]}/{season['endDate'][:4]}\n",
        f"{'Pos':<4} {'Equipo':<28} {'PJ':<4} {'G':<4} {'E':<4} {'P':<4} {'GF':<4} {'GC':<4} {'Pts'}",
        "-" * 64,
    ]

    for row in table:
        pos = row["position"]
        team = row["team"]["shortName"][:26]
        played = row["playedGames"]
        won = row["won"]
        draw = row["draw"]
        lost = row["lost"]
        gf = row["goalsFor"]
        gc = row["goalsAgainst"]
        pts = row["points"]
        lines.append(
            f"{pos:<4} {team:<28} {played:<4} {won:<4} {draw:<4} {lost:<4} {gf:<4} {gc:<4} {pts}"
        )

    return "\n".join(lines)


@mcp.tool()
async def get_team_matches(team_id: int, next_matches: bool = False) -> str:
    """
    Partidos recientes o próximos de un equipo concreto.

    Args:
        team_id: ID numérico del equipo en football-data.org
                 (ej. 86 = Real Madrid, 81 = Barcelona, 64 = Liverpool).
        next_matches: Si True devuelve los próximos partidos; si False (default)
                      devuelve los últimos resultados.
    """
    status = "SCHEDULED" if next_matches else "FINISHED"
    date_to = (date.today() + timedelta(days=30)).isoformat() if next_matches else None
    params: dict = {"status": status, "limit": 5}
    if date_to:
        params["dateTo"] = date_to

    async with httpx.AsyncClient() as client:
        r = await client.get(
            f"{BASE_URL}/teams/{team_id}/matches",
            headers=HEADERS,
            params=params,
        )
        r.raise_for_status()
        data = r.json()

    matches = data.get("matches", [])
    if not matches:
        tipo = "próximos" if next_matches else "recientes"
        return f"No se encontraron partidos {tipo} para el equipo {team_id}."

    tipo = "Próximos partidos" if next_matches else "Últimos resultados"
    team_name = (
        matches[0]["homeTeam"]["name"]
        if matches[0]["homeTeam"]["id"] == team_id
        else matches[0]["awayTeam"]["name"]
    )
    lines = [f"{tipo} — {team_name}:\n"]

    for m in matches[-5:]:
        comp = m["competition"]["name"]
        lines.append(f"  [{comp}]  {_fmt_match(m)}")

    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
