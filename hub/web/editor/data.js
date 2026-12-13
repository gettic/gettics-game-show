/* Made by tools/make_editor_files.py - don't edit by hand. */
window.GSB_EDITOR_DATA = {
 "settings": [
  {
   "key": "buzz_points",
   "kind": "int",
   "default": 1000,
   "label": "Points for a right buzz-in answer",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "wrong_answer",
   "kind": "choice",
   "default": "lock_out_player",
   "label": "After a wrong answer",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "lock_out_player",
     "label": "Others can buzz; the wrong player sits out"
    },
    {
     "value": "reopen_all",
     "label": "Everyone can buzz again"
    },
    {
     "value": "end_question",
     "label": "Question over"
    },
    {
     "value": "steal_next",
     "label": "The next in line may steal"
    }
   ]
  },
  {
   "key": "wrong_penalty",
   "kind": "int",
   "default": 0,
   "label": "Minus points for a wrong answer (0 = no penalty)",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "answer_countdown",
   "kind": "bool",
   "default": true,
   "label": "Answer countdown after a buzz",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "answer_countdown_s",
   "kind": "int",
   "default": 5,
   "label": "Countdown length (seconds)",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 1,
   "max": 60
  },
  {
   "key": "countdown_runs_out",
   "kind": "choice",
   "default": "wrong",
   "label": "When the countdown runs out",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "wrong",
     "label": "Counts as a wrong answer"
    },
    {
     "value": "host",
     "label": "Host decides"
    }
   ]
  },
  {
   "key": "buzz_opens",
   "kind": "choice",
   "default": "on_show",
   "label": "Buzzers open",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "on_show",
     "label": "As soon as the question shows"
    },
    {
     "value": "host",
     "label": "When the host opens them"
    }
   ]
  },
  {
   "key": "buzz_time_limit_s",
   "kind": "int",
   "default": 0,
   "label": "Time to buzz before the question ends (0 = no limit)",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 600
  },
  {
   "key": "steal_points_pct",
   "kind": "int",
   "default": 50,
   "label": "Steal: points (% of the question's points)",
   "group": "Buzz-in",
   "help": "Only with \"The next in line may steal\". With nobody in line, the first to buzz may steal.",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100
  },
  {
   "key": "steal_tries",
   "kind": "int",
   "default": 1,
   "label": "Steal: how many players may try",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 1,
   "max": 9
  },
  {
   "key": "steal_countdown_s",
   "kind": "int",
   "default": 5,
   "label": "Steal: answer countdown (seconds, 0 = none)",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 60
  },
  {
   "key": "steal_wrong_penalty",
   "kind": "int",
   "default": 0,
   "label": "Steal: minus points for a wrong answer (0 = none)",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "show_next_in_line",
   "kind": "bool",
   "default": true,
   "label": "Show 'next in line' with time gaps after a buzz",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "decision_window_ms",
   "kind": "int",
   "default": 30,
   "label": "Extra wait to find the fastest buzz (ms)",
   "group": "Buzz-in",
   "help": "",
   "advanced": true,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 500
  },
  {
   "key": "choice_time_s",
   "kind": "int",
   "default": 20,
   "label": "Answer time (seconds)",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 3,
   "max": 600
  },
  {
   "key": "choice_answer_change",
   "kind": "choice",
   "default": "locked",
   "label": "Changing an answer",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "locked",
     "label": "Locked: first press counts"
    },
    {
     "value": "changeable",
     "label": "Changeable until the time is up (last press counts)"
    }
   ]
  },
  {
   "key": "choice_points",
   "kind": "choice",
   "default": "speed",
   "label": "Points",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "speed",
     "label": "Faster = more points"
    },
    {
     "value": "fixed",
     "label": "Fixed points"
    }
   ]
  },
  {
   "key": "choice_points_max",
   "kind": "int",
   "default": 1000,
   "label": "Speed points: instant right answer",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "choice_points_min",
   "kind": "int",
   "default": 500,
   "label": "Speed points: right answer at the last moment",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "choice_fixed_points",
   "kind": "int",
   "default": 1000,
   "label": "Fixed points for a right answer",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "choice_wrong_penalty",
   "kind": "int",
   "default": 0,
   "label": "Minus points for a wrong answer (0 = none)",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "end_when_all_answered",
   "kind": "bool",
   "default": true,
   "label": "End the time early when everyone has answered",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "choice_reveal",
   "kind": "choice",
   "default": "host",
   "label": "When the time is up",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "host",
     "label": "Wait for the host to reveal the answer"
    },
    {
     "value": "auto",
     "label": "Reveal the answer at once"
    }
   ]
  },
  {
   "key": "show_answer_split",
   "kind": "bool",
   "default": true,
   "label": "After the reveal, show how many picked each answer",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "truefalse_time_s",
   "kind": "int",
   "default": 10,
   "label": "Answer time (seconds)",
   "group": "True / false",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 3,
   "max": 600
  },
  {
   "key": "true_button",
   "kind": "choice",
   "default": "A",
   "label": "Button for TRUE",
   "group": "True / false",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "A",
     "label": "A"
    },
    {
     "value": "B",
     "label": "B"
    },
    {
     "value": "C",
     "label": "C"
    },
    {
     "value": "D",
     "label": "D"
    }
   ]
  },
  {
   "key": "false_button",
   "kind": "choice",
   "default": "B",
   "label": "Button for FALSE",
   "group": "True / false",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "A",
     "label": "A"
    },
    {
     "value": "B",
     "label": "B"
    },
    {
     "value": "C",
     "label": "C"
    },
    {
     "value": "D",
     "label": "D"
    }
   ]
  },
  {
   "key": "number_points",
   "kind": "choice",
   "default": "speed",
   "label": "Points",
   "group": "Closest number",
   "help": "Point values, answer time and minus points: see Multiple choice.",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "speed",
     "label": "Faster = more points"
    },
    {
     "value": "fixed",
     "label": "Fixed points"
    }
   ]
  },
  {
   "key": "number_near_points_pct",
   "kind": "int",
   "default": 50,
   "label": "A range next to the right one: % of the points (0 = none)",
   "group": "Closest number",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100
  },
  {
   "key": "number_auto_ranges",
   "kind": "bool",
   "default": false,
   "label": "Make the A-D ranges automatically when a question has none",
   "group": "Closest number",
   "help": "Even steps around the right number, with the right range in a different place each time.",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "reveal_steps",
   "kind": "int",
   "default": 8,
   "label": "Steps until the picture is clear",
   "group": "Picture reveal",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 2,
   "max": 20
  },
  {
   "key": "reveal_step_s",
   "kind": "int",
   "default": 3,
   "label": "Seconds per step",
   "group": "Picture reveal",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 1,
   "max": 30
  },
  {
   "key": "reveal_points_max",
   "kind": "int",
   "default": 1000,
   "label": "Points for a right answer at the first step",
   "group": "Picture reveal",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "reveal_points_min",
   "kind": "int",
   "default": 200,
   "label": "Points for a right answer at the last step",
   "group": "Picture reveal",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "min": 0,
   "max": 100000
  },
  {
   "key": "reveal_style",
   "kind": "choice",
   "default": "pixels",
   "label": "How the picture shows",
   "group": "Picture reveal",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "pixels",
     "label": "Big pixels that get smaller"
    },
    {
     "value": "tiles",
     "label": "Tiles that uncover one by one"
    }
   ]
  },
  {
   "key": "reveal_keeps_going",
   "kind": "bool",
   "default": true,
   "label": "After a wrong answer the picture keeps getting clearer",
   "group": "Picture reveal",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "teams",
   "kind": "int",
   "default": 0,
   "label": "Teams (0 = no teams, or 2 to 4)",
   "group": "Teams",
   "help": "Each buzzer's glow band shows its team color. A right answer scores for the whole team.",
   "advanced": false,
   "quiz_only": true,
   "round_only": false,
   "min": 0,
   "max": 4
  },
  {
   "key": "team_pick",
   "kind": "choice",
   "default": "host",
   "label": "How players get a team",
   "group": "Teams",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false,
   "choices": [
    {
     "value": "host",
     "label": "The host puts them in teams (new players go to the smallest team)"
    },
    {
     "value": "buttons",
     "label": "Players press A-D in the lobby (A = first team)"
    }
   ]
  },
  {
   "key": "team_names",
   "kind": "text",
   "default": "Red team,Blue team,Yellow team,Green team",
   "label": "Team names (a comma between them)",
   "group": "Teams",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false
  },
  {
   "key": "team_colors",
   "kind": "text",
   "default": "#e0454c,#3d8bfd,#f2c94c,#3a9a57",
   "label": "Team colors",
   "group": "Teams",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false
  },
  {
   "key": "team_choice_score",
   "kind": "choice",
   "default": "sum",
   "label": "Team points for A-D questions",
   "group": "Teams",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "sum",
     "label": "All its members' points added up"
    },
    {
     "value": "average",
     "label": "The members' average (fair for teams of different sizes)"
    },
    {
     "value": "best",
     "label": "Its best member's points"
    }
   ]
  },
  {
   "key": "team_one_buzz",
   "kind": "bool",
   "default": true,
   "label": "One try per team: after a wrong buzz-in answer the whole team sits out",
   "group": "Teams",
   "help": "Off: teammates may buzz again after a wrong answer. A steal always goes to another team.",
   "advanced": false,
   "quiz_only": false,
   "round_only": false
  },
  {
   "key": "round_kind",
   "kind": "choice",
   "default": "normal",
   "label": "Kind of round",
   "group": "Kind of round",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "normal",
     "label": "Normal round"
    },
    {
     "value": "speed",
     "label": "Speed round"
    },
    {
     "value": "wager",
     "label": "Final wager"
    },
    {
     "value": "elimination",
     "label": "Elimination (last one standing)"
    },
    {
     "value": "lightning",
     "label": "Lightning bonus"
    }
   ]
  },
  {
   "key": "speed_round_s",
   "kind": "int",
   "default": 90,
   "label": "Round clock (seconds for the whole round)",
   "group": "Speed round",
   "help": "When it runs out, the round ends and the scoreboard shows.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 10,
   "max": 1800
  },
  {
   "key": "speed_question_s",
   "kind": "int",
   "default": 8,
   "label": "Time per question (seconds)",
   "group": "Speed round",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 3,
   "max": 120
  },
  {
   "key": "speed_points",
   "kind": "int",
   "default": 300,
   "label": "Points for a right answer",
   "group": "Speed round",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 0,
   "max": 100000
  },
  {
   "key": "speed_auto_reveal_s",
   "kind": "int",
   "default": 2,
   "label": "Show the answer for (seconds)",
   "group": "Speed round",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 0,
   "max": 10
  },
  {
   "key": "speed_skip_unanswered",
   "kind": "bool",
   "default": true,
   "label": "Buzz-in: skip the question when nobody buzzes in time",
   "group": "Speed round",
   "help": "Off: a buzz-in question waits for a buzz; only the round clock counts.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true
  },
  {
   "key": "wager_steps",
   "kind": "text",
   "default": "10,25,50,100",
   "label": "Bets for A-D (% of the points, a comma between them)",
   "group": "Final wager",
   "help": "100 = all in. 2 to 4 numbers from 1 to 100. A right answer wins the bet, a wrong answer or no answer loses it.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true
  },
  {
   "key": "wager_bet_time_s",
   "kind": "int",
   "default": 20,
   "label": "Time to bet (seconds)",
   "group": "Final wager",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 3,
   "max": 600
  },
  {
   "key": "wager_no_bet",
   "kind": "choice",
   "default": "zero",
   "label": "A player who doesn't bet in time",
   "group": "Final wager",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "zero",
     "label": "Bets nothing"
    },
    {
     "value": "smallest",
     "label": "Bets the smallest amount (A)"
    }
   ]
  },
  {
   "key": "wager_negative_scores",
   "kind": "bool",
   "default": false,
   "label": "Scores can go below 0",
   "group": "Final wager",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true
  },
  {
   "key": "wager_min_points",
   "kind": "int",
   "default": 0,
   "label": "Bet from at least this many points (0 = off)",
   "group": "Final wager",
   "help": "So players near 0 can still win something back.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 0,
   "max": 100000
  },
  {
   "key": "wager_teams",
   "kind": "choice",
   "default": "team",
   "label": "Teams: who bets",
   "group": "Final wager",
   "help": "Together: the first press of any member counts (the last one when answers can be changed).",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "team",
     "label": "The team bets and answers together (one bet, one answer per team)"
    },
    {
     "value": "each",
     "label": "Every player bets their own points and answers alone"
    }
   ]
  },
  {
   "key": "lives",
   "kind": "int",
   "default": 3,
   "label": "Lives per player",
   "group": "Elimination",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 1,
   "max": 9
  },
  {
   "key": "lose_life_on",
   "kind": "choice",
   "default": "wrong",
   "label": "A player loses a life",
   "group": "Elimination",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "wrong",
     "label": "For a wrong answer"
    },
    {
     "value": "wrong_or_no_answer",
     "label": "For a wrong answer, or no answer to an A-D question"
    }
   ]
  },
  {
   "key": "elimination_end",
   "kind": "choice",
   "default": "last_one",
   "label": "The round ends",
   "group": "Elimination",
   "help": "Teams: the last team with a player left wins. When everyone left would be out at once, nobody loses a life.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "last_one",
     "label": "As soon as one player is left (last one standing)"
    },
    {
     "value": "round_end",
     "label": "After all its questions (the most lives left wins)"
    }
   ]
  },
  {
   "key": "out_players_watch",
   "kind": "bool",
   "default": true,
   "label": "Players who are out just watch (their buzzer goes dark)",
   "group": "Elimination",
   "help": "Off: they keep answering for points, but can't win the round.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true
  },
  {
   "key": "elimination_win_points",
   "kind": "int",
   "default": 500,
   "label": "Points for the winner (0 = none)",
   "group": "Elimination",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 0,
   "max": 100000
  },
  {
   "key": "lightning_player",
   "kind": "choice",
   "default": "leader",
   "label": "Who plays",
   "group": "Lightning bonus",
   "help": "Teams: a whole team plays (the leading team, or the one the host picks); the first press counts.",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "leader",
     "label": "The leader (most points)"
    },
    {
     "value": "host_picks",
     "label": "The host picks a player"
    }
   ]
  },
  {
   "key": "lightning_questions",
   "kind": "int",
   "default": 5,
   "label": "How many questions (from the round's start)",
   "group": "Lightning bonus",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 1,
   "max": 20
  },
  {
   "key": "lightning_time_s",
   "kind": "int",
   "default": 6,
   "label": "Time per question (seconds)",
   "group": "Lightning bonus",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 3,
   "max": 60
  },
  {
   "key": "lightning_start_pot",
   "kind": "int",
   "default": 200,
   "label": "Points for the first right answer (each right answer after it doubles the pot)",
   "group": "Lightning bonus",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 10,
   "max": 100000
  },
  {
   "key": "lightning_wrong",
   "kind": "choice",
   "default": "lose_pot",
   "label": "A wrong answer (or no answer)",
   "group": "Lightning bonus",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "choices": [
    {
     "value": "lose_pot",
     "label": "Ends the bonus, and the pot is lost"
    },
    {
     "value": "keep_pot",
     "label": "Ends the bonus; the player keeps the pot"
    }
   ]
  },
  {
   "key": "lightning_auto_next_s",
   "kind": "int",
   "default": 3,
   "label": "Show the answer for (seconds, 0 = the host moves on)",
   "group": "Lightning bonus",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": true,
   "min": 0,
   "max": 10
  },
  {
   "key": "scoreboard_when",
   "kind": "choice",
   "default": "after_round",
   "label": "Show the scoreboard",
   "group": "Show",
   "help": "",
   "advanced": false,
   "quiz_only": false,
   "round_only": false,
   "choices": [
    {
     "value": "after_round",
     "label": "After each round"
    },
    {
     "value": "after_question",
     "label": "After each question"
    },
    {
     "value": "on_command",
     "label": "Only when the host asks"
    }
   ]
  },
  {
   "key": "join_mode",
   "kind": "choice",
   "default": "press_to_join",
   "label": "How players join",
   "group": "Show",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false,
   "choices": [
    {
     "value": "press_to_join",
     "label": "Press to join; host types names; colors stay"
    },
    {
     "value": "fixed_numbers",
     "label": "Fixed numbers (Player 1-10); names optional"
    }
   ]
  },
  {
   "key": "theme",
   "kind": "text",
   "default": "pixel",
   "label": "Look",
   "group": "Show",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false
  },
  {
   "key": "sounds",
   "kind": "bool",
   "default": true,
   "label": "Sounds",
   "group": "Show",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false
  },
  {
   "key": "volume",
   "kind": "int",
   "default": 80,
   "label": "Volume (%)",
   "group": "Show",
   "help": "",
   "advanced": false,
   "quiz_only": true,
   "round_only": false,
   "min": 0,
   "max": 100
  }
 ],
 "templates": [
  {
   "id": "grand-finale",
   "title": "Grand finale",
   "description": "For solo players: a speed round, an elimination round, a lightning bonus and a final wager on a number. Replace the example questions with your own.",
   "quiz": {
    "format": 1,
    "title": "Grand finale",
    "description": "For solo players: a speed round, an elimination round, a lightning bonus and a final wager on a number. Replace the example questions with your own.",
    "settings": {},
    "rounds": [
     {
      "title": "Speed round",
      "settings": {
       "round_kind": "speed"
      },
      "questions": [
       {
        "id": "q1",
        "type": "truefalse",
        "text": "The Sun is a star.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q2",
        "type": "choice",
        "text": "How many sides does a hexagon have?",
        "options": [
         "5",
         "6",
         "7",
         "8"
        ],
        "correct": "B",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q3",
        "type": "buzz",
        "text": "What is the capital of Italy?",
        "answer": "Rome",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q4",
        "type": "truefalse",
        "text": "Penguins can fly.",
        "correct": false,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q5",
        "type": "choice",
        "text": "Which is the largest animal that has ever lived?",
        "options": [
         "Blue whale",
         "African elephant",
         "T. rex",
         "Giraffe"
        ],
        "correct": "A",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q6",
        "type": "buzz",
        "text": "What colour are emeralds?",
        "answer": "Green",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q7",
        "type": "truefalse",
        "text": "At sea level, water boils at 100 °C.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q8",
        "type": "choice",
        "text": "Which instrument has 88 keys?",
        "options": [
         "Guitar",
         "Violin",
         "Piano",
         "Drums"
        ],
        "correct": "C",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     },
     {
      "title": "Elimination",
      "settings": {
       "round_kind": "elimination"
      },
      "questions": [
       {
        "id": "q9",
        "type": "choice",
        "text": "Which planet is known as the Red Planet?",
        "options": [
         "Venus",
         "Mars",
         "Jupiter",
         "Saturn"
        ],
        "correct": "B",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q10",
        "type": "choice",
        "text": "What is the hardest natural material?",
        "options": [
         "Gold",
         "Iron",
         "Diamond",
         "Quartz"
        ],
        "correct": "C",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q11",
        "type": "choice",
        "text": "Which ocean lies between Europe and North America?",
        "options": [
         "Atlantic",
         "Pacific",
         "Indian",
         "Arctic"
        ],
        "correct": "A",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q12",
        "type": "choice",
        "text": "Who painted the Mona Lisa?",
        "options": [
         "Michelangelo",
         "Leonardo da Vinci",
         "Raphael",
         "Vincent van Gogh"
        ],
        "correct": "B",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q13",
        "type": "choice",
        "text": "Which gas do plants take from the air to make their food?",
        "options": [
         "Oxygen",
         "Nitrogen",
         "Carbon dioxide",
         "Helium"
        ],
        "correct": "C",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q14",
        "type": "choice",
        "text": "In which country are the pyramids of Giza?",
        "options": [
         "Mexico",
         "Peru",
         "Greece",
         "Egypt"
        ],
        "correct": "D",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     },
     {
      "title": "Lightning bonus",
      "settings": {
       "round_kind": "lightning"
      },
      "questions": [
       {
        "id": "q15",
        "type": "truefalse",
        "text": "A spider has eight legs.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q16",
        "type": "truefalse",
        "text": "Lightning never strikes the same place twice.",
        "correct": false,
        "notes": "Tall buildings are hit many times a year",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       },
       {
        "id": "q17",
        "type": "choice",
        "text": "What is 7 × 8?",
        "options": [
         "54",
         "56",
         "58",
         "64"
        ],
        "correct": "B",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q18",
        "type": "truefalse",
        "text": "The Pacific is the largest ocean.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q19",
        "type": "choice",
        "text": "Which is the largest planet?",
        "options": [
         "Saturn",
         "Neptune",
         "Jupiter",
         "Uranus"
        ],
        "correct": "C",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     },
     {
      "title": "Final wager",
      "settings": {
       "round_kind": "wager"
      },
      "questions": [
       {
        "id": "q20",
        "type": "number",
        "text": "In which year did the Titanic sink?",
        "answer": 1912,
        "ranges": [
         {
          "from": null,
          "to": 1899
         },
         {
          "from": 1900,
          "to": 1909
         },
         {
          "from": 1910,
          "to": 1919
         },
         {
          "from": 1920,
          "to": null
         }
        ],
        "category": "History",
        "notes": "April 1912, on its first voyage",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       }
      ]
     }
    ]
   }
  },
  {
   "id": "kids-party",
   "title": "Kids' party quiz",
   "description": "Easy questions, longer answer times, no minus points, fixed points for multiple choice.",
   "quiz": {
    "format": 1,
    "title": "Kids' party quiz",
    "description": "Easy questions, longer answer times, no minus points, fixed points for multiple choice.",
    "settings": {
     "choice_time_s": 30,
     "truefalse_time_s": 15,
     "choice_points": "fixed",
     "answer_countdown_s": 10,
     "wrong_answer": "reopen_all"
    },
    "rounds": [
     {
      "title": "Animals",
      "questions": [
       {
        "id": "q1",
        "type": "buzz",
        "text": "What sound does a cow make?",
        "answer": "Moo",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q2",
        "type": "choice",
        "text": "Which animal has a very long neck?",
        "options": [
         "Giraffe",
         "Pig",
         "Duck",
         "Mouse"
        ],
        "correct": "A",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q3",
        "type": "truefalse",
        "text": "Penguins can fly.",
        "correct": false,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     },
     {
      "title": "Colours and shapes",
      "questions": [
       {
        "id": "q4",
        "type": "buzz",
        "text": "How many sides does a triangle have?",
        "answer": "Three",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q5",
        "type": "choice",
        "text": "What colour is a ripe banana?",
        "options": [
         "Blue",
         "Yellow",
         "Red"
        ],
        "correct": "B",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q6",
        "type": "truefalse",
        "text": "The sky is green.",
        "correct": false,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     }
    ]
   }
  },
  {
   "id": "mixed-quiz",
   "title": "Mixed quiz night",
   "description": "Three rounds: buzz-in, multiple choice and true / false. Replace the example questions with your own.",
   "quiz": {
    "format": 1,
    "title": "Mixed quiz night",
    "description": "Three rounds: buzz-in, multiple choice and true / false. Replace the example questions with your own.",
    "settings": {},
    "rounds": [
     {
      "title": "Round 1: Buzz in",
      "questions": [
       {
        "id": "q1",
        "type": "buzz",
        "text": "Which planet in our solar system has the most moons?",
        "answer": "Saturn",
        "notes": "Also accept: the ringed planet",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       },
       {
        "id": "q2",
        "type": "buzz",
        "text": "What is the capital of Australia?",
        "answer": "Canberra",
        "notes": "Not Sydney!",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       },
       {
        "id": "q3",
        "type": "buzz",
        "text": "How many legs does a spider have?",
        "answer": "Eight",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     },
     {
      "title": "Round 2: Multiple choice",
      "questions": [
       {
        "id": "q4",
        "type": "choice",
        "text": "Which of these animals can sleep standing up?",
        "options": [
         "Horse",
         "Cat",
         "Rabbit",
         "Dolphin"
        ],
        "correct": "A",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q5",
        "type": "choice",
        "text": "Which colour do you get by mixing blue and yellow?",
        "options": [
         "Purple",
         "Green",
         "Orange",
         "Brown"
        ],
        "correct": "B",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q6",
        "type": "choice",
        "text": "Which is the largest ocean?",
        "options": [
         "Atlantic",
         "Indian",
         "Pacific",
         "Arctic"
        ],
        "correct": "C",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     },
     {
      "title": "Round 3: True / false",
      "questions": [
       {
        "id": "q7",
        "type": "truefalse",
        "text": "A group of flamingos is called a flamboyance.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q8",
        "type": "truefalse",
        "text": "The Great Wall of China can be seen from the Moon with the naked eye.",
        "correct": false,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q9",
        "type": "truefalse",
        "text": "Bananas are berries.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     }
    ]
   }
  },
  {
   "id": "team-quiz-night",
   "title": "Team quiz night",
   "description": "Two teams, with steals. Buzz-in with a picture reveal, closest number and a final wager. Replace the example questions with your own.",
   "quiz": {
    "format": 1,
    "title": "Team quiz night",
    "description": "Two teams, with steals. Buzz-in with a picture reveal, closest number and a final wager. Replace the example questions with your own.",
    "settings": {
     "teams": 2,
     "wrong_answer": "steal_next"
    },
    "rounds": [
     {
      "title": "Round 1: Buzz in",
      "questions": [
       {
        "id": "q1",
        "type": "buzz",
        "text": "What is the largest planet in our solar system?",
        "answer": "Jupiter",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q2",
        "type": "buzz",
        "text": "Which country gave the Statue of Liberty to the United States?",
        "answer": "France",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q3",
        "type": "buzz",
        "text": "How many players does one football (soccer) team have on the pitch?",
        "answer": "Eleven",
        "notes": "Also accept: 11",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       },
       {
        "id": "q4",
        "type": "picture_reveal",
        "text": "What is in the picture?",
        "answer": "A lighthouse",
        "picture": "media/lighthouse.jpg",
        "notes": "The picture starts blurry and gets clearer. Buzz in when you know it!",
        "sound": null,
        "points": null,
        "time": null
       }
      ]
     },
     {
      "title": "Round 2: Closest number",
      "questions": [
       {
        "id": "q5",
        "type": "number",
        "text": "In which year did the first person walk on the Moon?",
        "answer": 1969,
        "ranges": [
         {
          "from": null,
          "to": 1959
         },
         {
          "from": 1960,
          "to": 1969
         },
         {
          "from": 1970,
          "to": 1979
         },
         {
          "from": 1980,
          "to": null
         }
        ],
        "notes": "Apollo 11, July 1969",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       },
       {
        "id": "q6",
        "type": "number",
        "text": "How many bones are in the adult human body?",
        "answer": 206,
        "ranges": [
         {
          "from": null,
          "to": 149
         },
         {
          "from": 150,
          "to": 179
         },
         {
          "from": 180,
          "to": 199
         },
         {
          "from": 200,
          "to": null
         }
        ],
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q7",
        "type": "number",
        "text": "How many keys does a standard piano have?",
        "answer": 88,
        "ranges": [
         {
          "from": null,
          "to": 69
         },
         {
          "from": 70,
          "to": 79
         },
         {
          "from": 80,
          "to": 89
         },
         {
          "from": 90,
          "to": null
         }
        ],
        "notes": "52 white keys and 36 black keys",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null
       }
      ]
     },
     {
      "title": "Final wager",
      "settings": {
       "round_kind": "wager"
      },
      "questions": [
       {
        "id": "q8",
        "type": "choice",
        "text": "Which is the smallest country in the world?",
        "options": [
         "Monaco",
         "Vatican City",
         "San Marino",
         "Liechtenstein"
        ],
        "correct": "B",
        "category": "Geography",
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     }
    ]
   },
   "media_js": "template-media/team-quiz-night.js"
  },
  {
   "id": "true-false-quickfire",
   "title": "True / false quickfire",
   "description": "One fast round of true / false questions with short answer times. Good as a warm-up.",
   "quiz": {
    "format": 1,
    "title": "True / false quickfire",
    "description": "One fast round of true / false questions with short answer times. Good as a warm-up.",
    "settings": {
     "truefalse_time_s": 7,
     "scoreboard_when": "after_round"
    },
    "rounds": [
     {
      "title": "Quickfire",
      "questions": [
       {
        "id": "q1",
        "type": "truefalse",
        "text": "Octopuses have three hearts.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q2",
        "type": "truefalse",
        "text": "Lightning never strikes the same place twice.",
        "correct": false,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q3",
        "type": "truefalse",
        "text": "Honey never goes bad.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q4",
        "type": "truefalse",
        "text": "Goldfish only remember things for three seconds.",
        "correct": false,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       },
       {
        "id": "q5",
        "type": "truefalse",
        "text": "The Eiffel Tower is taller in summer than in winter.",
        "correct": true,
        "picture": null,
        "sound": null,
        "points": null,
        "time": null,
        "notes": ""
       }
      ]
     }
    ]
   }
  }
 ],
 "themes": {
  "pixel": {
   "name": "Pixel arcade",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "arcade": {
   "name": "Neon arcade",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "aurora": {
   "name": "Northern lights",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "blueprint": {
   "name": "Blueprint",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "brutalist": {
   "name": "Brutalist",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "chalkboard": {
   "name": "Chalkboard",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "christmas": {
   "name": "Christmas evening",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "deco": {
   "name": "Art Deco gala",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "primetime": {
   "name": "Big prime-time show",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  },
  "studio": {
   "name": "Modern studio",
   "answers": {
    "A": {
     "color": "#d9822b",
     "shape": "star"
    },
    "B": {
     "color": "#1f9fbf",
     "shape": "hexagon"
    },
    "C": {
     "color": "#b8326f",
     "shape": "heart"
    },
    "D": {
     "color": "#3a9a57",
     "shape": "plus"
    }
   }
  }
 },
 "palette": [
  {
   "name": "red",
   "color": "#e0454c"
  },
  {
   "name": "orange",
   "color": "#e8912a"
  },
  {
   "name": "yellow",
   "color": "#e6c843"
  },
  {
   "name": "green",
   "color": "#7cc444"
  },
  {
   "name": "teal",
   "color": "#2fc7b0"
  },
  {
   "name": "blue",
   "color": "#3f9de0"
  },
  {
   "name": "purple",
   "color": "#9473e6"
  },
  {
   "name": "pink",
   "color": "#e05fb4"
  },
  {
   "name": "white",
   "color": "#e8e8ea"
  },
  {
   "name": "tan",
   "color": "#c99563"
  }
 ],
 "columns": [
  "round",
  "round kind",
  "type",
  "question",
  "answer",
  "A",
  "B",
  "C",
  "D",
  "correct",
  "points",
  "time",
  "picture",
  "sound",
  "category",
  "notes"
 ],
 "picture_ext": [
  ".jpg",
  ".jpeg",
  ".png",
  ".gif",
  ".webp",
  ".svg"
 ],
 "sound_ext": [
  ".mp3",
  ".ogg",
  ".wav",
  ".m4a"
 ],
 "ai": {
  "examples": {
   "buzz": [
    "Round 1",
    "normal",
    "buzz",
    "Which planet in our solar system has the most moons?",
    "Saturn",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "About 270 moons, and more keep being found"
   ],
   "choice": [
    "Round 1",
    "normal",
    "choice",
    "Which of these animals can sleep standing up?",
    "",
    "Horse",
    "Cat",
    "Rabbit",
    "Dolphin",
    "A",
    "",
    "",
    "",
    "",
    "",
    ""
   ],
   "truefalse": [
    "Round 1",
    "normal",
    "truefalse",
    "A group of flamingos is called a flamboyance.",
    "",
    "",
    "",
    "",
    "",
    "true",
    "",
    "",
    "",
    "",
    "",
    ""
   ],
   "number": [
    "Round 1",
    "normal",
    "number",
    "How many bones are in the adult human body?",
    "206",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    ""
   ]
  },
  "special_examples": {
   "buzz": [
    "",
    "",
    "buzz",
    "What is the capital of Italy?",
    "Rome",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    ""
   ],
   "choice": [
    "",
    "",
    "choice",
    "How many sides does a hexagon have?",
    "",
    "5",
    "6",
    "7",
    "8",
    "B",
    "",
    "",
    "",
    "",
    "",
    ""
   ],
   "truefalse": [
    "",
    "",
    "truefalse",
    "The Sun is a star.",
    "",
    "",
    "",
    "",
    "",
    "true",
    "",
    "",
    "",
    "",
    "",
    ""
   ],
   "number": [
    "",
    "",
    "number",
    "How many keys does a standard piano have?",
    "88",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    ""
   ]
  },
  "wager_examples": {
   "choice": [
    "Final wager",
    "wager",
    "choice",
    "Which is the smallest country in the world?",
    "",
    "Monaco",
    "Vatican City",
    "San Marino",
    "Liechtenstein",
    "B",
    "",
    "",
    "",
    "",
    "Geography",
    ""
   ],
   "truefalse": [
    "Final wager",
    "wager",
    "truefalse",
    "Mount Everest is the highest mountain above sea level.",
    "",
    "",
    "",
    "",
    "",
    "true",
    "",
    "",
    "",
    "",
    "Geography",
    ""
   ],
   "number": [
    "Final wager",
    "wager",
    "number",
    "In which year did the Titanic sink?",
    "1912",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "",
    "History",
    ""
   ]
  },
  "levels": [
   {
    "id": "kids-young",
    "label": "Kids 6-9: very easy",
    "prompt": "children aged 6 to 9, very easy"
   },
   {
    "id": "kids",
    "label": "Kids 10-13: easy",
    "prompt": "children aged 10 to 13, easy"
   },
   {
    "id": "family",
    "label": "Family: mixed ages",
    "prompt": "a family with mixed ages, mostly easy with a few harder ones"
   },
   {
    "id": "adults-easy",
    "label": "Adults: easy",
    "prompt": "adults, easy"
   },
   {
    "id": "adults",
    "label": "Adults: medium",
    "prompt": "adults, medium difficulty"
   },
   {
    "id": "adults-hard",
    "label": "Adults: hard",
    "prompt": "adults, hard"
   },
   {
    "id": "experts",
    "label": "Experts: very hard",
    "prompt": "experts on the topic, very hard"
   }
  ],
  "specials": [
   {
    "id": "speed",
    "label": "Speed",
    "count": 10,
    "title": "Speed round",
    "prompt": "a speed round: quick questions with short answers"
   },
   {
    "id": "elimination",
    "label": "Elimination",
    "count": 8,
    "title": "Elimination",
    "prompt": "an elimination round (players lose lives for wrong answers)"
   },
   {
    "id": "lightning",
    "label": "Lightning",
    "count": 5,
    "title": "Lightning bonus",
    "prompt": "a lightning bonus: one player answers quick questions in a row (no picture questions)"
   },
   {
    "id": "wager",
    "label": "Final wager",
    "count": 1,
    "title": "Final wager",
    "prompt": "the final wager: players bet points on one last A-D question; give it a short category (shown while they bet, like \"Space\")"
   }
  ],
  "default_types": [
   "buzz",
   "choice",
   "truefalse"
  ],
  "ad_types": [
   "choice",
   "truefalse",
   "number"
  ],
  "languages": [
   "English",
   "Danish",
   "German",
   "Swedish",
   "Norwegian",
   "Dutch",
   "French",
   "Spanish"
  ],
  "rules": [
   "Questions are shown on a big screen, so keep them short (about 120 characters at most).",
   "Facts must be correct and have one clear answer. No trick questions.",
   "Multiple choice: 2 to 4 options, exactly one right; vary which letter is right.",
   "Notes are only seen by the host: other answers to accept, or a short fun fact.",
   "If a picture or a sound clip would make a question better, describe it as a media idea (what to show or play). Never invent file names."
  ],
  "max_questions": 40,
  "max_rounds": 8
 }
};
