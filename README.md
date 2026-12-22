![CURIO: play, learn or make something in Telegram instead of scrolling](docs/media/cover.jpg)

# CURIO

A Telegram bot for students who are bored and about to scroll. The AI runs the activity inside the chat: quizzes, mini-lessons, riddles, shared stories. Messages are short, answers are a tap away, and the mascot sends memes. It records the pilot metrics as people use it.

It speaks Kazakh, Russian and English. It starts in the language of the person's Telegram app; they can switch on the first screen or with `/language`.

Try it: [join the pilot](https://t.me/curio_innotech_bot?start=866eb3e1f790). New people can get in only through this link.

## Demo

[![CURIO demo: from "I'm bored" to a riddle, a rating and a streak](docs/media/curio-demo.gif)](docs/media/curio-demo.mp4)

[Watch it in full quality with sound](docs/media/curio-demo.mp4) (37 seconds).

| Consent first | A warm-up right away | Play in the chat | Streaks and badges | In Kazakh |
|---|---|---|---|---|
| ![Consent screen with a meme](docs/media/consent.jpg) | ![Two facts and a lie](docs/media/hook.jpg) | ![A riddle in the chat](docs/media/play.jpg) | ![Progress and badges](docs/media/progress.jpg) | ![Mood menu in Kazakh](docs/media/kazakh.jpg) |

These are drawn mock-ups, not screen recordings: the menus and messages use the bot's own texts, while the AI replies and progress numbers are examples.

## Pilot results

**Telegram.** Of 17 participants, 16 started at least one session. The bot recorded **18 completed sessions** in total. Eleven participants replied at least once, and five replied three or more times. Admin accounts were excluded.

**Usefulness and return.** Six of eight ratings were 4 or 5 out of 5 (75%). When asked if they would use CURIO again, four people chose “maybe” and one chose “no”. These five answers tell us how people felt, but they cannot establish how many will return.

**Google Forms.** We received **21 anonymous survey responses**. Thirteen respondents reported spending more than five hours a day on social media. We could not match individual responses to Telegram sessions, so we report the two counts separately.

## Team

A student project from INNOTECH, Almaty.

- **Anuar**: the first prototype and the pitch
- **Temirlan**: this version and its deployment
- **Bauyrzhan**, **Arsen**, **Aruna**: team members

The code was written with [Claude Code](https://claude.com/claude-code).

## Run it locally

You need Python 3.10 or newer.

1. Create a bot with [@BotFather](https://t.me/BotFather) and copy its token.
2. Get an API key for one AI provider: Claude in the [Claude Console](https://platform.claude.com) (paid), or Gemini in [AI Studio](https://aistudio.google.com) (has a free tier). Set `AI_PROVIDER` to match.
3. Windows: double-click `run.bat`. The first run installs everything and opens `.env` for you to fill in. Run it again after saving.

   macOS and Linux:

   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env   # then fill it in
   python bot.py
   ```
4. Send `/myid` to the bot, put the number in `ADMIN_IDS`, and restart.

Only one copy of the bot can run per token. `Conflict: terminated by other getUpdates request` means another copy is still running somewhere.

## Admin commands

- `/stats` shows the three indicators against their thresholds, without admins' own sessions. `/stats all` includes them.
- `/invite` shows the link for joining. With `INVITE_CODE` set, nobody can join without it.
- `/export` sends `users.csv`, `sessions.csv` and `events.csv`.

| Indicator | Measured as | Success | Iterate | Rethink |
|---|---|---|---|---|
| Usefulness | rated sessions with 4–5 | ≥70% | 50–69% | <50% |
| Engagement | finished sessions with 3+ messages | ≥60% | 40–59% | <40% |
| Return | participants active on 3+ days | ≥50% | 30–49% | <30% |

The thresholds are in `stats_text` in `texts.py`.

Every day at `DIGEST_HOUR` (Almaty time) admins get a summary of the day. After a rating of 1–3 the bot asks why; `/stats` counts the answers.

`TOTAL_DAILY_LIMIT` caps AI replies for everyone together, and with them the bill. Admins get a message when it is reached.

`/stats` also shows how many people tried an activity (wrote or tapped at least one answer; goal 20), how many would use CURIO again (asked once, after the first rated session) and how often it replaced scrolling (asked after later sessions).

A tap on an answer button counts as a message, so Engagement is not comparable with data from versions that had no answer buttons. Half of the sessions get a sustainability angle (`SUSTAINABLE_SHARE` in `handlers.py`; 30% in earlier versions).

## The first minute

Everything before the first game is there to keep people from leaving:

1. One consent screen in the person's language.
2. A warm-up: two facts and a lie (`hooks.json`). It needs no AI, so the answer is instant.
3. A mood, then three ideas on buttons. Interests are optional and live in the mood menu.

The model ends a message with `[[answer | answer]]` to get answer buttons and with `((win))`, `((fail))` or `((wow))` to get a meme; `unpack` in `ai.py` reads both. Memes are in `memes/`, one file per language, and appear at most once in four messages. `MEMES=off` turns them off.

## Coming back

Streaks, badges (`/me`), the challenge of the day (`challenges.json`) and a daily reminder (`/remind`, at `REMIND_HOUR`) encourage people to come back. Reminders are opt-in, skip days when the person has already been in, and switch themselves off when three in a row go unanswered.

These features raise the Return indicator, so report it as return with them. Set `STREAKS=off` to measure natural return.

## Data

Stored: a salted hash of the Telegram ID, language, interests, button presses, message counts and ratings. Message texts and names are not stored. The Telegram ID itself is stored only for people who switch reminders on, encrypted, until they switch them off. Conversations are kept in memory, so a restart ends open sessions. Messages are sent to the AI provider; the consent text says so.

## Deploy to a server with Docker

From the bot's folder, with `.env` filled in:

```bash
bash deploy/run.sh              # install or update
bash deploy/run.sh --restart    # after editing .env
bash deploy/run.sh --rollback   # previous image
```

The container is named `curio-bot` and starts again after a crash or a reboot. The database is `data/curio.db`; the script sets `DB_PATH` itself.

## Privacy and protection

- The hash and the encryption depend on `UID_SALT`, so a leaked database does not reveal anyone. Whoever has both the database and `.env` can check whether a known Telegram ID is in it: this is pseudonymous data, not perfectly anonymous.
- `/export` replaces people with random numbers that change every time and cuts times to the hour.
- Emails, usernames, phone, card and IIN numbers are cut out of messages before they reach the AI provider. Names and other details in free text are not detected.
- The bot keeps a copy from its last start and 7 daily copies in `data/backups/`. `/delete` erases the person from all of them.
- More than 25 actions a minute mutes a person for 5 minutes.

## Deploy to Railway

1. Push this folder to a GitHub repository. `.env` is ignored by git; keep it that way.
2. In Railway, create a project from the repository. It builds from the `Dockerfile`.
3. Attach a volume mounted at `/data` and set `DB_PATH=/data/curio.db`. Without it, every redeploy erases the pilot data.
4. Add the other variables from `.env` and use one replica.
5. Stop the local copy.

## AI provider

`AI_PROVIDER` is `claude` or `gemini`; the consent text changes with it. `AI_MODELS` is the list of models to try in order. Naming the same model twice gives it a second attempt before the bot falls back to `fallback.json`.

## Languages

Texts are in `locales.py`, warm-ups in `hooks.json`, offline activities in `fallback.json`, pictures in `memes/`, and the language instruction for the model in `ai.py` (`LANGUAGE`). To add a language, extend all five; the tests check that every language has the same texts.

## Tests

```bash
python -m unittest discover tests
```

They use a fake Telegram and a fake AI, so no keys are needed.

## License

[MIT](LICENSE)
