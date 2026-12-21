"""Everything the bot says by itself, in every supported language.

Each language must have the same keys and placeholders; tests/test_bot.py checks that.
"""

LANGUAGES = {"kk": "Қазақша", "ru": "Русский", "en": "English"}
DEFAULT = "en"

# Shown before a language is known.
CHOOSE = "Тілді таңдаңыз\nВыберите язык\nChoose your language"

EN = {
    "bored": "😴 I'm bored",
    "placeholder": "Write me anything…",
    "yes_in": "✅ I'm in", "no_thanks": "No thanks", "done": "Done",
    "else": "🔁 Something else", "finish": "✅ Finish",
    "delete_yes": "Delete everything", "delete_no": "Keep it",
    "interests": {
        "science": "🔬 Science", "tech": "💻 Tech", "history": "🏛 History", "art": "🎨 Art",
        "music": "🎵 Music", "film": "🎬 Films", "books": "📚 Books", "psychology": "🧠 Psychology",
        "games": "🎲 Games", "sport": "⚽ Sport", "food": "🍜 Food", "nature": "🌿 Nature",
    },
    "moods": {
        "learn": "🧠 Learn something", "explore": "🗺 Explore", "create": "🎨 Create",
        "relax": "🌙 Relax", "fun": "🎉 Have fun",
    },
    "times": {"10": "10 min", "30": "30 min", "60+": "60+ min"},
    "replaced": {"yes": "Yes", "partly": "Partly", "no": "No"},
    "reasons": {"boring": "Boring", "hard": "Too hard", "time": "No time", "wrong": "AI got it wrong", "other": "Something else"},
    "challenge": "⚡ Challenge of the day",
    "invite_only": "CURIO is open by invitation for now. Ask the team for a link and open it to join.",
    "ask_reason": "Thanks for being honest! What went wrong?",
    "slow_down": "Whoa, that's fast! 😅 Let's pause for {minutes} minutes.",
    "limit_all": "So many people are here today that I've run out of energy 🔋 Come back tomorrow!",
    "digest": "🌙 CURIO today\n\nPeople: {people} (new: {joined})\nSessions: {sessions}\nMessages: {messages}\nAverage rating: {rating} (ratings: {rated})\nAI failures: {failures}\nAI replies, admins included: {replies} of {limit}",
    "limit_alert": "⚠️ CURIO has used all {limit} AI replies for today. It will answer again after midnight, Almaty time. To raise the limit, change TOTAL_DAILY_LIMIT.",
    "badges": {"first": "🌱 First step: first session", "sessions10": "💬 Regular: 10 sessions", "streak3": "🔥 Warmed up: 3 days in a row", "streak7": "🚀 Unstoppable: 7 days in a row", "challenges5": "⚡ Challenger: 5 challenges", "moods5": "🧭 Explorer: all 5 moods"},
    "streak": "🔥 Days in a row: {days}. Keep it going!",
    "streak_first": "🔥 Day 1 of your streak. Come back tomorrow to make it 2!",
    "new_badge": "🏅 New badge!\n{badges}",
    "progress": "📈 Your progress\n\n🔥 Days in a row: {streak} (best: {best})\n💬 Sessions: {sessions}\n⚡ Challenges: {challenges}\n\nBadges ({have}/{all}):\n{badges}",
    "remind_offer": "Want a nudge once a day at {hour}:00 if you haven't dropped by? For that I need to store your Telegram ID, encrypted. Turning reminders off erases it.",
    "remind_yes": "🔔 Remind me",
    "remind_off": "🔕 Turn off reminders",
    "remind_on_done": "Done! I'll write at {hour}:00 on days you haven't been here. To turn it off, send /remind.",
    "remind_off_done": "Reminders are off, and your Telegram ID is erased.",
    "remind_status": "Reminders are on: once a day at {hour}:00 if you haven't been here.",
    "reminder": "Bored yet? 👀 Today's challenge is waiting.",
    "reminder_streak": "🔥 Your streak is {days}, and it ends at midnight. Five minutes is enough!",
    "reminder_last": "You seem busy, so I won't remind you any more. To turn reminders back on, send /remind.",
    "providers": {
        "gemini": "Google Gemini; on its free tier Google may use the messages to improve its products",
        "claude": "Anthropic's Claude",
    },
    "consent": """Hi, I'm CURIO 👋

When you're bored and about to open the feed, open me instead. I'll play, teach, or make something with you right here in the chat.

I'm also a student research project, so before we start:
• I save which buttons you press, how many messages you send, your ratings and your language, under an anonymous ID.
• I don't save your name or what you write.
• Your messages are sent to an AI service ({provider}) to generate replies, so please don't share private information.
• You can stop any time, and /delete erases your data.

Would you like to take part?""",
    "declined": "No problem! Nothing was saved. If you change your mind, send /start.",
    "pick_interests": "What are you into? Pick as many as you like, then tap Done.",
    "ready": "All set! Tap “😴 I'm bored” whenever you're about to scroll, or just write me anything.",
    "language_set": "Done, we'll speak English from now on.",
    "pick_mood": "What are you in the mood for?",
    "pick_time": "How much time do you have?",
    "rate": "Nice one! How worthwhile was that? (1 = meh, 5 = loved it)",
    "rate_idle": "Looks like you got busy, so I wrapped up our session. How worthwhile was it? (1 = meh, 5 = loved it)",
    "rated": "Your rating: {stars}",
    "ask_replaced": "Thanks! Did CURIO replace scrolling this time?",
    "thanks": "Got it, thank you! 💛 I'm here next time you're bored.",
    "session_over": "This session has already ended. Tap “😴 I'm bored” to start a new one.",
    "text_only": "I can only read text for now. Tell me in words?",
    "too_long": "That's a bit long for me. Can you keep it under 1000 characters?",
    "limit": "We've talked a lot today! 🙌 Let's take a break and continue tomorrow.",
    "unknown_command": "I don't know that command. Try /help.",
    "my_id": "Your Telegram ID: {id}",
    "delete_ask": "Delete all your data? This can't be undone.",
    "deleted": "Done, all your data is erased. Send /start if you want to come back.",
    "offline": "My AI brain is overloaded right now, so here's one from my own stash:\n\n{question}\n\nWhat's your answer?",
    "offline_answer": "The answer: {answer}\n\n",
    "help": """CURIO is an AI companion for the moments when you'd normally open TikTok.

HOW IT WORKS
1. Tap “😴 I'm bored”
2. Pick a mood and how much time you have
3. I offer three ideas, you answer with a number, and we do it right here in the chat
You can also skip the buttons and just write to me.

MOODS
🧠 Learn something: mini-lessons and quizzes
🗺 Explore: places, cultures and the city
🎨 Create: stories, ideas and challenges
🌙 Relax: slow, calm activities
🎉 Have fun: riddles, games and silly debates

BUTTONS
🔁 Something else: switch to a different activity
✅ Finish: end the session and rate it
If you go quiet for {idle} minutes, I end the session myself.

COMMANDS
/start: begin
/challenge: challenge of the day
/me: your streak and badges
/remind: daily reminder on or off
/language: change the language
/interests: change what you're into
/help: this message
/myid: show your Telegram ID
/delete: erase all your data

PRIVACY
I save button presses, message counts, ratings and your language under an anonymous ID. I don't save your name or your messages. If you turn on reminders, I also store your Telegram ID until you turn them off. The AI service does receive your messages to write replies, so keep private things private.

I can get facts wrong. If something matters, double-check it.""",
    "commands": {
        "me": "Your streak and badges", "remind": "Daily reminder",
        "challenge": "Challenge of the day",
        "start": "Begin", "language": "Change the language", "interests": "Change your interests",
        "help": "How CURIO works", "delete": "Erase your data",
    },
}

