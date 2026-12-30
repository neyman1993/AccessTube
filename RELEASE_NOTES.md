[lang:ru]
### Что нового в версии 2.3.6 (**AccessTube**):
- **Исправлена проблема с выходом из Google-аккаунта** — теперь вход сохраняется стабильно и больше не слетает ежедневно
- **Удобное управление в Настройках** — нажатие **`Enter`** сохраняет настройки (ОК), а **`Escape`** закрывает окно без сохранения (Отмена)
- **Папка с названием плейлиста при скачивании по ссылке** — при вставке ссылки на плейлист загруженные файлы теперь складываются в папку с его реальным названием, а не со ссылкой

### Что нового в версии 2.3.5 (**AccessTube**):
- **Единое ограничение «Количество элементов на страницу» для всех списков и каналов**:
  - Устранено ограничение ровно в `120` видео при входе в **Видео канала** и **Поиск внутри канала** (когда в настройках выбрано **Неограниченно (все)**, а также расширены лимиты для постов сообщества, общих списков, поиска, трансляций и разделов YouTube Music)
  - В ленте **Shorts** убрано жёсткое обрезание в `24` ролика — теперь она также загружает ровно столько элементов, сколько указано в **Настройки → Общие → Количество элементов на страницу** (`25 / 50 / 100 / 200 / 300 / 500` или **Неограниченно**)
  - Единый лимит страницы и кнопка **«Загрузить ещё»** теперь применяются и к **Подписанным каналам**, **Моим плейлистам**, **Избранному**, **Уведомлениям**, **Новым видео подписок**, **Истории**, а также к диалогу пакетного выбора по **`Ctrl+Space`**

### Что нового в версии 2.3.4 (**AccessTube**):
- **Повышена стабильность авторизации Google / YouTube (синхронизация ротации cookies и защита от ложного выхода)**:
  - Реализована двусторонняя синхронизация вращающихся cookies (`SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC` и др.) между `yt-dlp` (`data/cookies.txt`) и `InnerTubeAuthClient` (`data/innertube_session.json`) с атомарной записью файлов, чтобы разные части программы не отправляли серверу расходящиеся токены
  - Внутреннее обновление cookies ограничено только легитимными авторизационными именами (`AUTH_COOKIE_NAMES`); отсекаются просроченные, сторонние и служебные/гостевые cookies (`VISITOR_INFO1_LIVE`, `PREF`, `SOCS`), а для HTTP-сессии очищается cookie-jar между запросами
  - Усилена проверка входа `verify_session()` и проверка пустой медиатеки YouTube Music: перед признанием сессии истёкшей выполняется перекрёстная проверка через `www.youtube.com`, чтобы временные или специфические сбои `music.youtube.com` (`WEB_REMIX`) не приводили к ложному сбросу аккаунта
- **Безопасное техническое логирование проблем входа (`data/error.log`)**:
  - При включённом техническом логе (**Настройки → Общие**) сбои проверки сессии, HTTP `401`/`403`, ответы `logged_in=0`, ошибки обновления токенов и исключения авторизации записываются в `error.log` с тегом `[AUTH]`
  - Строгая очистка логов гарантирует, что логины, email-адреса, пароли, заголовки `Authorization` / `SAPISIDHASH` и значения cookies никогда не попадают в журнал

### Что нового в версии 2.3.3 (**AccessTube**):
- **Официальные 64-битные (`x64`) и 32-битные (`x86`) сборки Windows и раздельное автообновление**:
  - Наряду с 64-битной версией (`AccessTube-windows-x64.zip`) теперь в каждом релизе одновременно выпускается и 32-битная версия для 32-разрядных систем Windows (`AccessTube_x86.zip`) со всеми 32-битными компонентами (`libmpv`, `FFmpeg`, `FFprobe`, `QuickJS`, `vulkan-1.dll`, `wxPython 4.3.2`)
  - Автообновление приложения (`app_updater`) и обновление движков (`engine_updater`) определяют разрядность запущенной версии (`sys.maxsize > 2**32`): 32-битный клиент скачивает только пакеты для `x86` / `win32`, а 64-битный — пакеты для `x64`

### Что нового в версии 2.3.2 (**AccessTube**):
- **Исправлена загрузка видео и разделов канала при поиске и входе в Google**:
  - При открытии видео канала, трансляций, Shorts, подкастов, плейлистов и при поиске внутри канала теперь в первую очередь используется точный `channel_id` (`UC...`), чтобы не зависеть от нестабильных `@handle`-URL
  - Разрешение `@handle` канала теперь синхронизирует прокси, передаёт consent-cookie `SOCS=CAI`, при входе в аккаунт сохраняет вращающиеся cookies обратно в сессию и распознаёт `"externalId"`
  - При ошибке, истёкшей сессии или пустом ответе авторизованного InnerTube/cookies для открытых разделов канала («Видео», «Трансляции», «Shorts», «Подкасты», «Плейлисты») программа автоматически переключается на резервный открытый источник без потери статуса истёкшей сессии и без поломки продления cookies YouTube / YouTube Music
  - В парсер обзора InnerTube добавлено извлечение карточек `shortsLockupViewModel`
- **Исправлен автоматический перезапуск после обновления и безопасный порядок файлов**:
  - Устранена проблема, из-за которой при подтверждении перезапуска старая версия оставалась открытой до ручного выхода пользователя: закрываются модальные окна (включая Настройки), очищается очередь фоновых диалогов, обходится сворачивание в трей, а скрытый обновлятор использует `ping` вместо `timeout` (без ошибок перенаправления ввода в скрытой консоли) и сразу запускает новую версию
  - Скрипт автообновления теперь сначала копирует `AccessTube.exe` и корневые файлы, прерывает обновление `_internal` при критической ошибке копирования корня и удаляет устаревший `YouTubeClient.exe`, исключая ошибки запуска вроде несоответствия библиотек `urllib3` / `app` после обновления старых версий
- **Обновление всех библиотек и компонентов до актуальных стабильных версий**:
  - Вся пакетная база (`wxPython 4.4.0`, `yt-dlp-ejs 0.9.0`, `QuickJS 0.19.0`, `google-api-python-client 2.204.1`, `google-auth-oauthlib 1.6.0`, `py7zr 1.1.5`, `curl_cffi 0.17.1`, `cryptography 51.0.1`, `urllib3 2.8.1`) и сборка обновлены до последних стабильных релизов

### Что нового в версии 2.3.1 (**AccessTube**):
- **Исправлен запуск на ПК со старым системным `vulkan-1.dll` (ошибка `vkGetPhysicalDeviceProperties2` в `bin\libmpv-2.dll`)**:
  - Перед загрузкой `libmpv-2.dll` программа теперь проверяет таблицу экспортов системного/найденного `vulkan-1.dll` прямо с диска (без предварительной загрузки старой библиотеки в память) и сверяет её со всеми функциями, которые требует `libmpv-2.dll`
  - На ПК с современным драйвером (Vulkan 1.1+) по-прежнему используется родной системный `vulkan-1.dll`; если же `vulkan-1.dll` отсутствует или устарел (Vulkan 1.0 без `vkGetPhysicalDeviceProperties2`), программа автоматически предзагружает встроенный подписанный `bin/deps/vulkan-1.dll`

### Что нового в версии 2.3.0 (**AccessTube**):
- **Умный контроль входа в Google / YouTube Music и продление сессии**:
  - **Автообновление вращающихся cookies**: при обычных запросах к YouTube и YouTube Music обновлённые `SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC` и смежные cookies автоматически забираются из ответов сервера и сохраняются в сессию и `cookies.txt`, заметно продлевая срок жизни входа
  - **Настоящий статус входа**: при запуске и открытии окна аккаунта выполняется один лёгкий проверочный запрос, позволяющий различать *«Аккаунт сохранён (вход ещё не подтверждён)»*, *«Вход подтверждён»* и *«Вход истёк, требуется войти заново»* (без ложных срабатываний при отсутствии сети)
  - **Понятные сообщения для медиатеки YouTube Music**: если сервер не вернул разделы медиатеки (или ответил как гостю из-за истёкших cookies), программа прямо сообщает об этом вслух и предлагает обновить вход вместо молчаливого пустого списка
  - **Кнопка «Войти заново» рядом со статусом**: вынесена непосредственно к статусу аккаунта в окне **Аккаунт и подписки** для быстрого доступа с клавиатуры и скринридера
- **Отдельная вкладка «Настройки → Сеть и прокси»**: настройки прокси вынесены в отдельную вкладку (все флажки выключены по умолчанию); добавлены принудительный `IPv4`, повышенная устойчивость таймаутов/автопереподключения `yt-dlp` и `mpv` при работе через VPN (например WireGuard / `PORTAL WG`), системный прокси Windows и ручной HTTP/HTTPS/SOCKS5 прокси с тестом подключения

### Что нового в версии 2.2.0 (**AccessTube**):
- **Надёжный запуск на всех ПК с Windows (встроенный официальный `vulkan-1.dll`)**:
  - В сборку добавлен официальный резервный компонент **Vulkan Loader (`bin/deps/vulkan-1.dll` от LunarG / Khronos с действующей цифровой подписью)**: на компьютерах без установленных Vulkan-драйверов видеокарты (старые ноутбуки, виртуальные машины, чистые сборки Windows) `libmpv-2.dll` теперь загружается сразу «из коробки» (при наличии родного драйвера Windows продолжает использоваться системная версия)
  - Улучшена диагностика запуска: при нехватке любой системной библиотеки окно ошибки и `error.log` сразу показывают её точное имя
- **Чат прямой трансляции (Live Chat)**: отдельное доступное немодальное окно (клавиша `L`, **Воспроизведение → Чат трансляции...** и контекстное меню в списках трансляций — как для живых эфиров, так и для записей стримов) с режимами *Верхний чат / Все сообщения* (запоминается в окне чата), паузой ленты, флажком озвучки в **Настройки → Спец. возможности** (выкл. по умолчанию), отправкой сообщений при входе в Google и раздельным поведением **Скрыть в фоне** (остаётся работать в фоне) и **Закрыть чат / `Esc`** (полностью останавливает чат и озвучку)
- **Вкладка «Сообщество» канала, сортировка видео канала и Уведомления («Колокольчик»)**: просмотр постов сообщества и опросов с быстрым запуском прикреплённых видео, сортировка видео канала (*Сначала новые / Популярные / Сначала старые*), лента **YouTube → Уведомления** и управление уведомлениями канала (*Все / Персонализированные / Отключены*)
- **SponsorBlock (отдельная вкладка в Настройках)**: пропуск рекламных вставок, саморекламы, интро, титров и просьб подписаться при просмотре и их вырезание при скачивании (все опции по умолчанию выключены)
- **YouTube Music, комментарии и таймкоды**: добавлены **Открыть исполнителя** и **Открыть альбом** в YTM, редактирование/удаление собственных комментариев и переход к таймкодам (`12:34`) прямо из описания и комментариев
- **Сетевой прокси и исправление TTS без субтитров**: добавлена настройка HTTP/HTTPS/SOCKS5 прокси с тестом подключения (для YouTube, `yt-dlp`, `mpv`, YTM и `Microsoft Neural` TTS); устранена ошибка `not enough values to unpack (expected 3, got 0)` на видео без субтитров — теперь программа понятно сообщает, что субтитров нет

