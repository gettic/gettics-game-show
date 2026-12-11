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
   "advanced": false
  },
  {
   "key": "answer_countdown_s",
   "kind": "int",
   "default": 5,
   "label": "Countdown length (seconds)",
   "group": "Buzz-in",
   "help": "",
   "advanced": false,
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
   "min": 0,
   "max": 600
  },
  {
   "key": "show_next_in_line",
   "kind": "bool",
   "default": true,
   "label": "Show 'next in line' with time gaps after a buzz",
   "group": "Buzz-in",
   "help": "",
   "advanced": false
  },
  {
   "key": "decision_window_ms",
   "kind": "int",
   "default": 30,
   "label": "Extra wait to find the fastest buzz (ms)",
   "group": "Buzz-in",
   "help": "",
   "advanced": true,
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
   "advanced": false
  },
  {
   "key": "choice_reveal",
   "kind": "choice",
   "default": "host",
   "label": "When the time is up",
   "group": "Multiple choice",
   "help": "",
   "advanced": false,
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
   "advanced": false
  },
  {
   "key": "truefalse_time_s",
   "kind": "int",
   "default": 10,
   "label": "Answer time (seconds)",
   "group": "True / false",
   "help": "",
   "advanced": false,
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
   "key": "scoreboard_when",
   "kind": "choice",
   "default": "after_round",
   "label": "Show the scoreboard",
   "group": "Show",
   "help": "",
   "advanced": false,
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
   "default": "primetime",
   "label": "Look",
   "group": "Show",
   "help": "",
   "advanced": false
  },
  {
   "key": "sounds",
   "kind": "bool",
   "default": true,
   "label": "Sounds",
   "group": "Show",
   "help": "",
   "advanced": false
  },
  {
   "key": "volume",
   "kind": "int",
   "default": 80,
   "label": "Volume (%)",
   "group": "Show",
   "help": "",
   "advanced": false,
   "min": 0,
   "max": 100
  }
 ],
 "templates": [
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
  "examples": [
   [
    "Round 1",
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
    "Also accept: the ringed planet"
   ],
   [
    "Round 1",
    "choice",
    "Which of these animals can sleep standing up?",
    "",
    "Horse",
    "Cat",
    "Rabbit",
    "Dolphin",
    "A",
    "",
    "20",
    "",
    "",
    ""
   ],
   [
    "Round 1",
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
    ""
   ]
  ],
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