RU = {
    "bored": "😴 Мне скучно",
    "placeholder": "Напиши что угодно…",
    "yes_in": "✅ Участвую", "no_thanks": "Нет, спасибо", "done": "Готово",
    "else": "🔁 Другое", "finish": "✅ Закончить",
    "delete_yes": "Удалить всё", "delete_no": "Оставить",
    "interests": {
        "science": "🔬 Наука", "tech": "💻 Технологии", "history": "🏛 История", "art": "🎨 Искусство",
        "music": "🎵 Музыка", "film": "🎬 Кино", "books": "📚 Книги", "psychology": "🧠 Психология",
        "games": "🎲 Игры", "sport": "⚽ Спорт", "food": "🍜 Еда", "nature": "🌿 Природа",
    },
    "moods": {
        "learn": "🧠 Узнать новое", "explore": "🗺 Исследовать", "create": "🎨 Создать",
        "relax": "🌙 Отдохнуть", "fun": "🎉 Развлечься",
    },
    "times": {"10": "10 мин", "30": "30 мин", "60+": "60+ мин"},
    "replaced": {"yes": "Да", "partly": "Частично", "no": "Нет"},
    "reasons": {"boring": "Скучно", "hard": "Сложно", "time": "Нет времени", "wrong": "ИИ ошибся", "other": "Другое"},
    "challenge": "⚡ Челлендж дня",
    "invite_only": "Пока в CURIO можно попасть только по приглашению. Попроси ссылку у команды и открой её.",
    "ask_reason": "Спасибо за честность! Что было не так?",
    "slow_down": "Ого, как быстро! 😅 Давай сделаем паузу на {minutes} минут.",
    "limit_all": "Сегодня столько гостей, что у меня кончились силы 🔋 Приходи завтра!",
    "digest": "🌙 CURIO за сегодня\n\nЛюдей: {people} (новых: {joined})\nСессий: {sessions}\nСообщений: {messages}\nСредняя оценка: {rating} (оценок: {rated})\nСбоев ИИ: {failures}\nОтветов ИИ, включая админов: {replies} из {limit}",
    "limit_alert": "⚠️ CURIO израсходовал все ответы ИИ на сегодня ({limit}). Снова заработает после полуночи по Алматы. Поднять лимит: TOTAL_DAILY_LIMIT.",
    "badges": {"first": "🌱 Первый шаг: первая сессия", "sessions10": "💬 Свой человек: 10 сессий", "streak3": "🔥 Разогрев: 3 дня подряд", "streak7": "🚀 Не остановить: 7 дней подряд", "challenges5": "⚡ Челленджер: 5 челленджей", "moods5": "🧭 Исследователь: все 5 настроений"},
    "streak": "🔥 Дней подряд: {days}. Так держать!",
    "streak_first": "🔥 Первый день серии. Заходи завтра, будет второй!",
    "new_badge": "🏅 Новое достижение!\n{badges}",
    "progress": "📈 Твой прогресс\n\n🔥 Дней подряд: {streak} (рекорд: {best})\n💬 Сессий: {sessions}\n⚡ Челленджей: {challenges}\n\nДостижения ({have}/{all}):\n{badges}",
    "remind_offer": "Напоминать о себе раз в день в {hour}:00, если тебя ещё не было? Для этого мне нужно хранить твой Telegram ID в зашифрованном виде. Выключишь напоминания — я его удалю.",
    "remind_yes": "🔔 Напоминай",
    "remind_off": "🔕 Выключить напоминания",
    "remind_on_done": "Готово! Напишу в {hour}:00 в те дни, когда тебя ещё не было. Выключить: /remind.",
    "remind_off_done": "Напоминания выключены, твой Telegram ID удалён.",
    "remind_status": "Напоминания включены: раз в день в {hour}:00, если тебя ещё не было.",
    "reminder": "Ещё не скучно? 👀 Челлендж дня уже ждёт.",
    "reminder_streak": "🔥 Дней подряд: {days}, и серия сгорит в полночь. Хватит и пяти минут!",
    "reminder_last": "Похоже, тебе не до меня, поэтому больше не напоминаю. Включить снова: /remind.",
    "providers": {
        "gemini": "Google Gemini; на бесплатном тарифе Google может использовать сообщения для улучшения своих продуктов",
        "claude": "Claude от Anthropic",
    },
    "consent": """Привет, я CURIO 👋

Когда станет скучно и рука потянется к ленте, открой лучше меня. Поиграем, узнаем что-то новое или придумаем что-нибудь прямо здесь, в чате.

Ещё я студенческий исследовательский проект, поэтому сначала о важном:
• Я сохраняю, какие кнопки ты нажимаешь, сколько сообщений отправляешь, твои оценки и язык. Всё это под анонимным номером.
• Я не сохраняю твоё имя и тексты сообщений.
• Чтобы ответить, я отправляю твои сообщения в сервис ИИ ({provider}), поэтому не пиши ничего личного.
• Остановиться можно в любой момент, а команда /delete удалит твои данные.

Хочешь участвовать?""",
    "declined": "Без проблем! Я ничего не сохранил. Если передумаешь, отправь /start.",
    "pick_interests": "Что тебе интересно? Выбери сколько хочешь и нажми «Готово».",
    "ready": "Всё готово! Нажми «😴 Мне скучно», когда потянет листать ленту, или просто напиши мне что угодно.",
    "language_set": "Готово, теперь говорим по-русски.",
    "pick_mood": "Чего сейчас хочется?",
    "pick_time": "Сколько у тебя времени?",
    "rate": "Отлично! Насколько это было полезно? (1 — так себе, 5 — супер)",
    "rate_idle": "Похоже, у тебя появились дела, и я завершил сессию. Насколько это было полезно? (1 — так себе, 5 — супер)",
    "rated": "Твоя оценка: {stars}",
    "ask_replaced": "Спасибо! CURIO в этот раз заменил тебе ленту?",
    "thanks": "Принято, спасибо! 💛 Заходи, когда снова станет скучно.",
    "session_over": "Эта сессия уже закончилась. Нажми «😴 Мне скучно», чтобы начать новую.",
    "text_only": "Пока я понимаю только текст. Напишешь словами?",
    "too_long": "Для меня это длинновато. Уложишься в 1000 символов?",
    "limit": "Мы сегодня много общались! 🙌 Давай сделаем перерыв и продолжим завтра.",
    "unknown_command": "Такой команды я не знаю. Попробуй /help.",
    "my_id": "Твой Telegram ID: {id}",
    "delete_ask": "Удалить все твои данные? Вернуть их будет нельзя.",
    "deleted": "Готово, все твои данные удалены. Захочешь вернуться — отправь /start.",
    "offline": "Мой ИИ сейчас перегружен, поэтому вот кое-что из моих запасов:\n\n{question}\n\nЧто скажешь?",
    "offline_answer": "Ответ: {answer}\n\n",
    "help": """CURIO — ИИ-собеседник для тех моментов, когда обычно открываешь TikTok.

КАК ЭТО РАБОТАЕТ
1. Нажми «😴 Мне скучно»
2. Выбери настроение и сколько у тебя времени
3. Я предложу три идеи, ты ответишь цифрой, и мы займёмся этим прямо в чате
Можно и без кнопок: просто напиши мне.

НАСТРОЕНИЯ
🧠 Узнать новое: мини-уроки и викторины
🗺 Исследовать: места, культуры и город
🎨 Создать: истории, идеи и челленджи
🌙 Отдохнуть: спокойные занятия
🎉 Развлечься: загадки, игры и шуточные споры

КНОПКИ
🔁 Другое: сменить занятие
✅ Закончить: завершить сессию и оценить её
Если ты молчишь {idle} мин, я завершаю сессию сам.

КОМАНДЫ
/start: начать
/challenge: челлендж дня
/me: серия и достижения
/remind: включить или выключить напоминание
/language: сменить язык
/interests: изменить интересы
/help: эта справка
/myid: показать твой Telegram ID
/delete: удалить все твои данные

ПРИВАТНОСТЬ
Я сохраняю нажатия кнопок, число сообщений, оценки и язык под анонимным номером. Имя и тексты сообщений не сохраняю. Если включишь напоминания, я храню ещё и твой Telegram ID, пока ты их не выключишь. Сервис ИИ получает твои сообщения, чтобы написать ответ, поэтому личное лучше не писать.

Я могу ошибаться в фактах. Если что-то важно, перепроверь.""",
    "commands": {
        "me": "Серия и достижения", "remind": "Ежедневное напоминание",
        "challenge": "Челлендж дня",
        "start": "Начать", "language": "Сменить язык", "interests": "Изменить интересы",
        "help": "Как работает CURIO", "delete": "Удалить мои данные",
    },
}