### Что нового в версии 2.1.0 (**AccessTube**):
- **Голосовая озвучка субтитров с переводом (TTS — *экспериментальная функция*)**:
  - **2 движка озвучки на выбор**: онлайн-голоса **Microsoft Neural** (включая 12 мультиязычных голосов: `Ava`, `Andrew`, `Brian`, `Emma`, `William`, немецкие `Seraphina` / `Florian`, французские `Vivienne` / `Remy`, итальянский `Giuseppe`, `Hyunsu`, `Thalita`) и офлайн-голоса **Windows SAPI5 (поддерживаются как 64-битные, так и 32-битные голоса, например RHVoice) и OneCore**
  - **Удобный выбор языков**: в списке языков перевода первыми идут **Азербайджанский**, **Турецкий** и **Русский**; в списке языков голоса наверху выделен пункт **Мультиязычные** (только мультиязычные голоса)
  - **Точный синхронный старт и естественный тембр**: при запуске с озвучкой видео удерживается на паузе до готовности первых реплик, затем запускается синхронно с переводом; ускорение длинных реплик выполняется через `FFmpeg atempo` с сохранением естественного взрослого тембра (без искажения высоты тона)
  - **Режим спокойного чтения до конца (как в LingvoTube)**: если снять флажок ускорения под тайминг видео, озвучка читает строго с выбранной скоростью, не пропускает фразы и продолжает дочитывать перевод даже после окончания ролика (до завершения перевода, нажатия `Esc` / `F8` или `Пробел` для паузы)
  - **Минимум шума и 2 горячие клавиши**: остались `F8` (вкл/выкл озвучку) и `Shift+F8` (по умолчанию тихо озвучивает текущее состояние без открытия окна; если в Настройках включён флажок «Открывать окно журнала озвучки», открывает живое окно журнала); промежуточные шаги загрузки больше не проговариваются автоматически
- **Множественный выбор (`Ctrl+Space`) во всех списках поиска**: во вкладках YouTube и YouTube Music нажатие `Ctrl+Space` открывает диалог выбора с флажками, кнопками *Отметить все / Снять все* и пакетным скачиванием аудио/видео
- **Обновление движков в папке программы и поддержка `libmpv` BCJ2**: архивы `libmpv` (включая новое сжатие `BCJ2`), `FFmpeg`, `QuickJS` и `yt-dlp-ejs` теперь скачиваются, распаковываются и очищаются внутри папки `bin/` без временной папки `%TEMP%`; встроенный `yt-dlp` обновлён до `2026.12.12`, исправлена ошибка `Urllib3PercentREOverride` после горячего обновления `yt-dlp`
- **Чистые меню YouTube Music, громкость до 0% и журнал запусков `error.log`**: в контекстном меню YouTube Music убран лишний пункт про видео-радио, добавлена **Похожая музыка** и лаконичное **Описание...**; исправлено поведение громкости на `0%` (при `Ctrl+Вниз` на нуле останавливается и не перескакивает обратно на `75%`); при критической ошибке старта подробности всегда пишутся в `error.log`

### Что нового в версии 2.0.5 (**AccessTube**):
- **Исправлена загрузка комментариев при входе в аккаунт Google**: в авторизованных ответах YouTube появились токены ИИ-ассистента `PAyouchat` перед разделом комментариев; теперь токен продолжения берётся строго из `engagement-panel-comments-section` / `comment-item-section` (включая сортировку «Сначала популярные / Сначала новые»)

### Что нового в версии 2.0.4 (**AccessTube**):
- **Выбор папки `Data` портативного Firefox при пустом стандартном профиле**: если в системе найден пустой/старый профиль Firefox без входа в YouTube (`no_session`), программа предлагает указать папку `Data` (или папку профиля) портативного Firefox вручную и запоминает её

### Что нового в версии 2.0.3 (**AccessTube**):
- **Возврат окна из системного трея по `Ctrl+M`**: при сворачивании в трей горячая клавиша (`Ctrl+M` по умолчанию) теперь регистрируется глобально на Windows, разворачивает окно обратно в фокус и после восстановления сразу освобождает комбинацию
- **Поддержка портативного Firefox при импорте сессии**: если стандартный профиль Firefox не найден автоматически, программа предлагает выбрать папку `Data` (или папку профиля) портативного Firefox и запоминает путь для следующих запусков

### Что нового в версии 2.0.2 (**AccessTube**):
- **Исправлены обновления `yt-dlp-ejs` и `FFmpeg / FFprobe`**: внешняя папка `bin/ytdlp_ext` теперь подключается к `sys.path` даже при обновлении одного `yt-dlp-ejs` (без повторных ложных запросов `0.8.0 -> 0.9.0`); обновление `FFmpeg` переведено на надёжные релизы `GyanD/codexffmpeg` на GitHub вместо отдающего `HTTP 503` сайта `gyan.dev`
- **Очередь окон при запуске и фокус окна**: проверки обновлений (`AccessTube`, `yt-dlp`, прочие движки, уведомления) теперь выполняются строго по очереди без наложения диалогов и потери фокуса окна; перезапуск предлагается кнопками «Да / Нет» только когда он действительно нужен (например, для `libmpv`), а ошибки установки движков не скрываются
- **Чистое меню YouTube Music и перевод описания видео**: в контекстном меню YouTube Music вместо лишнего «Слушать только аудио» отображается обычный пункт **Воспроизвести**; в окне описания видео переведены счётчики **Просмотры**, **Лайки** и заголовок **Главы**

### Что нового в версии 2.0.1 (**AccessTube**):
- **Локализация относительных дат в списке результатов**: даты вида `4 months ago`, `Streamed 2 days ago`, `Premiered 3 hours ago` теперь переводятся на все 9 встроенных языков (включая правильные склонения, например `4 месяца назад` / `4 ay önce`)
- **Навигация стрелками по вкладкам**: при фокусе на полосе вкладок (`YouTube` / `YouTube Music`) стрелки `Влево` / `Вправо` переключают вкладки вместо перемотки
- **Улучшенное турецкое описание**: обновлены формулировки в окне «О программе» и в турецкой справке (`help_tr.html`)

### Что нового в версии 2.0.0 (**AccessTube**):
- **Отдельный файл `AccessTube.exe` и полная папка `locales`**: сборка выпускается под именем `AccessTube.exe` (`AccessTube-windows-x64.zip`), а все 9 языковых `.json`-файлов теперь сразу лежат в папке `locales` рядом с программой
- **Две независимые вкладки (`YouTube` и `YouTube Music`)**: переключение через `Ctrl+Tab` и **Вид → Переключить вкладку**; свой поиск, типы, списки, `Backspace`-история, отметки `Ctrl+Space`, раздельные Избранное и История (убран лишний пункт поиска из меню YouTube Music; активные разделы отмечаются галочкой в меню)
- **Фильтры поиска YouTube, поиск внутри канала и TikTok-ссылки**: серверные фильтры (сортировка, дата, длительность), **Поиск внутри канала...**, кнопки **Играть аудио / видео** в диалоге ссылки и передача всех HTTP-заголовков/cookies в `mpv` для TikTok и других сайтов
- **YouTube Music: Текст песни, Настроения и жанры, Исполнитель, бесшовный автопереход**: просмотр текста песни (`Lyrics`), выбор настроений и жанров, страница исполнителя, фоновая подгрузка следующей страницы на предпоследнем треке во всех списках и Авторадио в конце списка YTM

### Что нового в версии 1.9.6 (**AccessTube**):
- **Новое название — AccessTube**: отражает единую работу с YouTube и YouTube Music
- **Меню «YouTube», Прямые трансляции и живые заголовки**: разделы YouTube вынесены в отдельное меню **YouTube** (добавлены **YouTube: Прямые трансляции**), меню **Вид** оставлено для Сортировки, Фильтра списка и Истории поиска, а заголовок над списком динамически меняется под открытый поиск или раздел
- **Чистое меню YouTube Music и оценки**: из Alt-меню **YouTube Music** убран дубликат «Открыть радио / микс»; в контекстном меню **YouTube Music** скрыты лишние видео-пункты (при поиске музыки через обычный YouTube всё сохраняется); при входе в Google пункты Лайк / Дизлайк больше не содержат лишнего слова `Google`
- **Предложение обновления движков при запуске**: по умолчанию проверяет обновления `yt-dlp-ejs`, `QuickJS`, `FFmpeg`, `libmpv` и спрашивает пользователя перед установкой

### Что нового в версии 1.9.5:
- **Лицензионное соглашение при первом запуске**: окно соглашения (AS IS, отказ от гарантий, добровольный вход в Google под ответственность пользователя, список компонентов) с кнопками «Согласен» и «Не согласен (Выход)»; доступно также в **Справка → Лицензионное соглашение...** и в **О программе**
- **Описание программы в «О программе»**: добавлено краткое описание назначения клиента и кнопка **Лицензионное соглашение...**
- **Очистка контекстного меню Shorts и меню «Вид»**: для **Shorts** скрыт пункт *YouTube Music: Открыть радио / микс*; в подменю **Оценить → Нравится / Не нравится** без входа в Google все пункты отключены и явно помечены *(требуется аккаунт Google)*; убран лишний пункт *Показать область видео* из меню **Вид**

### Что нового в версии 1.9.4:
- **Подменю «Вид → Рекомендации и ленты» + горячие клавиши**: добавлены **YouTube: Главная (Рекомендации)** (при входе в Google), бесконечная **Лента Shorts** (переключение клавишами Следующий/Предыдущий трек с фоновой предзагрузкой) и **Похожие видео**
- **Комментарии (сортировка, ответы в ветку и лайки)**: переключатель «Сначала популярные / Сначала новые», ответы прямо на комментарий и лайк/дизлайк комментариев
- **Плейлисты (приватность, описание и перестановка треков)**: изменение приватности/описания и перемещение треков вверх/вниз в своих плейлистах
- **Умные загрузки и опции истории**: автоматический пропуск уже скачанных видео (`download_archive`), а также выключенные по умолчанию опции вшивания обложки/тегов и синхронизации истории просмотров с YouTube

