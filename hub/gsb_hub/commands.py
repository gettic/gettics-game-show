"""The command table. Show-page keyboard, host page, presenter remote and (later) the box buttons all send
these same commands to POST /api/cmd. A new control = a new entry here + a cmd_<name> method in the engine
(or in the hub for commands that touch files)."""
from __future__ import annotations


class CommandError(Exception):
    pass


# args: name -> (type, required)
COMMANDS: dict[str, dict] = {
    # show flow
    "next":          {"args": {}, "help": "One step on: start / reveal / continue / next question"},
    "start":         {"args": {}, "help": "Start the quiz from the lobby"},
    "open_buzzers":  {"args": {}, "help": "Open the buzzers (when the host opens them); in a final wager: end the bets and show the question; in a lightning bonus: start the bonus"},
    "judge_right":   {"args": {}, "help": "The player who buzzed is right"},
    "judge_wrong":   {"args": {}, "help": "The player who buzzed is wrong"},
    "reveal":        {"args": {}, "help": "End the question and show the answer"},
    "skip":          {"args": {}, "help": "End the question without points"},
    "show_scores":   {"args": {}, "help": "Show the scoreboard"},
    "goto":          {"args": {"round": (int, True), "question": (int, True)}, "help": "Jump to a question (0-based)"},
    "lobby":         {"args": {}, "help": "Back to the lobby (players and scores kept)"},
    "new_game":      {"args": {}, "help": "Same quiz and players, scores to zero"},
    "pause":         {"args": {}, "help": "Pause (timers stop, presses ignored)"},
    "resume":        {"args": {}, "help": "Resume after a pause"},
    # players
    "rename_player": {"args": {"player": (int, True), "name": (str, True)}, "help": "Set a player's name"},
    "add_player":    {"args": {"player": (int, True)}, "help": "Let a waiting buzzer join"},
    "remove_player": {"args": {"player": (int, True)}, "help": "Remove a player"},
    "adjust_score":  {"args": {"player": (int, True), "delta": (int, True)}, "help": "Add/remove points"},
    "set_score":     {"args": {"player": (int, True), "score": (int, True)}, "help": "Set a score"},
    # teams (when the quiz plays in teams; team = 0 for the first team)
    "set_team":      {"args": {"player": (int, True), "team": (int, True)}, "help": "Put a player in a team"},
    "shuffle_teams": {"args": {}, "help": "Mix the players into even teams at random"},
    "adjust_team_score": {"args": {"team": (int, True), "delta": (int, True)}, "help": "Add/remove team points"},
    # elimination and lightning bonus rounds
    "adjust_lives":  {"args": {"player": (int, True), "delta": (int, True)},
                      "help": "Elimination round: give or take lives (+1 brings back a player who is out)"},
    "lightning_pick": {"args": {"player": (int, False), "team": (int, False)},
                       "help": "Lightning bonus: pick who plays (a player, or a team when the quiz plays in teams), before it starts"},
    # hardware / sound
    "pair_mode":     {"args": {"on": (bool, True)}, "help": "Open/close pairing of new buzzers"},
    "identify":      {"args": {"player": (int, True)}, "help": "Blink a buzzer white to find it"},
    "range_test":    {"args": {"buzzer": (int, True), "seconds": (int, False)},
                      "help": "Signal test with one buzzer (seconds 1-120, default 30; 0 stops). Not during a question"},
    "mute":          {"args": {"on": (bool, True)}, "help": "Mute/unmute the show sounds"},
    "play_sound":    {"args": {}, "help": "Play the question's sound clip again on the show"},
    # handled by the hub (files)
    "load_quiz":     {"args": {"quiz_id": (str, True)}, "help": "Load a quiz from the quiz folder", "hub": True},
    "resume_game":   {"args": {}, "help": "Continue the saved game after a restart", "hub": True},
    # dev only
    "sim_press":     {"args": {"player": (int, True), "btn": (str, False), "t_us": (int, False)},
                      "help": "Pretend a buzzer press (dev mode only)", "dev": True},
}


def check_args(cmd: str, args: dict) -> None:
    spec = COMMANDS[cmd]["args"]
    for name in args:
        if name not in spec:
            raise CommandError(f"'{cmd}' does not take '{name}'")
    for name, (typ, required) in spec.items():
        if name not in args:
            if required:
                raise CommandError(f"'{cmd}' needs '{name}'")
            continue
        v = args[name]
        ok = isinstance(v, typ) and not (typ is int and isinstance(v, bool))
        if not ok:
            raise CommandError(f"'{cmd}': '{name}' must be {typ.__name__}")


def table() -> list[dict]:
    return [{"cmd": k, "args": {a: t.__name__ for a, (t, _) in v["args"].items()}, "help": v["help"]}
            for k, v in COMMANDS.items() if not v.get("dev")]
