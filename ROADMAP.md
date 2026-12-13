# Roadmap

What we have made so far, and what we plan to do next. There are no dates: the lists are in rough order, top first.
Plans can change.

**Where we are:** the software, firmware and case designs are written and tested on a PC. Nothing has run on real
hardware yet. That is the next big step.

## Done

### v0.1.0
- Hub software: the big show screen, the host page for your phone and the quiz editor
- Question types: buzz-in, multiple choice A-D, true/false, picture and sound
- Every game rule is a setting per quiz, with a sensible default
- Spreadsheet import and quiz templates
- Make quizzes with AI (optional): copy and paste with any AI chat, or your own Anthropic API key
- Hub updates from the host page or a USB stick
- Firmware for the buzzers and the hub radio
- Case designs: the handheld buzzer and the hub box

### v0.2.0
- Step-by-step build guides with pictures
- Release files built and signed on GitHub
- 7 new looks for the big screen
- Switch off and restart buttons for the hub

### v0.3.0 (next release, being finished)
- New question types: closest number and picture reveal
- New kinds of round: speed round, final wager, elimination and lightning bonus
- Teams, steal points, and rules per round
- 2 new looks: Pixel arcade (the new default) and Chalkboard
- The spreadsheet import and the AI quiz maker know the new types and rounds
- 2 new templates: "Team quiz night" and "Grand finale"
- Closest number answers can have up to 4 decimals
- A signal test per buzzer on the host page
- USB-C charging on the buzzers
- Better range: a hub radio with an external antenna, and a slightly taller buzzer so nothing covers its antenna
- The hub radio can have a CP2102 or a CH340 USB chip
- A faster show page and smaller updates

## Now
- Getting the parts for the first real set: the hub and 4 buzzers
- Fine-tuning the buzzer and hub cases once the real boards are here

## Next
- First run on real hardware: print the cases, build the hub and 4 buzzers, fix what turns up
- Check the ready-made Pi images on a real Raspberry Pi 3
- Range and battery tests in a real room
- A nicer-looking hub case (rounded edges, flush front) after the first test print
- A button on the host page to update the buzzers over Wi-Fi
- The rest of the buzzers, up to 10

## Later / ideas
- More looks for the big screen
- A long range radio mode for big halls
- A small ready-made circuit board, so a buzzer is mostly plug-in
- A separate host control box with its own keys and screen

Have an idea or found a bug? Open an [issue](https://github.com/gettic/gettics-game-show/issues).