[lang:tr]
### Sürüm 2.3.6 yenilikleri (**AccessTube**):
- **Google hesabından günlük çıkış sorunu düzeltildi** — oturum artık kararlı biçimde korunuyor
- **Ayarlar penceresinde hızlı onay/iptal** — **`Enter`** ayarları kaydeder (Tamam), **`Escape`** kaydetmeden kapatır (İptal)
- **Bağlantıdan oynatma listesi indirirken gerçek klasör adı** — indirilen dosyalar bağlantı adresi yerine oynatma listesinin kendi adını taşıyan klasöre kaydedilir

### Sürüm 2.3.5 yenilikleri (**AccessTube**):
- **Tüm Listeler, Kanal Sekmeleri ve Abonelikler İçin Tek Sayfa Limiti («Sayfa başına öğe sayısı»)**:
  - **Kanal Videoları** ve **Kanal İçi Arama** açıldığında **Sınırsız (tümü)** seçiliyken `120` öğede takılma sorunu giderildi; ayrıca topluluk gönderileri, arama, canlı yayınlar, oynatma listeleri ve YouTube Music bölümleri için yapay sınırlar kaldırıldı / genişletildi
  - **Shorts** akışındaki sabit `24` öğe sınırı kaldırıldı — artık **Ayarlar → Genel → Sayfa başına öğe sayısı** ayarına (`25 / 50 / 100 / 200 / 300 / 500` veya **Sınırsız**) bire bir uyuluyor
  - **Abone Olunan Kanallar**, **Oynatma Listelerim**, **Favoriler**, **Bildirimler**, **Yeni Abonelik Yüklemeleri**, **Geçmiş** ve **`Ctrl+Space`** toplu seçim iletişim kutusu da seçilen sayfa sınırına ve **Daha fazla yükle** akışına uyarlandı

### Sürüm 2.3.4 yenilikleri (**AccessTube**):
- **Google / YouTube Oturum Kararlılığı İyileştirildi (Çerez Rotasyonu Senkronizasyonu ve Yanlış Çıkış Koruması)**:
  - `yt-dlp` (`data/cookies.txt`) ile `InnerTubeAuthClient` (`data/innertube_session.json`) arasında yenilenen oturum çerezleri (`SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC` vb.) atomik dosya yazımıyla çift yönlü eşitlenir; böylece bileşenlerin sunucuya çelişkili eski belirteçler göndererek oturumu düşürmesi önlenir
  - Çerez güncellemesi yalnızca meşru oturum çerezleriyle (`AUTH_COOKIE_NAMES`) sınırlandırıldı; süresi dolmuş, üçüncü taraf ve ziyaretçi/tercih çerezleri (`VISITOR_INFO1_LIVE`, `PREF`, `SOCS`) yoksayılır ve HTTP oturumu istekler arasında temizlenir
  - `verify_session()` ve YouTube Music kitaplık boş-yanıt denetimi güçlendirildi: `music.youtube.com` (`WEB_REMIX`) tarafındaki geçici veya eksik yanıtlarda oturumu hemen süresi dolmuş saymak yerine `www.youtube.com` üzerinden çapraz doğrulama yapılır
- **Gizlilik Korumalı Oturum Günlüğü (`data/error.log`)**:
  - Teknik hata günlüğü (**Ayarlar → Genel**) açıkken oturum doğrulama hataları, HTTP `401`/`403` durumları, `logged_in=0` yanıtları ve oturum istisnaları `error.log` dosyasına `[AUTH]` etiketiyle kaydedilir
  - Sıkı temizleme filtresi sayesinde e-posta adresleri, kullanıcı adları, parolalar, `Authorization` / `SAPISIDHASH` başlıkları ve ham çerez değerleri hiçbir zaman günlüğe yazılmaz

### Sürüm 2.3.3 yenilikleri (**AccessTube**):
- **Eşzamanlı 64-bit (`x64`) ve 32-bit (`x86`) Windows Sürümleri ve Mimarisine Göre Otomatik Güncelleme**:
  - Her sürümde artık 64-bit paketin (`AccessTube-windows-x64.zip`) yanında tüm 32-bit bileşenleri (`libmpv`, `FFmpeg`, `FFprobe`, `QuickJS`, `vulkan-1.dll`, `wxPython 4.3.2`) içeren 32-bit sürüm (`AccessTube_x86.zip`) de aynı anda yayımlanır
  - Uygulama ve yardımcı motor güncelleyicileri çalışan sürümün bitliğini (`sys.maxsize > 2**32`) algılayarak 32-bit uygulamada yalnızca `x86` / `win32` paketlerini, 64-bit uygulamada ise `x64` paketlerini indirir

### Sürüm 2.3.2 yenilikleri (**AccessTube**):
- **Google Hesabı İle Girişte ve Aramada Kanal Sekmelerinin Yüklenmesi Düzeltildi**:
  - Kanal videoları, canlı yayınlar, Shorts, podcast'ler, oynatma listeleri ve kanal içi aramada artık öncelikle kesin `channel_id` (`UC...`) kullanılır
  - `@handle` çözümlemesi proxy ayarlarını eşitler, `SOCS=CAI` onay çerezini gönderir, Google oturum çerezlerini otomatik yeniler ve `"externalId"` alanını tanır
  - Herkese açık kanal sekmelerinde yetkili InnerTube isteği veya `cookies.txt` hata verir ya da `0` öğe döndürürse (süresi dolmuş oturum dahil), YouTube Music çerez yenilemesini ve oturum denetimini bozmadan otomatik olarak herkese açık kaynağa geçilir
  - InnerTube ayrıştırıcısına `shortsLockupViewModel` desteği eklendi
- **Otomatik Güncelleme Sonrası Yeniden Başlatma Düzeltildi ve Güvenli Dosya Sırası Sağlandı**:
  - Güncelleme sonrasında yeniden başlatma onaylandığında eski pencerenin el ile kapatılana kadar açık kalması sorunu giderildi: açık modal pencereler (Ayarlar dahil) ve başlangıç kuyruğu kapatılır, sistem tepsisine küçültme aktif olsa bile program temiz şekilde kapanır ve gizli güncelleyici `timeout` yerine `ping` kullanarak yeni sürümü otomatik açar
  - Güncelleyici artık önce `AccessTube.exe` ve kök dosyaları kopyalar, kök kopyalama başarısız olursa `_internal` güncellemesini durdurur ve eski `YouTubeClient.exe` dosyasını siler
- **En Güncel Kararlı Kütüphaneler ve Bileşenler**:
  - Python bağımlılıkları ve motorlar (`wxPython 4.4.0`, `yt-dlp 2026.12.12`, `yt-dlp-ejs 0.9.0`, `QuickJS 0.19.0`, `FFmpeg 9.1`, `libmpv`, `google-api-python-client 2.204.1`, `google-auth-oauthlib 1.6.0`, `py7zr 1.1.5`, `curl_cffi 0.17.1`, `cryptography 51.0.1`, `urllib3 2.8.1`) en son kararlı sürümlere güncellendi

### Sürüm 2.3.1 yenilikleri (**AccessTube**):
- **Eski Sistem `vulkan-1.dll` Bulunan Bilgisayarlarda Başlatma Düzeltmesi (`bin\libmpv-2.dll` içinde `vkGetPhysicalDeviceProperties2` hatası)**:
  - `libmpv-2.dll` yüklenmeden önce bulunan `vulkan-1.dll` dosyasının dışa aktarım (export) tablosu belleğe yüklenmeden doğrudan disk üzerinden denetlenir ve `libmpv-2.dll` gereksinimleriyle karşılaştırılır
  - Güncel sürücülü bilgisayarlarda (Vulkan 1.1+) yerel sistem `vulkan-1.dll` kullanılmaya devam eder; sistemde hiç yoksa veya sürümü eskiyse (Vulkan 1.0 / `vkGetPhysicalDeviceProperties2` eksikse) dahili imzalı `bin/deps/vulkan-1.dll` otomatik olarak öncelikli yüklenir

### Sürüm 2.3.0 yenilikleri (**AccessTube**):
- **Akıllı Google / YouTube Music Oturum Kontrolü ve Çerez Yenileme**:
  - **Dönen çerezlerin otomatik güncellenmesi**: normal YouTube ve YouTube Music istekleri sırasında sunucudan gelen güncel `SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC` değerleri oturuma ve `cookies.txt` dosyasına kaydedilerek oturum ömrü uzatılır
  - **Gerçek oturum durumu**: açılışta ve hesap penceresinde yapılan tek bir hafif doğrulama isteği ile *«Hesap kaydedildi (henüz doğrulanmadı)»*, *«Giriş doğrulandı»* ve *«Oturum süresi doldu, yeniden giriş gerekiyor»* durumları ayırt edilir
  - **YouTube Music kitaplığı için açık bildirim**: sunucu kitaplık bölümlerini döndürmezse sessiz boş liste yerine durum sözlü olarak açıklanır ve yeniden giriş önerilir
  - **Durum yanında «Yeniden giriş yap» düğmesi**: klavye ve ekran okuyucuyla kolay erişim için **Hesap ve Abonelikler** penceresinde doğrudan hesap durumunun yanına eklendi
- **Ayrı «Ayarlar → Ağ ve Proxy» Sekmesi**: proxy ayarları kendi sekmesine taşındı (tüm kutular varsayılan olarak kapalıdır); VPN (WireGuard / `PORTAL WG`) uyumluluğu için zorunlu `IPv4`, artırılmış `yt-dlp` / `mpv` zaman aşımı ve otomatik yeniden bağlanma, Windows sistem proxy'si ve testli el ile HTTP/HTTPS/SOCKS5 proxy eklendi

### Sürüm 2.2.0 yenilikleri (**AccessTube**):
- **Tüm Windows Bilgisayarlarda Sorunsuz Açılış (Dahili Resmi `vulkan-1.dll`)**:
  - Pakete dijital imzalı resmi yedek **Vulkan Loader (`bin/deps/vulkan-1.dll` — LunarG / Khronos)** eklendi: Vulkan sürücüsü olmayan Windows bilgisayarlarda bile `libmpv-2.dll` ek kurulum gerektirmeden doğrudan açılır (sisteminde sürücüsü hazır olanlarda kendi sistem dosyası kullanılmaya devam eder)
  - Başlangıç hata teşhisi geliştirildi: eksik bir sistem DLL dosyası varsa hata penceresi ve `error.log` doğrudan dosya adını gösterir