KK = {
    "bored": "😴 Ішім пысты",
    "placeholder": "Кез келген нәрсе жаз…",
    "yes_in": "✅ Қатысамын", "no_thanks": "Жоқ, рақмет", "done": "Дайын",
    "else": "🔁 Басқа нәрсе", "finish": "✅ Аяқтау",
    "delete_yes": "Бәрін жою", "delete_no": "Қалдыру",
    "interests": {
        "science": "🔬 Ғылым", "tech": "💻 Технология", "history": "🏛 Тарих", "art": "🎨 Өнер",
        "music": "🎵 Музыка", "film": "🎬 Кино", "books": "📚 Кітап", "psychology": "🧠 Психология",
        "games": "🎲 Ойындар", "sport": "⚽ Спорт", "food": "🍜 Тағам", "nature": "🌿 Табиғат",
    },
    "moods": {
        "learn": "🧠 Жаңа нәрсе білу", "explore": "🗺 Зерттеу", "create": "🎨 Ойлап табу",
        "relax": "🌙 Демалу", "fun": "🎉 Көңіл көтеру",
    },
    "times": {"10": "10 мин", "30": "30 мин", "60+": "60+ мин"},
    "replaced": {"yes": "Иә", "partly": "Ішінара", "no": "Жоқ"},
    "reasons": {"boring": "Қызықсыз", "hard": "Қиын", "time": "Уақыт жоқ", "wrong": "ЖИ қателесті", "other": "Басқа себеп"},
    "challenge": "⚡ Күн челленджі",
    "invite_only": "Әзірге CURIO-ға тек шақыру арқылы қосылуға болады. Командадан сілтеме сұрап, соны аш.",
    "ask_reason": "Шыныңды айтқаның үшін рақмет! Не ұнамады?",
    "slow_down": "Ой, тым жылдам! 😅 {minutes} минут үзіліс жасайық.",
    "limit_all": "Бүгін қонақ көп болып, күшім таусылды 🔋 Ертең кел!",
    "digest": "🌙 CURIO бүгін\n\nАдам: {people} (жаңа: {joined})\nСессия: {sessions}\nХабарлама: {messages}\nОрташа баға: {rating} (баға саны: {rated})\nЖИ қателері: {failures}\nЖИ жауаптары, админдермен бірге: {replies} / {limit}",
    "limit_alert": "⚠️ CURIO бүгінгі ЖИ жауаптарының бәрін жұмсады ({limit}). Алматы уақытымен түн ортасынан кейін қайта жауап береді. Лимитті көтеру: TOTAL_DAILY_LIMIT.",
    "badges": {"first": "🌱 Алғашқы қадам: бірінші сессия", "sessions10": "💬 Өз адамымыз: 10 сессия", "streak3": "🔥 Қыздыру: қатарынан 3 күн", "streak7": "🚀 Тоқтату мүмкін емес: қатарынан 7 күн", "challenges5": "⚡ Челленджер: 5 челлендж", "moods5": "🧭 Зерттеуші: барлық 5 көңіл күй"},
    "streak": "🔥 Қатарынан күн саны: {days}. Осылай жалғастыр!",
    "streak_first": "🔥 Серияңның бірінші күні. Ертең кел, екінші күн болады!",
    "new_badge": "🏅 Жаңа жетістік!\n{badges}",
    "progress": "📈 Сенің жетістіктерің\n\n🔥 Қатарынан күн саны: {streak} (рекорд: {best})\n💬 Сессия: {sessions}\n⚡ Челлендж: {challenges}\n\nЖетістіктер ({have}/{all}):\n{badges}",
    "remind_offer": "Ол күні әлі кірмеген болсаң, сағат {hour}:00-де бір рет еске салайын ба? Ол үшін Telegram ID-іңді шифрланған түрде сақтауым керек. Еске салуды өшірсең, оны жоямын.",
    "remind_yes": "🔔 Еске сал",
    "remind_off": "🔕 Еске салуды өшіру",
    "remind_on_done": "Дайын! Сен кірмеген күндері сағат {hour}:00-де жазамын. Өшіру үшін: /remind.",
    "remind_off_done": "Еске салу өшірілді, Telegram ID-ің жойылды.",
    "remind_status": "Еске салу қосулы: әлі кірмеген болсаң, күніне бір рет сағат {hour}:00-де.",
    "reminder": "Ішің пыспады ма? 👀 Күн челленджі күтіп тұр.",
    "reminder_streak": "🔥 Қатарынан күн саны: {days}, серия түн ортасында үзіледі. Бес минут та жетеді!",
    "reminder_last": "Уақытың жоқ сияқты, сондықтан енді еске салмаймын. Қайта қосу үшін: /remind.",
    "providers": {
        "gemini": "Google Gemini; тегін тарифте Google хабарламаларды өз өнімдерін жақсарту үшін пайдалануы мүмкін",
        "claude": "Anthropic компаниясының Claude моделі",
    },
    "consent": """Сәлем, мен CURIO 👋

Ішің пысып, лентаны ашқың келсе, оның орнына мені аш. Осы чаттың ішінде бірге ойнаймыз, жаңа нәрсе білеміз немесе бірдеңе ойлап табамыз.

Мен сондай-ақ студенттік зерттеу жобасымын, сондықтан алдымен маңыздысы:
• Қай батырмаларды басқаныңды, қанша хабарлама жібергеніңді, бағаларың мен тіліңді анонимді нөмірмен сақтаймын.
• Атың мен хабарламаларыңның мәтінін сақтамаймын.
• Жауап беру үшін хабарламаларыңды ЖИ сервисіне ({provider}) жіберемін, сондықтан жеке ақпарат жазба.
• Кез келген уақытта тоқтай аласың, ал /delete командасы деректеріңді жояды.

Қатысқың келе ме?""",
    "declined": "Жарайды! Ештеңе сақталған жоқ. Ойың өзгерсе, /start жібер.",
    "pick_interests": "Саған не қызық? Қалағаныңша таңда да, «Дайын» батырмасын бас.",
    "ready": "Бәрі дайын! Лентаны ашқың келгенде «😴 Ішім пысты» батырмасын бас немесе маған кез келген нәрсе жаз.",
    "language_set": "Дайын, енді қазақша сөйлесеміз.",
    "pick_mood": "Қазір не істегің келеді?",
    "pick_time": "Қанша уақытың бар?",
    "rate": "Керемет! Бұл қаншалықты пайдалы болды? (1 — онша емес, 5 — тамаша)",
    "rate_idle": "Шаруаң шығып кеткен сияқты, сондықтан сессияны аяқтадым. Бұл қаншалықты пайдалы болды? (1 — онша емес, 5 — тамаша)",
    "rated": "Сенің бағаң: {stars}",
    "ask_replaced": "Рақмет! CURIO бұл жолы лентаның орнын баса алды ма?",
    "thanks": "Түсіндім, рақмет! 💛 Ішің пысқанда тағы кел.",
    "session_over": "Бұл сессия аяқталып қойған. Жаңасын бастау үшін «😴 Ішім пысты» батырмасын бас.",
    "text_only": "Әзірге тек мәтінді түсінемін. Сөзбен жазасың ба?",
    "too_long": "Бұл маған ұзақтау. 1000 таңбаға сыйғыза аласың ба?",
    "limit": "Бүгін көп сөйлестік! 🙌 Үзіліс жасап, ертең жалғастырайық.",
    "unknown_command": "Мұндай команданы білмеймін. /help жіберіп көр.",
    "my_id": "Сенің Telegram ID-ің: {id}",
    "delete_ask": "Барлық деректеріңді жою керек пе? Оларды қайтару мүмкін болмайды.",
    "deleted": "Дайын, барлық деректерің жойылды. Қайтып келгің келсе, /start жібер.",
    "offline": "Менің ЖИ-ім қазір шамадан тыс жүктелген, сондықтан өз қорымнан бірдеңе ұсынайын:\n\n{question}\n\nСенің жауабың қандай?",
    "offline_answer": "Жауабы: {answer}\n\n",
    "help": """CURIO — әдетте TikTok ашатын сәттерге арналған ЖИ-серік.

ҚАЛАЙ ЖҰМЫС ІСТЕЙДІ
1. «😴 Ішім пысты» батырмасын бас
2. Көңіл күйің мен уақытыңды таңда
3. Мен үш идея ұсынамын, сен санмен жауап бересің, сосын бәрін осы чатта істейміз
Батырмасыз да болады: маған жаза сал.

КӨҢІЛ КҮЙ
🧠 Жаңа нәрсе білу: шағын сабақтар мен викториналар
🗺 Зерттеу: жерлер, мәдениеттер және қала
🎨 Ойлап табу: әңгімелер, идеялар және челлендждер
🌙 Демалу: тыныш, баяу әрекеттер
🎉 Көңіл көтеру: жұмбақтар, ойындар және әзіл пікірталастар

БАТЫРМАЛАР
🔁 Басқа нәрсе: басқа әрекетке ауысу
✅ Аяқтау: сессияны аяқтап, бағалау
{idle} минут үндемесең, сессияны өзім аяқтаймын.

КОМАНДАЛАР
/start: бастау
/challenge: күн челленджі
/me: серия мен жетістіктер
/remind: еске салуды қосу немесе өшіру
/language: тілді өзгерту
/interests: қызығушылықтарды өзгерту
/help: осы анықтама
/myid: Telegram ID-іңді көрсету
/delete: барлық деректеріңді жою

ҚҰПИЯЛЫЛЫҚ
Батырма басуларын, хабарлама санын, бағалар мен тілді анонимді нөмірмен сақтаймын. Атың мен хабарламаларыңды сақтамаймын. Еске салуды қоссаң, оны өшіргенше Telegram ID-іңді де сақтаймын. ЖИ сервисі жауап жазу үшін хабарламаларыңды алады, сондықтан жеке нәрсе жазбаған дұрыс.

Мен фактілерден қателесуім мүмкін. Маңызды нәрсені қайта тексер.""",
    "commands": {
        "me": "Серия мен жетістіктер", "remind": "Күнделікті еске салу",
        "challenge": "Күн челленджі",
        "start": "Бастау", "language": "Тілді өзгерту", "interests": "Қызығушылықтарды өзгерту",
        "help": "CURIO қалай жұмыс істейді", "delete": "Деректерімді жою",
    },
}

TEXTS = {"en": EN, "ru": RU, "kk": KK}