- **Canlı Yayın Sohbeti (Live Chat)**: `L` kısayolu, **Oynatma → Canlı Sohbet...** ve Canlı Yayınlar / Kanal Yayınlar menüleriyle açılan erişilebilir pencere (*Önemli Sohbet / Tüm Mesajlar* seçimi sohbet penceresinde hatırlanır, akış duraklatma, **Ayarlar → Erişilebilirlik** içinde sesli okuma onay kutusu [varsayılan kapalı], Google ile mesaj gönderme ve ayrıca **Arka Plana Gizle** [arka planda çalışmaya devam eder] ile **Sohbeti Kapat / `Esc`** [akışı ve okumayı tamamen durdurur])
- **Kanal Topluluk Gönderileri, Video Sıralaması ve Bildirimler (Zil)**: anket ve ekli video destekli **Topluluk Gönderileri**, kanal videolarında *En Yeni / Popüler / En Eski* sıralaması, **YouTube → Bildirimler** akışı ve kanal bildirim ayarları
- **SponsorBlock (Ayarlarda Ayrı Sekme)**: oynatmada atlama, indirirken kesme ve kategori seçimi içeren ayrı **SponsorBlock** sekmesi eklendi (tüm seçenekler varsayılan olarak kapalıdır)
- **YouTube Music, Kendi Yorumların ve Canlı Zaman Damgaları**: YTM'de **Sanatçıyı Aç** / **Albümü Aç**, kendi yorumlarını düzenleme/silme ve açıklama/yorum içindeki zaman damgalarına (`12:34`) tek tıkla atlama
- **Ağ Proxy Desteği ve TTS Altyazısız Video Düzeltmesi**: test düğmeli HTTP/HTTPS/SOCKS5 proxy desteği eklendi; altyazısız videolarda oluşan `not enough values to unpack (expected 3, got 0)` hatası düzeltilerek kullanıcıya net açıklama sunulur

### Sürüm 2.1.0 yenilikleri (**AccessTube**):
- **Sesli Altyazı Çevirisi / Dublaj (TTS — *Deneysel Özellik*)**:
  - **2 Seslendirme Motoru**: çevrimiçi **Microsoft Neural** sesleri (12 çok dilli ses dahil: `Ava`, `Andrew`, `Brian`, `Emma`, `William`, Almanca `Seraphina` / `Florian`, Fransızca `Vivienne` / `Remy`, İtalyanca `Giuseppe`, `Hyunsu`, `Thalita`) ve çevrimdışı **Windows SAPI5 (hem 64-bit hem 32-bit sesler desteklenir, ör. RHVoice) / OneCore**
  - **Kolay Dil ve Ses Seçimi**: çeviri hedef dili listesinin en başında **Azərbaycan**, **Türkçe** ve **Русский** yer alır; ses dili listesinin başında yalnızca çok dilli sesleri filtreleyen **Çok Dilli** grubu bulunur
  - **Tam Senkron Başlangıç ve Doğal Ses Tonu**: seslendirme açıkken video ilk cümleler hazırlanana kadar duraklatılmış bekler ve çeviriyle aynı anda başlar; uzun cümleler için hızlandırma artık ses tonunu inceltmeden `FFmpeg atempo` ile yapılır
  - **Video Bitse Bile Okumayı Tamamlama Modu**: hızlandırma onay kutusunu kaldırdığınızda seslendirme yalnızca belirttiğiniz hızda okur, cümle atlamaz ve video sona erse bile çeviri bitene kadar (veya `Esc` / `F8` durdurma ya da `Space` duraklatma komutu verene kadar) okumaya devam eder
  - **2 Kısayol ve İsteğe Bağlı Günlük Penceresi**: `F8` (aç/kapat) ve `Shift+F8` (varsayılan olarak yalnızca o an ne olduğunu seslendirir; Ayarlar'daki günlük kutucuğu işaretlenirse canlı günlük penceresini açar); ara aşamalar otomatik seslendirilerek dikkati dağıtmaz
- **Tüm Arama Listelerinde Çoklu Seçim (`Ctrl+Space`)**: tıpkı kanallarda olduğu gibi tüm YouTube ve YouTube Music arama/liste sonuçlarında `Ctrl+Space` ile onay kutulu toplu seçim ve indirme penceresi açılır
- **Program Klasörü İçinde Motor Güncelleme ve `libmpv` BCJ2 Desteği**: yardımcı motorlar (`libmpv`, `FFmpeg`, `QuickJS`, `yt-dlp-ejs`) `%TEMP%` yerine doğrudan `bin/` içinde indirilip çıkarılır ve geçici arşiv hemen silinir; gömülü `yt-dlp` `2026.12.12` sürümüne güncellendi ve sıcak güncelleme sonrası oluşan `Urllib3PercentREOverride` hatası giderildi
- **Sade YouTube Music Menüsü, %0 Ses Düzeltmesi ve `error.log`**: YouTube Music bağlam menüsünde gereksiz video seçenekleri yerine **Benzer Müzikler** ve **Açıklama...** sunulur; `Ctrl+Aşağı` tuşu %0 ses düzeyinde durur ve sayı tekrarlamaz; başlangıç hataları `error.log` dosyasına kaydedilir

### Sürüm 2.0.5 yenilikleri (**AccessTube**):
- **Google Hesabı ile Girişte Yorumların Yüklenmemesi Düzeltildi**: oturum açıkken YouTube yanıtında yorumlardan önce yer alan `PAyouchat` devam token'ı yerine artık doğrudan `engagement-panel-comments-section` / `comment-item-section` bölümünden yorum token'ı alınır (En Popüler ve En Yeni sıralamaları dahil)

### Sürüm 2.0.4 yenilikleri (**AccessTube**):
- **Boş Standart Firefox Profilinde Taşınabilir `Data` Klasörü Seçimi**: sistemde oturumsuz eski veya boş bir Firefox profili bulunduğunda, taşınabilir Firefox `Data` (veya profil) klasörünü elle seçmeyi teklif eder ve yolu kaydeder

### Sürüm 2.0.3 yenilikleri (**AccessTube**):
- **Sistem Tepsisinden `Ctrl+M` ile Geri Getirme**: tepsiye küçültüldüğünde `Ctrl+M` kısayolu (veya özel atanan tuş) Windows üzerinde küresel olarak dinlenir, pencereyi tekrar açıp odağı geri getirir
- **Taşınabilir Firefox Desteği**: otomatik olarak Firefox profili bulunamazsa taşınabilir Firefox'un `Data` veya profil klasörünü seçmenizi ister ve yolu kaydeder

### Sürüm 2.0.2 yenilikleri (**AccessTube**):
- **`yt-dlp-ejs` ve `FFmpeg / FFprobe` Güncelleme Düzeltmesi**: yalnızca `yt-dlp-ejs` güncellendiğinde bile `bin/ytdlp_ext` artık `sys.path` içine eklenir (`0.8.0 -> 0.9.0` tekrarı giderildi); `FFmpeg` güncellemeleri `HTTP 503` veren `gyan.dev` yerine doğrudan GitHub `GyanD/codexffmpeg` sürümlerinden indirilir
- **Başlangıç Güncellemeleri Sıralı Kuyruk ve Odak Koruması**: uygulama, `yt-dlp`, diğer motorlar ve bildirim pencereleri artık çakışmadan sırayla açılır ve pencere odağı korunur; yalnızca gerçekten gerektiğinde (ör. `libmpv`) Evet/Hayır ile yeniden başlatma sorulur ve kurulum hataları açıkça bildirilir
- **Daha Sade YouTube Music Menüsü ve Açıklama Çevirileri**: YouTube Music bağlam menüsünde gereksiz *Sadece Ses Oynat* yerine **Oynat** gösterilir; video açıklamasındaki **Görüntülenme**, **Beğeni** ve **Bölümler** başlıkları yerelleştirildi

### Sürüm 2.0.1 yenilikleri (**AccessTube**):
- **Sonuç Listesinde Yerelleştirilmiş Tarihler**: `4 months ago`, `Streamed 2 days ago` ve `Premiered 3 hours ago` gibi göreli tarihler artık tüm 9 dilde yerelleştirilerek gösterilir (örn. `4 ay önce`)
- **Sekmelerde Yön Tuşlarıyla Geçiş**: odak sekme çubuğundayken (`YouTube` / `YouTube Music`) `Sol` / `Sağ` ok tuşları sarma yerine sekmeler arasında geçiş yapar
- **Güncellenmiş Türkçe Tanıtım ve Kılavuz**: Hakkında penceresi ve Türkçe kullanım kılavuzundaki program açıklaması daha doğal şekilde yenilendi

### Sürüm 2.0.0 yenilikleri (**AccessTube**):
- **`AccessTube.exe` ve Tam `locales` Klasörü**: uygulama artık `AccessTube.exe` (`AccessTube-windows-x64.zip`) olarak paketlenir ve 9 dil dosyasının tümü doğrudan `.exe` yanındaki `locales` klasörüne kopyalanır
- **İki Bağımsız Sekme (`YouTube` ve `YouTube Music`)**: `Ctrl+Tab` veya **Görünüm → Sekme Değiştir**; ayrı arama, liste, `Backspace` geçmişi, işaretleme, Favoriler ve Geçmiş
- **YouTube Arama Filtreleri, Kanal İçi Arama ve Dış Bağlantılar**: sıralama/tarih/süre filtreleri, **Kanal İçinde Ara...**, URL penceresinde doğrudan oynatma ve TikTok gibi bağlantılar için tam `mpv` HTTP üstbilgisi desteği
- **Şarkı Sözleri, Ruh Halleri/Türler, Sanatçı Sayfası ve Kesintisiz Oynatma**: tüm listelerde sondan ikinci parçada otomatik sonraki sayfayı yükleme ve YTM listesi sonunda Otomatik Radyo

### Sürüm 1.9.6 yenilikleri (**AccessTube**):
- **Yeni Uygulama Adı — AccessTube**: YouTube ve YouTube Music deneyimini birlikte yansıtan sade ve güvenli ad
- **Ayrı YouTube Menüsü, Canlı Yayınlar ve Dinamik Başlıklar**: YouTube bölümleri **YouTube** menüsüne taşındı (**YouTube: Canlı Yayınlar** eklendi), **Görünüm** yalnızca Sıralama, Filtre ve Arama Geçmişi için bırakıldı; liste başlığı açık bölüme veya aramaya göre değişir
- **Temiz YouTube Music Menüsü ve Beğeni Etiketleri**: üst **YouTube Music** menüsünden *Radyo / Karışık Aç* kaldırıldı; YTM içeriklerinde gereksiz video seçenekleri gizlendi (normal YouTube aramasında tüm video seçenekleri korunur) ve giriş yapılmışken Beğen/Beğenme etiketlerindeki gereksiz `Google` ifadesi kaldırıldı
- **Başlangıçta Motor Güncelleme Onayı**: açılışta yardımcı motorları denetleyip kurulum öncesi kullanıcıya sorar

### Sürüm 1.9.5 yenilikleri:
- **İlk Açılışta Lisans Sözleşmesi**: ilk çalıştırmada "OLDUĞU GİBİ" (AS IS), garanti reddi ve Google hesabı sorumluluğu onayı ("Kabul Ediyorum" / "Kabul Etmiyorum (Çıkış)"); ayrıca **Yardım → Lisans Sözleşmesi...** ve **Hakkında** içinden açılır
- **Hakkında Penceresine Kısa Açıklama**: programın kısa tanıtımı ve **Lisans Sözleşmesi...** düğmesi eklendi
- **Shorts Bağlam Menüsü ve Görünüm Menüsü Temizliği**: **Shorts** öğelerinde *YouTube Music: Radyo / Karışık Aç* gizlendi; **Puan Ver → Beğen / Beğenme** giriş yapılmadığında devre dışı bırakıldı ve *(Google hesabı gerekli)* eklendi; *Video Alanını Göster* **Görünüm** menüsünden kaldırıldı

### Sürüm 1.9.4 yenilikleri:
- **Görünüm → Akışlar ve Öneriler Alt Menüsü + Kısayollar**: **YouTube: Ana Sayfa**, arka plan ön yüklemeli **Shorts Akışı** (sonraki/önceki parça kısayollarıyla) ve **Benzer Videolar** eklendi
- **Yorum Sıralama, Yanıt ve Beğeni**: En Popüler / En Yeni sıralaması, yoruma doğrudan yanıt ve yorum beğenme
- **Liste Gizliliği ve Parça Taşıma**: kendi listelerinizde gizlilik/açıklama ve parçaları yukarı/aşağı taşıma
- **İndirme Arşivi, Kapak/Etiket ve Geçmiş Eşitleme**: indirilenleri atlama ve varsayılan kapalı etiket/kapak gömme ile YouTube izleme geçmişi eşitleme seçenekleri

[lang:en]
### What's new in v2.3.6 (**AccessTube**):
- **Fixed daily Google account sign-out** — sessions now stay signed in reliably without expiring every day
- **Faster Settings keyboard control** — pressing **`Enter`** saves Settings (OK) and **`Escape`** cancels without tabbing to the button
- **Playlist title folder when downloading by link** — pasting a playlist URL now creates the download folder using the actual playlist name instead of the raw URL

### What's new in v2.3.5 (**AccessTube**):
- **Unified «Items per page» Setting Across All Lists, Channels & Feeds**:
  - Fixed the `120`-item ceiling when opening **Channel Videos** and **Search Inside Channel** with **Unlimited (all)** selected in Settings, and lifted low unlimited caps across channel posts, search, playlists, live streams, related videos, and YouTube Music browse sections
  - Removed the hardcoded `24`-item cap on the **Shorts** feed so it strictly respects **Settings → General → Items per page** (`25 / 50 / 100 / 200 / 300 / 500` or **Unlimited**)
  - Unified page limits and **Load more** pagination across **Subscribed Channels**, **My Playlists**, **Favorites**, **Notifications**, **New Uploads**, **Watch History**, and the **`Ctrl+Space`** batch-selection dialog

### What's new in v2.3.4 (**AccessTube**):
- **Improved Google / YouTube Session Stability (Cookie Rotation Sync & False-Logout Prevention)**:
  - Added two-way synchronization of rotating auth cookies (`SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC`, etc.) between `yt-dlp` (`data/cookies.txt`) and `InnerTubeAuthClient` (`data/innertube_session.json`) using atomic file writes so neither side replays stale/conflicting session tokens
  - Restricted response cookie merging strictly to legitimate auth cookies (`AUTH_COOKIE_NAMES`), ignoring expired, third-party, and guest/preference cookies (`VISITOR_INFO1_LIVE`, `PREF`, `SOCS`), and isolated the shared HTTP session cookie jar between requests
  - Hardened `verify_session()` and YTM library empty-section checks to cross-check `www.youtube.com` before marking a session as `"expired"`, preventing false sign-outs on transient or `WEB_REMIX`-specific quirks
- **Sanitized Auth & Session Diagnostic Logging (`data/error.log`)**:
  - When technical error logging is enabled (**Settings → General**), auth/session failures, HTTP `401`/`403`, `logged_in=0` responses, cookie sync events, and swallowed verification exceptions are now logged cleanly with the `[AUTH]` tag
  - Strict diagnostic scrubbing strips emails, passwords, `Authorization` / `SAPISIDHASH` headers, and raw cookie/token values so credentials are never written to disk

### What's new in v2.3.3 (**AccessTube**):
- **Simultaneous Windows 64-bit (`x64`) & 32-bit (`x86`) Builds and Architecture-Aware Updates**:
  - Every release now publishes both the 64-bit package (`AccessTube-windows-x64.zip`) and a dedicated 32-bit Windows build (`AccessTube_x86.zip`) bundled with matching 32-bit engines (`libmpv`, `FFmpeg`, `FFprobe`, `QuickJS`, `vulkan-1.dll`, `wxPython 4.3.2`)
  - Both app updates (`app_updater`) and companion engine updates (`engine_updater`) detect the running process architecture (`sys.maxsize > 2**32`) so 32-bit builds download only `x86` / `win32` assets and 64-bit builds download `x64` assets

### What's new in v2.3.2 (**AccessTube**):
- **Fixed Channel Tab & Video Loading When Signed in with Google**:
  - Opening channel tabs (*Videos, Live, Shorts, Podcasts, Playlists*) and Search Inside Channel now prioritize the exact `channel_id` (`UC...`) instead of relying solely on `@handle` URLs
  - `@handle` resolution syncs proxy settings, sends the `SOCS=CAI` consent cookie, preserves rotating Google session cookies back into the active session, and recognizes `"externalId"`
  - When authenticated browsing or `cookies.txt` returns an error, expired-session error, or `0` items on public channel tabs, AccessTube automatically falls back to unauthenticated loading without losing `expired` status or breaking YouTube / YouTube Music cookie rotation
  - Added `shortsLockupViewModel` extraction to InnerTube browse parsing
- **Fixed Automatic Restart After App Update & Safer File Order**:
  - Fixed the bug where confirming "Restart now" after an automatic update left the old version open until the user closed it manually: active modal dialogs (such as Settings) and queued startup prompts unwind cleanly, forced quit bypasses tray minimization, and the detached updater uses `ping` instead of `timeout` (avoiding console input-redirection failures) before launching the new version automatically
  - The updater script now copies `AccessTube.exe` and root files before mirroring `_internal`, aborts mirroring if root copy hits a fatal error, and removes legacy `YouTubeClient.exe`, preventing mixed old-EXE / new-`_internal` startup crashes
- **Latest Stable Dependencies & Components**:
  - Updated Python packages and companion engines (`wxPython 4.4.0`, `yt-dlp 2026.12.12`, `yt-dlp-ejs 0.9.0`, `QuickJS 0.19.0`, `FFmpeg 9.1`, `libmpv`, `google-api-python-client 2.204.1`, `google-auth-oauthlib 1.6.0`, `py7zr 1.1.5`, `curl_cffi 0.17.1`, `cryptography 51.0.1`, `urllib3 2.8.1`) to the latest stable releases

### What's new in v2.3.1 (**AccessTube**):
- **Fixed Startup on PCs with Outdated System `vulkan-1.dll` (`vkGetPhysicalDeviceProperties2` entry point error in `bin\libmpv-2.dll`)**:
  - Before loading `libmpv-2.dll`, AccessTube now inspects the PE export table of any resolved `vulkan-1.dll` on disk (without mapping an older DLL into process memory) against all Vulkan symbols required by `libmpv-2.dll`
  - Systems with a modern GPU driver (Vulkan 1.1+) keep using the native system `vulkan-1.dll`; when `vulkan-1.dll` is missing or outdated (Vulkan 1.0 lacking `vkGetPhysicalDeviceProperties2`), the bundled signed `bin/deps/vulkan-1.dll` is pre-loaded automatically

### What's new in v2.3.0 (**AccessTube**):
- **Smart Google / YouTube Music Session Verification & Cookie Rotation**:
  - **Automatic rotating cookie refresh**: updated `SIDCC`, `__Secure-1PSIDCC`, and `__Secure-3PSIDCC` cookies returned by YouTube and YouTube Music responses are automatically merged into the saved session and `cookies.txt` to extend sign-in longevity
  - **Accurate session state**: one lightweight startup verification request (and live check in Account Settings) distinguishes *"Account saved (not yet verified)"*, *"Sign-in verified"*, and *"Sign-in expired, re-authentication required"* without false errors when offline
  - **Clear YouTube Music library feedback**: if the server returns no library sections or responds as a guest, AccessTube explains this aloud and offers to re-authenticate instead of showing an empty list
  - **Accessible "Sign in again" button**: placed right beside the account status label in **Account & Subscriptions** for quick keyboard and screen-reader navigation
- **Dedicated "Settings → Network & Proxy" Tab**: moved proxy configuration into a dedicated tab (all checkboxes off by default), adding Force `IPv4`, extra `yt-dlp` / `mpv` timeout and reconnect resilience for VPNs (such as WireGuard / `PORTAL WG`), Windows system proxy, and manual HTTP/HTTPS/SOCKS5 proxy with connectivity tests

### What's new in v2.2.0 (**AccessTube**):
- **Out-of-the-Box Windows Startup Compatibility (Bundled Official `vulkan-1.dll`)**:
  - Bundles the official digitally signed fallback **Vulkan Loader (`bin/deps/vulkan-1.dll` from LunarG / Khronos Group)**: `libmpv-2.dll` now launches cleanly even on Windows systems without Vulkan GPU drivers or Vulkan Runtime installed (while systems that already have a native driver continue using the system DLL)
  - Enhanced startup crash diagnostics: missing system DLL dependencies are identified explicitly in both the error dialog and `error.log`
- **Accessible Live Chat Window**: non-modal Live Chat dialog (`L` shortcut, **Playback → Live Chat...**, and context menus on Live / Channel Streams lists for active broadcasts and replays) with *Top Chat / All Messages* (auto-remembered inside the chat window), feed pause, incoming speech toggle in **Settings → Accessibility** (off by default), message sending when signed in with Google, plus distinct **Hide in Background** (keeps running/speaking in the background) and **Close Chat / `Esc`** (stops polling and speech completely)
- **Channel Community Posts, Video Sorting & Account Notifications (Bell)**: **Community Posts** viewer (with poll results and attached video playback), server-side channel video sorting (*Latest / Popular / Oldest*), **YouTube → Notifications** inbox, and per-channel notification preferences
- **SponsorBlock (Dedicated Settings Tab)**: skip sponsor/intro/outro/self-promo segments during playback or strip them on download (all options off by default)
- **YouTube Music, Comment Editing & Live Timestamps**: **Open Artist** and **Open Album** on YTM tracks, edit/delete your own comments and replies, and jump straight to timestamps (`12:34`) inside video descriptions and comments
- **Network Proxy & TTS Missing-Subtitles Fix**: HTTP/HTTPS/SOCKS5 proxy settings with test button across YouTube, `yt-dlp`, `mpv`, YTM, and `Microsoft Neural` TTS; fixed `not enough values to unpack (expected 3, got 0)` when a video has no subtitles

### What's new in v2.1.0 (**AccessTube**):
- **Subtitle Voiceover Translation (TTS — *Experimental Feature*)**:
  - **Two Voice Engines**: online **Microsoft Neural** voices (including 12 multilingual personas: `Ava`, `Andrew`, `Brian`, `Emma`, `William`, German `Seraphina` / `Florian`, French `Vivienne` / `Remy`, Italian `Giuseppe`, `Hyunsu`, `Thalita`) and offline **Windows SAPI5 (both 64-bit and 32-bit voices supported) / OneCore**
  - **Prioritized Language & Multilingual Filtering**: translation target languages place **Azerbaijani**, **Turkish**, and **Russian** first; **Multilingual** appears at the top of the voice language selector showing multilingual voices cleanly
  - **Lockstep Start & Natural Pitch**: playback holds paused until the opening translated phrases are synthesized so speech starts in sync from `0:00`, and `FFmpeg atempo` handles speed fitting without raising vocal pitch
  - **Unhurried Finish-Reading Mode (LingvoTube-style)**: unchecking *"Speed up long cues to fit subtitles"* keeps your exact configured speech rate, never skips behind-schedule phrases, and keeps reading remaining translated phrases even after the video ends (until finished, `Esc` / `F8`, or `Space` to pause/resume)
  - **Two Shortcuts & Opt-In Log Window**: simplified to `F8` (toggle voiceover) and `Shift+F8` (speaks live status without popping up a window by default; enable the log window checkbox in Settings to open the live window instead), with silent background stage progress
- **Multi-Select (`Ctrl+Space`) in All Search Results**: pressing `Ctrl+Space` in any YouTube or YouTube Music list opens the checkbox batch-selection and download dialog
- **In-App Engine Updates & `libmpv` BCJ2 Support**: `libmpv` (including BCJ2 `.7z` archives), `FFmpeg`, `QuickJS`, and `yt-dlp-ejs` stage inside `bin/` without touching `%TEMP%` and clean up archives immediately; bundled `yt-dlp` updated to `2026.12.12`, fixing `Urllib3PercentREOverride` after hot-reloads
- **Refined YouTube Music Context Menu, Zero-Volume Clamp & Crash Logging**: replaced redundant YTM items with **Related Music** and **Description...**, fixed `Ctrl+Down` at `0%` volume jumping back up or repeating announcements, and added `error.log` crash capture on startup failures

### What's new in v2.0.5 (**AccessTube**):
- **Fixed Comments Loading When Signed in with Google**: authenticated YouTube `next` responses now include `PAyouchat` assistant continuation tokens ahead of comments; comment extraction now targets `engagement-panel-comments-section` / `comment-item-section` directly (including Top and Newest sort headers)

### What's new in v2.0.4 (**AccessTube**):
- **Portable Firefox `Data` Folder Prompt on Empty Standard Profile**: when an existing installed Firefox profile has no active YouTube session (`no_session`), **Connect from Firefox** offers to manually browse to your portable Firefox `Data` (or profile) folder and remembers it

### What's new in v2.0.3 (**AccessTube**):
- **Restore from System Tray with `Ctrl+M`**: when minimized to the system tray, the tray shortcut (`Ctrl+M` by default) is temporarily registered globally on Windows so pressing it brings AccessTube back into focus
- **Portable Firefox Support**: when no standard Firefox profile is found automatically, **Connect from Firefox** prompts you to select the portable Firefox `Data` (or profile) folder and saves it for future sessions

### What's new in v2.0.2 (**AccessTube**):
- **Fixed `yt-dlp-ejs` & `FFmpeg / FFprobe` Updates**: `bin/ytdlp_ext` is now added to `sys.path` even when only `yt-dlp-ejs` is updated (eliminating repeated `0.8.0 -> 0.9.0` prompts), and `FFmpeg` updates use GitHub `GyanD/codexffmpeg` releases first instead of `gyan.dev` (`HTTP 503`)
- **Serialized Startup Prompts & Window Focus Recovery**: startup checks/dialogs (app, `yt-dlp`, companion engines, notifications) run strictly one after another without overlapping dialogs or losing window focus; Yes/No restart is offered only when genuinely needed (such as `libmpv`), and install errors are reported clearly
- **Cleaner YouTube Music Context Menu & Localized Video Description Stats**: YouTube Music shows **Play** instead of redundant *Play Audio Only*, and **Views**, **Likes**, and **Chapters** in Description are now localized across all 9 languages

### What's new in v2.0.1 (**AccessTube**):
- **Localized Relative Dates in Results List**: relative timestamps (`4 months ago`, `Streamed 2 days ago`, `Premiered 3 hours ago`) are now localized across all 9 built-in UI languages
- **Arrow-Key Tab Navigation**: pressing `Left` / `Right` while focused on the tab strip switches between **YouTube** and **YouTube Music** instead of seeking
- **Improved Turkish About & Help Wording**: refined program summary in Turkish **About** and **User Guide**

### What's new in v2.0.0 (**AccessTube**):
- **Dedicated `AccessTube.exe` & Populated `locales` Folder**: builds as `AccessTube.exe` (`AccessTube-windows-x64.zip`) with all 9 language JSON files placed directly in `locales/` next to the executable
- **Dual Independent Tabs (`YouTube` & `YouTube Music`)**: switch with `Ctrl+Tab` or **View → Switch Tab**; each tab keeps its own search bar, types, list, `Backspace` history, mark mode, and separate Favorites / History (and active sections are marked in menus)
- **YouTube Search Filters, Search in Channel & Improved External URL Playback**: server-side sort/date/duration filters, **Search in Channel...**, direct **Play Audio / Video** buttons in Open URL, and full `mpv` HTTP header/Cookie forwarding for TikTok and other external sites
- **YouTube Music Lyrics, Moods & Genres, Artist View & Autoplay**: added track **Lyrics**, **Moods & Genres...**, artist browsing, automatic penultimate-track pagination across all lists, and Autoplay Radio when a YTM list finishes

### What's new in v1.9.6 (**AccessTube**):
- **Rebranded to AccessTube**: clearer accessible name covering both YouTube and YouTube Music
- **New Top-Level YouTube Menu, Live Streams & Dynamic Headers**: YouTube sections now live in a dedicated **YouTube** menu (including new **YouTube: Live Streams**), **View** focuses on Sorting, List Filter, and Search History, and the list heading dynamically updates to match the open view or search
- **Cleaner YouTube Music Menus & Rating Labels**: removed duplicate *Open Radio / Mix* from the top-level **YouTube Music** menu, hides irrelevant video options inside YouTube Music context menus (while keeping all video options for regular YouTube Search), and removes redundant `Google Account` text from Like/Dislike when signed in
- **Startup Companion Engine Prompt**: checks companion engine updates on startup and asks before downloading/installing (silent auto-install remains optional)

### What's new in v1.9.5:
- **First-Run License Agreement & As-Is Disclaimer**: first launch prompts with "AS IS" warranty disclaimer and optional Google sign-in responsibility ("I Agree" / "I Disagree (Exit)"); also accessible under **Help → License Agreement...** and **About**
- **Program Overview in About Dialog**: added a concise description of YouTube Client and a **License Agreement...** button
- **Shorts Context Menu & View Menu Cleanup**: hides *YouTube Music: Open Radio / Mix* on **Shorts**, marks and disables **Rate Video → Like / Dislike** as *(requires Google account)* when signed out, and removes the redundant *Show Video Area* toggle from the **View** menu

### What's new in v1.9.4:
- **View → Feeds & Recommendations Submenu + Hotkeys**: added **YouTube: Home (Recommendations)**, infinite **Shorts Feed** (next/prev hotkeys + background stream prefetch), and **Related Videos**
- **Comments Sorting, Replies & Likes**: Top / Newest sorting, direct comment thread replies, and comment Like / Dislike
- **Playlist Privacy, Description & Track Reordering**: edit privacy/description and move tracks Up/Down inside owned playlists
- **Download Archive Skip & Opt-In Tags / History Sync**: skips already-downloaded videos, plus off-by-default metadata/cover embedding and YouTube Watch History sync

[lang:az]
### 2.3.6 versiyasındakı yeniliklər (**AccessTube**):
- **Google hesabından gündəlik çıxış problemi aradan qaldırıldı** — hesab artıq sabit saxlanılır və hər gün yenidən giriş tələb etmir
- **Tənzimləmələrdə sürətli təsdiq/ləğv** — **`Enter`** tənzimləmələri yadda saxlayır (OK), **`Escape`** isə pəncərəni ləğv edərək bağlayır
- **Linklə pleylist yüklənərkən əsl qovluq adı** — pleylist linki daxil edildikdə fayllar link yerinə pleylistin öz adına uyğun qovluğa yüklənir

### 2.3.5 versiyasındakı yeniliklər (**AccessTube**):
- **Bütün Siyahılar, Kanal Bölmələri və Abunəliklər Üçün Vahid Səhifə Limiti («Səhifə üzrə element sayı»)**:
  - Tənzimləmələrdə **Limitsiz (hamısı)** seçildikdə **Kanal Videoları** və **Kanal Daxilində Axtarış** bölmələrinin `120` videoda dayanması aradan qaldırıldı; həmçinin icma paylaşımları, axtarış, canlı yayımlar, pleylistlər və YouTube Music bölmələri üçün aşağı limitlər qaldırıldı
  - **Shorts** lentindəki sabit `24` element məhdudiyyəti silindi — indi **Tənzimləmələr → Ümumi → Səhifə üzrə element sayı** seçiminə (`25 / 50 / 100 / 200 / 300 / 500` və ya **Limitsiz**) tam əməl olunur
  - **Abunə Olunmuş Kanallar**, **Pleylistlərim**, **Sevimlilər**, **Bildirişlər**, **Yeni Yükləmələr**, **Tarixçə** və **`Ctrl+Space`** toplu seçim pəncərəsi də seçilmiş səhifə limitinə və **Daha çox yüklə** funksiyasına uyğunlaşdırıldı

### 2.3.4 versiyasındakı yeniliklər (**AccessTube**):
- **Google / YouTube Oturum Stabilliyi Artırıldı (Cookie Rotasiya Sinxronizasiyası və Yanlış Çıxışdan Qorunma)**:
  - `yt-dlp` (`data/cookies.txt`) və `InnerTubeAuthClient` (`data/innertube_session.json`) arasında yenilənən oturum cookie-ləri (`SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC` və s.) atomik fayl yazımı ilə iki istiqamətli sinxronlaşdırılır; beləliklə komponentlərin serverə fərqli köhnə tokenlər göndərib sessiyanı ləğv etdirməsinin qarşısı alınır
  - Cavabdan cookie yenilənməsi yalnız etibarlı autentifikasiya adları (`AUTH_COOKIE_NAMES`) ilə məhdudlaşdırıldı; vaxtı bitmiş, kənar və qonaq/tərcih cookie-ləri (`VISITOR_INFO1_LIVE`, `PREF`, `SOCS`) nəzərə alınmır və HTTP sessiyasının cookie yaddaşı sorğular arasında təmizlənir
  - `verify_session()` və YouTube Music kitabxana yoxlaması gücləndirildi: `music.youtube.com` (`WEB_REMIX`) xətası və ya natamam cavabı zamanı dərhal vaxtı bitmiş saymaq əvəzinə `www.youtube.com` üzərindən çarpaz yoxlama aparılır
- **Məxfiliyi Qorunan Oturum Diaqnostikası (`data/error.log`)**:
  - Texniki xəta jurnalı (**Tənzimləmələr → Ümumi**) aktiv olduqda sessiya yoxlama xətaları, HTTP `401`/`403`, `logged_in=0` cavabları və autentifikasiya istisnaları `[AUTH]` teqi ilə `error.log` faylına yazılır
  - Ciddi təmizləmə filtri sayəsində e-poçtlar, parollar, giriş adları, `Authorization` / `SAPISIDHASH` başlıqları və cookie dəyərləri heç vaxt jurnala düşmür

### 2.3.3 versiyasındakı yeniliklər (**AccessTube**):
- **Eyni Anda 64-bit (`x64`) və 32-bit (`x86`) Windows Qurğuları və Arxitekturaya Uyğun Yeniləmə**:
  - Hər buraxılışda 64-bit paketlə (`AccessTube-windows-x64.zip`) yanaşı bütün 32-bit mühərriklərlə (`libmpv`, `FFmpeg`, `FFprobe`, `QuickJS`, `vulkan-1.dll`, `wxPython 4.3.2`) təchiz olunmuş 32-bit versiya (`AccessTube_x86.zip`) da yayımlanır
  - Tətbiq yeniləyicisi (`app_updater`) və köməkçi mühərrik yeniləyicisi (`engine_updater`) işləyən versiyanın bitliyini (`sys.maxsize > 2**32`) müəyyən edir: 32-bit versiya yalnız `x86` / `win32` paketlərini, 64-bit versiya isə `x64` paketlərini yükləyir

### 2.3.2 versiyasındakı yeniliklər (**AccessTube**):
- **Google Hesabı ilə Daxil Olduqda və Axtarışdan Kanal Bölmələrinin Yüklənməsi Düzəldildi**:
  - Kanal videoları, canlı yayımlar, Shorts, podkastlar, pleylistlər və kanal daxilində axtarış indi ilk növbədə dəqiq `channel_id` (`UC...`) identifikatorundan istifadə edir
  - `@handle` həll edilməsi proksi ayarlarını sinxronlaşdırır, `SOCS=CAI` razılıq cookie-sini göndərir, Google oturum cookie-lərini avtomatik yeniləyir və `"externalId"` sahəsini tanıyır
  - Açıq kanal bölmələrində hesablı InnerTube sorğusu və ya `cookies.txt` xəta verdikdə və ya `0` element qaytardıqda (vaxtı bitmiş sessiya daxil olmaqla), YouTube Music cookie yenilənməsini və sessiya yoxlamasını pozmadan avtomatik olaraq açıq mənbəyə keçid edilir
  - InnerTube baxış ayrıştırıcısına `shortsLockupViewModel` dəstəyi əlavə edildi
- **Avtomatik Yenilənmədən Sonra Yenidən Başlatma Düzəldildi və Təhlükəsiz Fayl Sırası Təmin Edildi**:
  - Yenilənmədən sonra yenidən başlatmanı təsdiqlədikdə köhnə proqramın istifadəçi əl ilə bağlayana qədər açıq qalması problemi aradan qaldırıldı: açıq modal pəncərələr (Tənzimləmələr daxil) və başlanğıc növbəsi təmiz bağlanır, sistem treyinə yığma aktiv olsa belə proses tam bağlanır və gizli yeniləyici `timeout` əvəzinə `ping` istifadə edərək yeni versiyanı avtomatik açır
  - Yeniləyici indi əvvəlcə `AccessTube.exe` və kök faylları köçürür, kök köçürülməsi uğursuz olarsa `_internal` yeniləməsini dayandırır və köhnə `YouTubeClient.exe` faylını silir
- **Ən Son Sabit Kitabxanalar və Komponentlər**:
  - Python asılılıqları və mühərriklər (`wxPython 4.4.0`, `yt-dlp 2026.12.12`, `yt-dlp-ejs 0.9.0`, `QuickJS 0.19.0`, `FFmpeg 9.1`, `libmpv`, `google-api-python-client 2.204.1`, `google-auth-oauthlib 1.6.0`, `py7zr 1.1.5`, `curl_cffi 0.17.1`, `cryptography 51.0.1`, `urllib3 2.8.1`) son sabit versiyalara yeniləndi

### 2.3.1 versiyasındakı yeniliklər (**AccessTube**):
- **Köhnə Sistem `vulkan-1.dll` Olan Kompüterlərdə Başlanğıc Düzəlişi (`bin\libmpv-2.dll`-də `vkGetPhysicalDeviceProperties2` xətası)**:
  - `libmpv-2.dll` yüklənməzdən əvvəl tapılan `vulkan-1.dll` faylının eksport cədvəli yaddaşa yüklənmədən birbaşa diskdən yoxlanılır və `libmpv-2.dll` tələbləri ilə müqayisə edilir
  - Müasir drayverli kompüterlərdə (Vulkan 1.1+) sistemin öz `vulkan-1.dll` faylı işləməyə davam edir; fayl yoxdursa və ya köhnədirsə (Vulkan 1.0 / `vkGetPhysicalDeviceProperties2` çatışmırsa) daxili imzalı `bin/deps/vulkan-1.dll` avtomatik ön-yüklənir

### 2.3.0 versiyasındakı yeniliklər (**AccessTube**):
- **Ağıllı Google / YouTube Music Sessiya Yoxlaması və Cookie Yenilənməsi**:
  - **Dəyişən cookie-lərin avtomatik yenilənməsi**: normal YouTube və YouTube Music sorğuları zamanı serverdən gələn yeni `SIDCC`, `__Secure-1PSIDCC`, `__Secure-3PSIDCC` dəyərləri sessiyaya və `cookies.txt` faylına yazılaraq girişin ömrünü uzadır
  - **Real sessiya statusu**: açılışda və hesab pəncərəsində yüngül yoxlama sorğusu ilə *«Hesab saxlanılıb (hələ təsdiqlənməyib)»*, *«Giriş təsdiqləndi»* və *«Girişin vaxtı bitib, yenidən daxil olmaq tələb olunur»* halları dəqiq göstərilir
  - **YouTube Music kitabxanası üçün aydın xəbərdarlıq**: server kitabxana bölmələrini qaytarmadıqda səssiz boş siyahı əvəzinə səbəb ucadan bildirilir
  - **Status yanında «Yenidən daxil ol» düyməsi**: klaviatura və ekran oxuyucu ilə dərhal tapılması üçün **Hesab və Abunəliklər** pəncərəsində hesab statusunun yanına əlavə edildi
- **Ayrı «Tənzimləmələr → Şəbəkə və Proksi» Vərəqi**: proksi ayarları ayrıca vərəqə köçürüldü (bütün xanalar ilkin olaraq işarəsizdir); VPN (WireGuard / `PORTAL WG`) üçün məcburi `IPv4`, artırılmış gözləmə müddəti / avtomatik yenidən qoşulma, Windows sistem proksisi və testli əl ilə HTTP/HTTPS/SOCKS5 proksi əlavə edildi

### 2.2.0 versiyasındakı yeniliklər (**AccessTube**):
- **Bütün Windows Kompüterlərdə Problemsiz Başlanğıc (Daxili Rəsmi `vulkan-1.dll`)**:
  - Paketinə rəqəmsal imzalı rəsmi ehtiyat **Vulkan Loader (`bin/deps/vulkan-1.dll` — LunarG / Khronos Group)** əlavə edildi: Vulkan qrafika drayveri olmayan Windows kompüterlərdə belə `libmpv-2.dll` əlavə paket quraşdırmadan dərhal işə düşür (sistemdə Vulkan varsa, doğma sistem faylından istifadə davam edir)
  - Başlanğıc diaqnostikası təkmilləşdirildi: çatışmayan sistem DLL faylı olduqda xəta pəncərəsi və `error.log` onun dəqiq adını göstərir
- **Canlı Yayım Söhbəti (Live Chat)**: `L` qısayolu, **Oxutma → Canlı Söhbət...** və Canlı Yayımlar / Kanal Yayımları menyuları ilə açılan əlçatan pəncərə (*Əsas Söhbət / Bütün Mesajlar* seçimi pəncərədə yadda saxlanır, axını dayandırma, **Tənzimləmələr → Əlçatanlıq** bölməsində səsli oxuma qutusu [susmaya görə söndürülüb], Google hesabı ilə mesaj göndərmə və ayrıca **Arxa Planda Gizlət** [arxa planda işləyir] ilə **Söhbəti Bağla / `Esc`** [sorğunu və səsləndirməni tam dayandırır])
- **Kanal İcma Paylaşımları, Video Sıralaması və Bildirişlər (Zəng)**: sorğu və əlavə video dəstəkli **İcma Paylaşımları**, kanal videolarında *Ən Yenilər / Populyar / Ən Köhnələr* sıralaması, **YouTube → Bildirişlər** bölməsi və kanal bildiriş seçimləri
- **SponsorBlock (Tənzimləmələrdə Ayrı Vərəq)**: izləyərkən keçmə, endirərkən kəsmə və kateqoriya seçimləri olan ayrı **SponsorBlock** vərəqi əlavə edildi (bütün seçimlər susmaya görə söndürülüb)
- **YouTube Music, Şərhlərin Redaktəsi və Canlı Vaxt Nişanları**: YTM-də **İfaçını Aç** / **Albomu Aç**, öz şərh və cavablarını redaktə/silmə və təsvir/şərh içindəki vaxt nişanlarına (`12:34`) birbaşa keçid
- **Şəbəkə Proxy və TTS Altyazı Xətası Düzəlişi**: yoxlama düyməli HTTP/HTTPS/SOCKS5 proxy dəstəyi əlavə olundu; altyazısız videolarda yaranan `not enough values to unpack (expected 3, got 0)` xətası düzəldilərək aydın məlumat verilir

### 2.1.0 versiyasındakı yeniliklər (**AccessTube**):
- **Altyazıların Səsli Tərcüməsi / Dublyaj (TTS — *Eksperimental funksiya*)**:
  - **2 Səsləndirmə Mühərriki**: onlayn **Microsoft Neural** səsləri (12 çoxdilli səs daxil olmaqla: `Ava`, `Andrew`, `Brian`, `Emma`, `William`, alman `Seraphina` / `Florian`, fransız `Vivienne` / `Remy`, italyan `Giuseppe`, `Hyunsu`, `Thalita`) və oflayn **Windows SAPI5 (həm 64-bit, həm də 32-bit səslər dəstəklənir, məs. RHVoice) / OneCore**
  - **Prioritet Dillər və Çoxdilli Filtr**: tərcümə dilinin başında **Azərbaycan**, **Türkçe** və **Русский** yerləşir; səs dili siyahısının əvvəlində yalnız çoxdilli səsləri göstərən **Çoxdilli** bölməsi var
  - **Sinxron Başlanğıc və Təbii Səs Tembrı**: səsləndirmə aktiv olduqda ilk cümlələr hazırlanana qədər video pauzada saxlanır və tərcümə ilə eyni anda başlayır; sürətləndirmə səs tonunu incəltmədən `FFmpeg atempo` ilə icra olunur
  - **Video Bitsə Belə Oxumağı Tamamlama Rejimi**: sürətləndirmə xanası işarəsiz olduqda səsləndirmə yalnız seçilmiş sürətdə oxuyur, cümlələri ötürmür və video bitsə belə tərcümə tamamlanana qədər (və ya `Esc` / `F8` dayandırma, `Space` fasilə əmri verilənə qədər) oxumağa davam edir
  - **2 Qısayol və İstəyə Bağlı Jurnal Pəncərəsi**: `F8` (qoş/söndür) və `Shift+F8` (susmaya görə pəncərə açmadan cari vəziyyəti səsləndirir; Tənzimləmələrdə jurnal qutusu işarələnsə canlı jurnal pəncərəsini açır)
- **Bütün Axtarış Siyahılarında Çoxlu Seçim (`Ctrl+Space`)**: YouTube və YouTube Music axtarış nəticələrində `Ctrl+Space` ilə işarələmə və toplu yükləmə pəncərəsi açılır
- **Proqram Qovluğunda Mühərrik Yenilənməsi və `libmpv` BCJ2 Dəstəyi**: köməkçi mühərriklər `%TEMP%` əvəzinə birbaşa `bin/` daxilində endirilib açılır və arxivlər silinir; daxili `yt-dlp` `2026.12.12` versiyasına yenilənib və isti yenilənmədən sonrakı `Urllib3PercentREOverride` xətası aradan qaldırılıb
- **YTM Menyusu, 0% Səs Düzəlişi və `error.log`**: YouTube Music kontekst menyusuna **Oxşar Musiqilər** və **Təsvir...** əlavə edilib; `Ctrl+Aşağı` 0%-də dayanır və rəqəmi təkrarlamır; başlanğıc xətaları `error.log` faylına yazılır

### 2.0.5 versiyasındakı yeniliklər (**AccessTube**):
- **Google Hesabı ilə Girişdə Şərhlərin Yüklənməsi Düzəldildi**: hesabla giriş edildikdə YouTube cavabında şərhlərdən əvvəl gələn `PAyouchat` tokeni əvəzinə indi birbaşa `engagement-panel-comments-section` / `comment-item-section` bölməsindən şərh tokeni götürülür (Ən populyar və Ən yeni sıralama daxil)

### 2.0.4 versiyasındakı yeniliklər (**AccessTube**):
- **Boş Standart Firefox Profilində Portativ `Data` Qovluğu Seçimi**: sistemdə giriş olmayan köhnə və ya boş Firefox profili tapıldıqda portativ Firefox-un `Data` (və ya profil) qovluğunu əl ilə göstərməyi təklif edir və yadda saxlayır

### 2.0.3 versiyasındakı yeniliklər (**AccessTube**):
- **`Ctrl+M` ilə Sistem Treyindən Geri Qaytarma**: treyə yığıldıqda `Ctrl+M` qısayolu Windows-da qlobal olaraq aktivləşir, pəncərəni bərpa edir və fokusu geri qaytarır
- **Portativ Firefox Dəstəyi**: standart Firefox profili tapılmadıqda portativ Firefox-un `Data` (və ya profil) qovluğunu seçməyi təklif edir və yolu yadda saxlayır

### 2.0.2 versiyasındakı yeniliklər (**AccessTube**):
- **`yt-dlp-ejs` və `FFmpeg / FFprobe` Yeniləmə Düzəlişi**: yalnız `yt-dlp-ejs` yeniləndikdə belə `bin/ytdlp_ext` artıq `sys.path`-a qoşulur (təkrar `0.8.0 -> 0.9.0` bildirişi aradan qaldırıldı); `FFmpeg` yeniləməsi `HTTP 503` qaytaran `gyan.dev` əvəzinə birbaşa GitHub `GyanD/codexffmpeg` buraxılışlarından yüklənir
- **Başlanğıc Dialoqlarının Növbəsi və Fokus Bərpası**: proqram, `yt-dlp`, digər mühərriklər və bildiriş pəncərələri üst-üstə düşmədən növbə ilə açılır və fokus itmir; yalnız həqiqətən lazım olduqda (məs. `libmpv`) Bəli/Xeyr ilə yenidən başlatma təklif olunur
- **Təmiz YouTube Music Menyusu və Təsvir Tərcüməsi**: YouTube Music kontekst menyusunda artıq *Yalnız səs oxut* əvəzinə **Oxut** göstərilir; video təsvirində **Baxış sayı**, **Bəyənmə** və **Fəsillər** tərcümə edilib

### 2.0.1 versiyasındakı yeniliklər (**AccessTube**):
- **Nəticələr Siyahısında Tarixlərin Tərcüməsi**: `4 months ago`, `Streamed 2 days ago` kimi nisbi tarixlər bütün 9 dildə lokallaşdırılır (məs. `4 ay əvvəl`)
- **Ox Düymələri ilə Vərəq Dəyişmə**: fokus vərəq zolağında olduqda `Sol` / `Sağ` ox düymələri irəli/geri çəkmək əvəzinə vərəqləri dəyişir
- **Türkçe Haqqında və Bələdçi Mətni**: Proqram haqqında və türk dili bələdçi təsviri yeniləndi

### 2.0.0 versiyasındakı yeniliklər (**AccessTube**):
- **`AccessTube.exe` və Tam `locales` Qovluğu**: proqram `AccessTube.exe` (`AccessTube-windows-x64.zip`) kimi yığılır və bütün 9 dil faylı birbaşa `.exe` yanındakı `locales` qovluğuna yerləşdirilir
- **İki Müstəqil Vərəq (`YouTube` və `YouTube Music`)**: `Ctrl+Tab` ilə keçid; hər vərəqdə ayrı axtarış, siyahı, `Backspace` tarixçəsi, işarələmə, Sevimlilər və Tarixçə
- **YouTube Axtarış Süzgəcləri, Kanal Daxilində Axtarış və Xarici Keçidlər**: tarix/müddət/sıralama süzgəcləri, **Kanal Daxilində Axtar...**, link pəncərəsində birbaşa oxutma və TikTok kimi saytlar üçün tam `mpv` başlıq dəstəyi
- **Mahnı Sözləri, Əhval və Janrlar, İfaçı Səhifəsi və Avtoradio**: bütün siyahılarda sondan əvvəlki trekdə növbəti səhifənin avtomatik yüklənməsi və YTM siyahısı bitdikdə Avtoradio

### 1.9.6 versiyasındakı yeniliklər (**AccessTube**):
- **Yeni Ad — AccessTube**: YouTube və YouTube Music funksiyalarını birləşdirən əlçatan ad
- **Ayrı YouTube Menyusu, Canlı Yayımlar və Dinamik Başlıqlar**: YouTube bölmələri ayrı **YouTube** menyusuna keçirildi (**YouTube: Canlı Yayımlar** əlavə olundu), **Görünüş** menyusu Sıralama, Süzgəc və Axtarış tarixçəsinə fokuslanır, siyahı başlığı isə açılan bölməyə uyğun yenilənir
- **Təmiz YouTube Music Menyusu və Qiymətləndirmə**: üst **YouTube Music** menyusundan *Radio / Qarışıq Aç* çıxarıldı; YTM menyusunda uyğunsuz video bəndləri gizlədildi (adi YouTube axtarışında bütün video seçimləri qalır) və giriş edildikdə Bəyəndim/Bəyənmədim yazılarından artıq `Google` sözü silindi
- **Başlanğıcda Mühərrik Yeniləmə Təklifi**: açılışda köməkçi mühərrik yeniləmələrini yoxlayıb quraşdırmadan əvvəl istifadəçidən soruşur

### 1.9.5 versiyasındakı yeniliklər:
- **İlk Açılışda Lisenziya Razılaşması**: ilk işə salmada "OLDUĞU KİMİ" (AS IS), zəmanətdən imtina və Google hesabı məsuliyyəti pəncərəsi ("Razıyam" / "Razı deyiləm (Çıxış)"); həmçinin **Kömək → Lisenziya Razılaşması...** və **Haqqında** içində mövcuddur
- **Haqqında Pəncərəsində Qısa Təsvir**: proqramın qısa izahı və **Lisenziya Razılaşması...** düyməsi əlavə edildi
- **Shorts Kontekst Menyusu və Görünüş Menyusunun Təmizlənməsi**: **Shorts** üçün *YouTube Music: Radio / Qarışıq Aç* gizlədildi; hesab olmadan **Qiymətləndir → Bəyəndim / Bəyənmədim** deaktiv edilərək *(Google hesabı tələb olunur)* kimi işarələndi; artıq *Video Sahəsini Göstər* bəndi **Görünüş** menyusundan silindi

### 1.9.4 versiyasındakı yeniliklər:
- **Görünüş → Tövsiyələr və lentlər Alt Menyusu + Qısayollar**: **YouTube: Əsas**, ön-yükləməli **Shorts lenti** və **Oxşar videolar** əlavə edildi
- **Şərhlərdə Sıralama, Cavab və Bəyənmə**: Ən yeni / Məşhur sıralaması, şərhlərə cavab və bəyənmə
- **Pleylist Məxfiliyi və Trek Sırası**: öz pleylistlərinizdə məxfilik dəyişmə və trekləri yuxarı/aşağı köçürmə
- **Yükləmə Arxivi, Qapaq/Teq və Tarixçə Sinxronizasiyası**: yüklənmişləri keçmə, susmaya görə bağlı ID3/üz qabığı və YouTube tarixçəsi sinxronizasiyası
